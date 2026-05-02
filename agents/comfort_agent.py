"""
舒适度智能体 - 负责优化人体舒适度
"""
import math
from typing import Dict, Any
from .base_agent import BaseAgent, ZoneState, AgentMessage


class ComfortAgent(BaseAgent):
    def __init__(
        self,
        agent_id: str = "comfort_agent",
        config: Dict[str, Any] = None
    ):
        from config.settings import AGENT_CONFIG
        default_config = AGENT_CONFIG.get("comfort_agent", {})
        final_config = {**default_config, **(config or {})}
        
        super().__init__(
            agent_id=agent_id,
            name=final_config.get("name", "舒适度Agent"),
            priority=final_config.get("priority", 0.4),
            config=final_config
        )
        
        self.temp_tolerance = final_config.get("temp_tolerance", 2.0)
        self.humidity_tolerance = final_config.get("humidity_tolerance", 10.0)
        self.min_comfort_score = final_config.get("min_comfort_score", 0.7)
        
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
        temp_score = self._calculate_temperature_score(
            zone_state.temperature,
            zone_state.optimal_temp
        )
        humidity_score = self._calculate_humidity_score(
            zone_state.humidity,
            zone_state.optimal_humidity
        )
        return (temp_score + humidity_score) / 2.0
    
    def _calculate_temperature_score(self, current_temp: float, optimal_temp: float) -> float:
        temp_diff = abs(current_temp - optimal_temp)
        if temp_diff <= self.temp_tolerance:
            return 1.0 - (temp_diff / self.temp_tolerance) * 0.3
        else:
            return max(0.0, 0.5 - (temp_diff - self.temp_tolerance) * 0.1)
    
    def _calculate_humidity_score(self, current_humidity: float, optimal_humidity: float) -> float:
        humidity_diff = abs(current_humidity - optimal_humidity)
        if humidity_diff <= self.humidity_tolerance:
            return 1.0 - (humidity_diff / self.humidity_tolerance) * 0.3
        else:
            return max(0.0, 0.5 - (humidity_diff - self.humidity_tolerance) * 0.05)
    
    def calculate_pmv(self, zone_state: ZoneState) -> float:
        temp = zone_state.temperature
        humidity = zone_state.humidity
        occupancy = zone_state.occupancy_rate
        
        clo = 1.0
        met = 1.2
        air_velocity = 0.1
        
        pa = humidity / 100.0 * 6.105 * math.exp(17.27 * temp / (237.7 + temp))
        
        pmv = (
            0.303 * math.exp(-0.036 * met) + 0.028
        ) * (
            met - clo * (
                3.96e-8 * clo * ((temp + 273) ** 4 - (temp - 2 + 273) ** 4) +
                1 * clo * (temp - (temp - 1)) +
                3.05e-3 * (5733 - 6.99 * met - pa) +
                0.42 * (met - 58.15) +
                1.7e-5 * met * (5867 - pa) +
                0.0014 * met * (34 - temp)
            )
        )
        
        return pmv
    
    def generate_proposal(self, zone_state: ZoneState) -> Dict[str, Any]:
        temp_score = self._calculate_temperature_score(
            zone_state.temperature,
            zone_state.optimal_temp
        )
        humidity_score = self._calculate_humidity_score(
            zone_state.humidity,
            zone_state.optimal_humidity
        )
        current_comfort = (temp_score + humidity_score) / 2.0
        
        target_temp = zone_state.optimal_temp
        if zone_state.temperature < zone_state.optimal_temp - 0.5:
            target_temp = zone_state.optimal_temp - 0.5
        elif zone_state.temperature > zone_state.optimal_temp + 0.5:
            target_temp = zone_state.optimal_temp + 0.5
        
        temp_adjustment = target_temp - zone_state.temperature
        
        proposal = {
            "zone_id": zone_state.zone_id,
            "target_temperature": target_temp,
            "target_humidity": zone_state.optimal_humidity,
            "temp_adjustment": temp_adjustment,
            "current_comfort_score": current_comfort,
            "target_comfort_score": 0.95,
            "pmv_estimate": self.calculate_pmv(zone_state),
            "confidence": self._calculate_confidence(zone_state, current_comfort),
            "reasoning": self._generate_reasoning(zone_state, current_comfort)
        }
        
        self.current_proposal = proposal
        return proposal
    
    def _calculate_confidence(self, zone_state: ZoneState, comfort_score: float) -> float:
        base_confidence = 0.7
        
        if zone_state.occupancy_rate > 0.5:
            base_confidence += 0.15
        
        if comfort_score < self.min_comfort_score:
            base_confidence += 0.1
        
        return min(1.0, base_confidence)
    
    def _generate_reasoning(self, zone_state: ZoneState, comfort_score: float) -> str:
        reasons = []
        
        temp_diff = zone_state.temperature - zone_state.optimal_temp
        if abs(temp_diff) > self.temp_tolerance * 0.5:
            if temp_diff > 0:
                reasons.append(f"当前温度({zone_state.temperature:.1f}°C)高于最优值({zone_state.optimal_temp:.1f}°C)，建议降温")
            else:
                reasons.append(f"当前温度({zone_state.temperature:.1f}°C)低于最优值({zone_state.optimal_temp:.1f}°C)，建议升温")
        
        humidity_diff = zone_state.humidity - zone_state.optimal_humidity
        if abs(humidity_diff) > self.humidity_tolerance * 0.5:
            if humidity_diff > 0:
                reasons.append(f"当前湿度({zone_state.humidity:.1f}%)偏高，建议除湿")
            else:
                reasons.append(f"当前湿度({zone_state.humidity:.1f}%)偏低，建议加湿")
        
        if comfort_score < self.min_comfort_score:
            reasons.append(f"舒适度评分({comfort_score:.2f})低于最低要求({self.min_comfort_score})")
        
        if zone_state.occupancy_rate > 0.5:
            reasons.append(f"区域人流密度较高({zone_state.occupancy_rate*100:.1f}%)，需优先保障舒适度")
        
        if not reasons:
            reasons.append("当前舒适度状态良好")
        
        return "；".join(reasons)
    
    def evaluate_proposal(self, proposal: Dict[str, Any], zone_state: ZoneState) -> float:
        score = 0.5
        
        target_temp = proposal.get("target_temperature", zone_state.temperature)
        temp_diff = abs(target_temp - zone_state.optimal_temp)
        
        if temp_diff <= self.temp_tolerance:
            temp_score = 1.0 - (temp_diff / self.temp_tolerance) * 0.5
        else:
            temp_score = 0.1
        
        score += temp_score * 0.4
        
        target_comfort = proposal.get("target_comfort_score", 0.7)
        if target_comfort >= self.min_comfort_score:
            comfort_score = min(1.0, (target_comfort - self.min_comfort_score) / 0.3)
            score += comfort_score * 0.2
        
        occupancy_rate = zone_state.occupancy_rate
        if occupancy_rate > 0.5:
            score += 0.2
        elif occupancy_rate > 0.3:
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
            my_temp = original_proposal["target_temperature"]
            other_temp = other_proposal["target_temperature"]
            optimal_temp = original_proposal.get("optimal_temp", my_temp)
            
            if abs(my_temp - optimal_temp) < abs(other_temp - optimal_temp):
                adjusted_factor = compromise_factor * 0.5
            else:
                adjusted_factor = compromise_factor
            
            compromised["target_temperature"] = (
                my_temp * (1 - adjusted_factor) + other_temp * adjusted_factor
            )
        
        if "target_comfort_score" in original_proposal and "target_comfort_score" in other_proposal:
            compromised["target_comfort_score"] = max(
                original_proposal["target_comfort_score"],
                other_proposal.get("target_comfort_score", 0.7)
            )
        
        compromised["compromised"] = True
        compromised["compromise_factor"] = compromise_factor
        
        return compromised
