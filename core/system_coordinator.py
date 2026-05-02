"""
系统协调器 - 整合所有模块并协调系统运行
"""
import threading
import time
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from config.settings import CAMPUS_ZONES, WEB_CONFIG
from agents.base_agent import ZoneState
from agents.energy_agent import EnergyAgent
from agents.comfort_agent import ComfortAgent
from agents.flow_agent import FlowAgent
from negotiation.negotiation_manager import NegotiationManager, NegotiationResult
from sensors.sensor_network import SensorNetwork, ZoneSensorData


class SystemStatus(Enum):
    INITIALIZING = "initializing"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class ZoneControlDecision:
    zone_id: str
    zone_name: str
    target_temperature: float
    target_humidity: Optional[float] = None
    energy_estimate: float = 0.0
    comfort_estimate: float = 0.0
    flow_status: str = "normal"
    negotiation_result: Optional[NegotiationResult] = None
    reasoning: str = ""
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "zone_name": self.zone_name,
            "target_temperature": self.target_temperature,
            "target_humidity": self.target_humidity,
            "energy_estimate": self.energy_estimate,
            "comfort_estimate": self.comfort_estimate,
            "flow_status": self.flow_status,
            "reasoning": self.reasoning,
            "timestamp": self.timestamp.isoformat()
        }


