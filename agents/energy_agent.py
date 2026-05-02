"""
节能智能体 - 负责优化能源消耗
"""
import math
from typing import Dict, Any
from .base_agent import BaseAgent, ZoneState, AgentMessage


class EnergyAgent(BaseAgent):
    def __init__(
        self,
        agent_id: str = "energy_agent",
        config: Dict[str, Any] = None
    ):
        from config.settings import AGENT_CONFIG
        default_config = AGENT_CONFIG.get("energy_agent", {})
        final_config = {**default_config, **(config or {})}
        
        super().__init__(
            agent_id=agent_id,
            name=final_config.get("name", "节能Agent"),
            priority=final_config.get("priority", 0.3),
            config=final_config
        )
        
        self.target_energy_reduction = final_config.get("target_energy_reduction", 0.15)
        self.max_temp_increase = final_config.get("max_temp_increase", 3.0)
        self.min_temp_decrease = final_config.get("min_temp_decrease", 1.0)
        self.base_energy = 0.0
        
    def _cycle(self):
        pass
    
    def _handle_message(self, message: AgentMessage):
        if message.message_type == "zone_state_update":
            pass
        elif message.message_type == "negotiation_proposal":
            pass
        elif message.message_type == "negotiation_start":
            pass
    
    def calculate_utility(self, zone_state: ZoneState) -> float:
        energy_ratio = zone_state.energy_consumption / max(zone_state.max_capacity * 0.2, 1.0)
        return 1.0 / (1.0 + energy_ratio)
    
    def generate_proposal(self, zone_state: ZoneState) -> Dict[str, Any]:
        self.base_energy = zone_state.energy_consumption
        
        target_temp = zone_state.optimal_temp + self.max_temp_increase * 0.5
        
        temp_adjustment = 0.0
        if zone_state.temperature < zone_state.optimal_temp:
            temp_adjustment = min(self.max_temp_increase, zone_state.optimal_temp - zone_state.temperature + 1.0)
        elif zone_state.temperature > zone_state.optimal_temp + self.max_temp_increase:
            temp_adjustment = zone_state.optimal_temp + self.max_temp_increase - zone_state.temperature
        
        energy_target = self.base_energy * (1.0 - self.target_energy_reduction)
        
        proposal = {
            "zone_id": zone_state.zone_id,
            "target_temperature": zone_state.temperature + temp_adjustment,
            "target_energy": energy_target,
            "temp_adjustment": temp_adjustment,
            "confidence": self._calculate_confidence(zone_state),
            "reasoning": self._generate_reasoning(zone_state)
        }
        
        self.current_proposal = proposal
        return proposal
    
    def _calculate_confidence(self, zone_state: ZoneState) -> float:
        base_confidence = 0.6
        
        if zone_state.occupancy_rate < 0.3:
            base_confidence += 0.2
        
        energy_efficiency = zone_state.energy_consumption / max(zone_state.max_capacity * 0.2, 1.0)
        if energy_efficiency > 1.5:
            base_confidence += 0.15
        
        return min(1.0, base_confidence)
    
    def _generate_reasoning(self, zone_state: ZoneState) -> str:
        reasons = []
        
        if zone_state.occupancy_rate < 0.3:
            reasons.append(f"当前区域人流密度较低({zone_state.occupancy_rate*100:.1f}%)，可适当调整温度")
        
        if zone_state.temperature < zone_state.optimal_temp - 1.0:
            reasons.append("当前温度低于最优值，可提高温度以减少制热能耗")
        elif zone_state.temperature > zone_state.optimal_temp + 2.0:
            reasons.append("当前温度高于最优值过多，可适当降温")
        
        if not reasons:
            reasons.append("基于能源优化目标提出建议")
        
        return "；".join(reasons)
    
    def evaluate_proposal(self, proposal: Dict[str, Any], zone_state: ZoneState) -> float:
        score = 0.5
        
        target_temp = proposal.get("target_temperature", zone_state.temperature)
        temp_diff = abs(target_temp - zone_state.optimal_temp)
        
        if temp_diff <= self.max_temp_increase:
            temp_score = 1.0 - (temp_diff / self.max_temp_increase) * 0.3
        else:
            temp_score = 0.3
        
        score += temp_score * 0.4
        
        target_energy = proposal.get("target_energy", zone_state.energy_consumption)
        if target_energy <= zone_state.energy_consumption:
            energy_reduction = (zone_state.energy_consumption - target_energy) / zone_state.energy_consumption
            energy_score = min(1.0, energy_reduction / self.target_energy_reduction)
            score += energy_score * 0.3
        
        occupancy_rate = zone_state.occupancy_rate
        if occupancy_rate < 0.3:
            score += 0.2
        elif occupancy_rate < 0.5:
            score += 0.1
        
        confidence = proposal.get("confidence", 0.5)
        score += confidence * 0.1
        
        return min(1.0, max(0.0, score))
    
    def compromise_proposal(
        self,
        original_proposal: Dict[str, Any],
        other_proposal: Dict[str, Any],
        compromise_factor: float
    ) -> Dict[str, Any]:
        compromised = original_proposal.copy()
        
        if "target_temperature" in original_proposal and "target_temperature" in other_proposal:
            compromised["target_temperature"] = (
                original_proposal["target_temperature"] * (1 - compromise_factor) +
                other_proposal["target_temperature"] * compromise_factor
            )
        
        if "target_energy" in original_proposal and "target_energy" in other_proposal:
            compromised["target_energy"] = (
                original_proposal["target_energy"] * (1 - compromise_factor) +
                other_proposal["target_energy"] * compromise_factor
            )
        
        compromised["compromised"] = True
        compromised["compromise_factor"] = compromise_factor
        
        return compromised
