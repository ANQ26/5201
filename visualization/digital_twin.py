"""
数字孪生可视化模块 - 实时可视化校园各区域状态
"""
import threading
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class ZoneHealthStatus(Enum):
    OPTIMAL = "optimal"
    GOOD = "good"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class ZoneTwinState:
    zone_id: str
    zone_name: str
    
    current_temperature: float = 24.0
    target_temperature: float = 24.0
    current_humidity: float = 50.0
    target_humidity: float = 50.0
    
    current_occupancy: int = 0
    max_capacity: int = 100
    
    energy_score: float = 0.5
    comfort_score: float = 0.5
    flow_status: str = "normal"
    
    negotiation_rounds: int = 0
    convergence_score: float = 0.0
    last_decision: str = ""
    
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def occupancy_rate(self) -> float:
        return self.current_occupancy / self.max_capacity if self.max_capacity > 0 else 0.0
    
    @property
    def health_status(self) -> ZoneHealthStatus:
        temp_diff = abs(self.current_temperature - self.target_temperature)
        occup_rate = self.occupancy_rate
        
        if temp_diff <= 0.5 and occup_rate <= 0.7 and self.comfort_score >= 0.9:
            return ZoneHealthStatus.OPTIMAL
        elif temp_diff <= 1.0 and occup_rate <= 0.85 and self.comfort_score >= 0.7:
            return ZoneHealthStatus.GOOD
        elif temp_diff <= 2.0 and occup_rate <= 0.95:
            return ZoneHealthStatus.WARNING
        else:
            return ZoneHealthStatus.CRITICAL
    
    @property
    def breathing_intensity(self) -> float:
        temp_variation = abs(self.current_temperature - self.target_temperature) / 5.0
        occupancy_variation = abs(self.occupancy_rate - 0.5)
        
        return min(1.0, (temp_variation + occupancy_variation) * 0.5 + 0.1)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "zone_name": self.zone_name,
            "current_temperature": self.current_temperature,
            "target_temperature": self.target_temperature,
            "current_humidity": self.current_humidity,
            "target_humidity": self.target_humidity,
            "current_occupancy": self.current_occupancy,
            "max_capacity": self.max_capacity,
            "occupancy_rate": self.occupancy_rate,
            "energy_score": self.energy_score,
            "comfort_score": self.comfort_score,
            "flow_status": self.flow_status,
            "health_status": self.health_status.value,
            "breathing_intensity": self.breathing_intensity,
            "negotiation_rounds": self.negotiation_rounds,
            "convergence_score": self.convergence_score,
            "last_decision": self.last_decision,
            "timestamp": self.timestamp.isoformat()
        }