class SystemCoordinator:
    def __init__(self):
        self.status = SystemStatus.INITIALIZING
        
        self.sensor_network = SensorNetwork()
        self.negotiation_manager = NegotiationManager()
        
        self.energy_agent = EnergyAgent()
        self.comfort_agent = ComfortAgent()
        self.flow_agent = FlowAgent()
        
        self.negotiation_manager.register_agent(self.energy_agent)
        self.negotiation_manager.register_agent(self.comfort_agent)
        self.negotiation_manager.register_agent(self.flow_agent)
        
        self.zone_decisions: Dict[str, ZoneControlDecision] = {}
        self.decision_history: List[ZoneControlDecision] = []
        
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        
        self._callbacks: List[Callable] = []
        
        self._initialize_zones()
    
    def _initialize_zones(self):
        for zone_id, zone_config in CAMPUS_ZONES.items():
            self.zone_decisions[zone_id] = ZoneControlDecision(
                zone_id=zone_id,
                zone_name=zone_config["name"],
                target_temperature=zone_config["optimal_temp"],
                target_humidity=zone_config["optimal_humidity"]
            )
    
    def add_callback(self, callback: Callable):
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def _notify_callbacks(self, data: Dict[str, Any]):
        for callback in self._callbacks:
            try:
                callback(data)
            except Exception as e:
                print(f"回调执行失败: {e}")
    
    def start(self):
        if self.running:
            return
        
        self.running = True
        self.status = SystemStatus.RUNNING
        
        self.energy_agent.start()
        self.comfort_agent.start()
        self.flow_agent.start()
        
        self._thread = threading.Thread(target=self._main_loop, daemon=True)
        self._thread.start()
        
        print("校园微气候自适应调节系统已启动")
    
    def stop(self):
        self.running = False
        self.status = SystemStatus.STOPPED
        
        self.energy_agent.stop()
        self.comfort_agent.stop()
        self.flow_agent.stop()
        
        if self._thread:
            self._thread.join(timeout=5.0)
        
        print("校园微气候自适应调节系统已停止")
    
    def _main_loop(self):
        while self.running:
            try:
                self._process_all_zones()
                time.sleep(WEB_CONFIG.get("refresh_interval", 2000) / 1000.0)
            except Exception as e:
                print(f"主循环错误: {e}")
                self.status = SystemStatus.ERROR
    
    def _process_all_zones(self):
        zone_data = self.sensor_network.get_all_zone_data()
        
        for zone_id, zone_sensor_data in zone_data.items():
            self._process_single_zone(zone_id, zone_sensor_data)
    
    def _process_single_zone(self, zone_id: str, zone_sensor_data: ZoneSensorData):
        zone_config = CAMPUS_ZONES.get(zone_id, {})
        
        if zone_sensor_data.temperature is None:
            zone_sensor_data.temperature = zone_config.get("optimal_temp", 24.0)
        if zone_sensor_data.humidity is None:
            zone_sensor_data.humidity = zone_config.get("optimal_humidity", 50.0)
        if zone_sensor_data.occupancy is None:
            zone_sensor_data.occupancy = int(zone_config.get("max_capacity", 100) * 0.3)
        
        zone_state = ZoneState(
            zone_id=zone_id,
            temperature=zone_sensor_data.temperature,
            humidity=zone_sensor_data.humidity,
            occupancy=zone_sensor_data.occupancy,
            max_capacity=zone_sensor_data.max_capacity,
            energy_consumption=zone_config.get("base_energy_consumption", 100.0),
            optimal_temp=zone_config.get("optimal_temp", 24.0),
            optimal_humidity=zone_config.get("optimal_humidity", 50.0)
        )
        
        negotiation_result = self.negotiation_manager.initiate_negotiation(
            zone_id=zone_id,
            zone_state=zone_state
        )
        
        decision = self._create_decision_from_negotiation(
            zone_id,
            zone_state,
            negotiation_result
        )
        
        with self._lock:
            self.zone_decisions[zone_id] = decision
            self.decision_history.append(decision)
            
            if len(self.decision_history) > 1000:
                self.decision_history = self.decision_history[-1000:]
        
        self._apply_decision(decision)
        
        self._notify_callbacks({
            "type": "zone_update",
            "zone_id": zone_id,
            "decision": decision.to_dict(),
            "sensor_data": zone_sensor_data.to_dict()
        })
    
    def _create_decision_from_negotiation(
        self,
        zone_id: str,
        zone_state: ZoneState,
        negotiation_result: NegotiationResult
    ) -> ZoneControlDecision:
        zone_config = CAMPUS_ZONES.get(zone_id, {})
        
        target_temp = zone_state.optimal_temp
        target_humidity = zone_state.optimal_humidity
        
        if negotiation_result.final_proposal:
            target_temp = negotiation_result.final_proposal.get(
                "target_temperature",
                zone_state.optimal_temp
            )
            target_humidity = negotiation_result.final_proposal.get(
                "target_humidity",
                zone_state.optimal_humidity
            )
        
        energy_utility = self.energy_agent.calculate_utility(zone_state)
        comfort_utility = self.comfort_agent.calculate_utility(zone_state)
        
        flow_status = "normal"
        if zone_state.occupancy_rate > 0.85:
            flow_status = "overloaded"
        elif zone_state.occupancy_rate > 0.6:
            flow_status = "high"
        elif zone_state.occupancy_rate < 0.2:
            flow_status = "low"
        
        reasoning = negotiation_result.reasoning if negotiation_result.reasoning else "系统默认设置"
        
        return ZoneControlDecision(
            zone_id=zone_id,
            zone_name=zone_config.get("name", zone_id),
            target_temperature=target_temp,
            target_humidity=target_humidity,
            energy_estimate=energy_utility,
            comfort_estimate=comfort_utility,
            flow_status=flow_status,
            negotiation_result=negotiation_result,
            reasoning=reasoning
        )
    
    def _apply_decision(self, decision: ZoneControlDecision):
        self.sensor_network.set_zone_target_temperature(
            decision.zone_id,
            decision.target_temperature
        )
    
    def get_zone_decision(self, zone_id: str) -> Optional[ZoneControlDecision]:
        with self._lock:
            return self.zone_decisions.get(zone_id)
    
    def get_all_zone_decisions(self) -> Dict[str, ZoneControlDecision]:
        with self._lock:
            return self.zone_decisions.copy()
    
    def get_system_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "status": self.status.value,
                "running": self.running,
                "zones_count": len(self.zone_decisions),
                "decisions_count": len(self.decision_history),
                "agents_status": {
                    "energy_agent": self.energy_agent.get_status(),
                    "comfort_agent": self.comfort_agent.get_status(),
                    "flow_agent": self.flow_agent.get_status()
                },
                "negotiation_status": self.negotiation_manager.get_status(),
                "sensor_network_status": self.sensor_network.get_status()
            }
    
    def simulate_zone_state(
        self,
        zone_id: str,
        temperature: Optional[float] = None,
        humidity: Optional[float] = None,
        occupancy: Optional[int] = None
    ):
        self.sensor_network.simulate_zone_state(
            zone_id=zone_id,
            temperature=temperature,
            humidity=humidity,
            occupancy=occupancy
        )
    
    def get_energy_savings_estimate(self) -> Dict[str, Any]:
        total_base_energy = 0.0
        total_estimated_energy = 0.0
        
        for zone_id, decision in self.zone_decisions.items():
            zone_config = CAMPUS_ZONES.get(zone_id, {})
            base_energy = zone_config.get("base_energy_consumption", 100.0)
            
            total_base_energy += base_energy
            total_estimated_energy += base_energy * (1.0 - decision.energy_estimate * 0.15)
        
        savings = total_base_energy - total_estimated_energy
        savings_percent = (savings / total_base_energy * 100) if total_base_energy > 0 else 0.0
        
        return {
            "total_base_energy": total_base_energy,
            "total_estimated_energy": total_estimated_energy,
            "estimated_savings": savings,
            "savings_percent": savings_percent,
            "unit": "kWh/hour"
        }