class DigitalTwinVisualizer:
    def __init__(self):
        self.zone_twins: Dict[str, ZoneTwinState] = {}
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()
        self.history: Dict[str, List[Dict[str, Any]]] = {}
        self.max_history_points = 100
    
    def initialize_zones(self, zones_config: Dict[str, Dict[str, Any]]):
        with self._lock:
            for zone_id, config in zones_config.items():
                twin = ZoneTwinState(
                    zone_id=zone_id,
                    zone_name=config.get("name", zone_id),
                    target_temperature=config.get("optimal_temp", 24.0),
                    target_humidity=config.get("optimal_humidity", 50.0),
                    max_capacity=config.get("max_capacity", 100)
                )
                self.zone_twins[zone_id] = twin
                self.history[zone_id] = []
    
    def update_zone_state(self, zone_id: str, state_data: Dict[str, Any]):
        with self._lock:
            if zone_id not in self.zone_twins:
                return
            
            twin = self.zone_twins[zone_id]
            
            if "current_temp" in state_data:
                twin.current_temperature = state_data["current_temp"]
            if "target_temp" in state_data:
                twin.target_temperature = state_data["target_temp"]
            if "current_humidity" in state_data:
                twin.current_humidity = state_data["current_humidity"]
            if "occupancy" in state_data:
                twin.current_occupancy = state_data["occupancy"]
            if "energy_estimate" in state_data:
                twin.energy_score = state_data["energy_estimate"]
            if "comfort_estimate" in state_data:
                twin.comfort_score = state_data["comfort_estimate"]
            if "flow_status" in state_data:
                twin.flow_status = state_data["flow_status"]
            if "negotiation_rounds" in state_data:
                twin.negotiation_rounds = state_data["negotiation_rounds"]
            if "convergence_score" in state_data:
                twin.convergence_score = state_data["convergence_score"]
            if "reasoning" in state_data:
                twin.last_decision = state_data["reasoning"]
            
            twin.timestamp = datetime.now()
            
            history_entry = twin.to_dict()
            self.history[zone_id].append(history_entry)
            if len(self.history[zone_id]) > self.max_history_points:
                self.history[zone_id] = self.history[zone_id][-self.max_history_points:]
        
        self._notify_callbacks(zone_id, state_data)
    
    def add_callback(self, callback: Callable):
        with self._lock:
            self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)
    
    def _notify_callbacks(self, zone_id: str, data: Dict[str, Any]):
        for callback in self._callbacks:
            try:
                callback(zone_id, data)
            except Exception as e:
                print(f"数字孪生回调执行失败: {e}")
    
    def get_zone_twin(self, zone_id: str) -> Optional[ZoneTwinState]:
        with self._lock:
            return self.zone_twins.get(zone_id)
    
    def get_all_zone_twins(self) -> Dict[str, ZoneTwinState]:
        with self._lock:
            return self.zone_twins.copy()
    
    def get_zone_history(self, zone_id: str) -> List[Dict[str, Any]]:
        with self._lock:
            return self.history.get(zone_id, []).copy()
    
    def get_system_summary(self) -> Dict[str, Any]:
        with self._lock:
            if not self.zone_twins:
                return {"status": "not_initialized"}
            
            total_occupancy = sum(t.current_occupancy for t in self.zone_twins.values())
            total_capacity = sum(t.max_capacity for t in self.zone_twins.values())
            
            avg_energy = sum(t.energy_score for t in self.zone_twins.values()) / len(self.zone_twins)
            avg_comfort = sum(t.comfort_score for t in self.zone_twins.values()) / len(self.zone_twins)
            avg_convergence = sum(t.convergence_score for t in self.zone_twins.values()) / len(self.zone_twins)
            
            health_counts = {
                "optimal": 0,
                "good": 0,
                "warning": 0,
                "critical": 0
            }
            for twin in self.zone_twins.values():
                health_counts[twin.health_status.value] += 1
            
            return {
                "total_zones": len(self.zone_twins),
                "total_occupancy": total_occupancy,
                "total_capacity": total_capacity,
                "overall_occupancy_rate": total_occupancy / total_capacity if total_capacity > 0 else 0,
                "average_energy_score": avg_energy,
                "average_comfort_score": avg_comfort,
                "average_convergence": avg_convergence,
                "health_distribution": health_counts,
                "timestamp": datetime.now().isoformat()
            }
    
    def get_energy_optimization_path(self, zone_id: str) -> Dict[str, Any]:
        with self._lock:
            if zone_id not in self.zone_twins or len(self.history[zone_id]) < 2:
                return {"status": "insufficient_data"}
            
            history = self.history[zone_id]
            recent = history[-10:] if len(history) >= 10 else history
            
            initial_temp = recent[0]["current_temperature"]
            final_temp = recent[-1]["current_temperature"]
            temp_change = final_temp - initial_temp
            
            initial_energy = recent[0]["energy_score"]
            final_energy = recent[-1]["energy_score"]
            energy_improvement = final_energy - initial_energy
            
            initial_comfort = recent[0]["comfort_score"]
            final_comfort = recent[-1]["comfort_score"]
            comfort_change = final_comfort - initial_comfort
            
            return {
                "zone_id": zone_id,
                "zone_name": self.zone_twins[zone_id].zone_name,
                "analysis_period": len(recent),
                "temperature_change": temp_change,
                "energy_improvement": energy_improvement,
                "comfort_maintenance": comfort_change >= -0.1,
                "optimization_path": [
                    {
                        "step": i + 1,
                        "temperature": h["current_temperature"],
                        "energy_score": h["energy_score"],
                        "comfort_score": h["comfort_score"]
                    }
                    for i, h in enumerate(recent)
                ]
            }
