"""
人流调度智能体 - 负责优化人流分布和空间利用
"""
import math
from typing import Dict, Any, List
from .base_agent import BaseAgent, ZoneState, AgentMessage


class FlowAgent(BaseAgent):
    def __init__(
        self,
        agent_id: str = "flow_agent",
        config: Dict[str, Any] = None
    ):
        from config.settings import AGENT_CONFIG
        default_config = AGENT_CONFIG.get("flow_agent", {})
        final_config = {**default_config, **(config or {})}
        
        super().__init__(
            agent_id=agent_id,
            name=final_config.get("name", "人流调度Agent"),
            priority=final_config.get("priority", 0.3),
            config=final_config
        )
        
        self.max_occupancy_rate = final_config.get("max_occupancy_rate", 0.85)
        self.flow_adjustment_threshold = final_config.get("flow_adjustment_threshold", 0.6)
        self.zone_loads: Dict[str, float] = {}
        
    def _cycle(self):
        pass
    
    def _handle_message(self, message: AgentMessage):
        if message.message_type == "zone_state_update":
            zone_id = message.content.get("zone_id")
            occupancy_rate = message.content.get("occupancy_rate", 0.0)
            if zone_id:
                self.zone_loads[zone_id] = occupancy_rate
        elif message.message_type == "negotiation_proposal":
            pass
        elif message.message_type == "negotiation_start":
            pass
    
    def calculate_utility(self, zone_state: ZoneState) -> float:
        occupancy_rate = zone_state.occupancy_rate
        
        if occupancy_rate <= self.flow_adjustment_threshold:
            return 1.0
        elif occupancy_rate <= self.max_occupancy_rate:
            ratio = (occupancy_rate - self.flow_adjustment_threshold) / (self.max_occupancy_rate - self.flow_adjustment_threshold)
            return 1.0 - ratio * 0.5
        else:
            ratio = (occupancy_rate - self.max_occupancy_rate) / 0.15
            return max(0.0, 0.5 - ratio * 0.5)
    
    def generate_proposal(self, zone_state: ZoneState) -> Dict[str, Any]:
        occupancy_rate = zone_state.occupancy_rate
        flow_utility = self.calculate_utility(zone_state)
        
        target_temp = zone_state.optimal_temp
        temp_adjustment = 0.0
        
        if occupancy_rate > self.max_occupancy_rate:
            temp_adjustment = -1.0
            target_temp = zone_state.temperature + temp_adjustment
        elif occupancy_rate > self.flow_adjustment_threshold:
            temp_adjustment = -0.5
            target_temp = zone_state.temperature + temp_adjustment
        elif occupancy_rate < 0.2:
            temp_adjustment = 0.5
            target_temp = zone_state.temperature + temp_adjustment
        
        flow_recommendation = self._generate_flow_recommendation(zone_state)
        
        proposal = {
            "zone_id": zone_state.zone_id,
            "target_temperature": target_temp,
            "temp_adjustment": temp_adjustment,
            "current_occupancy_rate": occupancy_rate,
            "max_occupancy_rate": self.max_occupancy_rate,
            "flow_utility_score": flow_utility,
            "flow_recommendation": flow_recommendation,
            "confidence": self._calculate_confidence(zone_state),
            "reasoning": self._generate_reasoning(zone_state)
        }
        
        self.current_proposal = proposal
        return proposal
    
    def _generate_flow_recommendation(self, zone_state: ZoneState) -> Dict[str, Any]:
        occupancy_rate = zone_state.occupancy_rate
        
        recommendation = {
            "action": "maintain",
            "direction": None,
            "target_zones": [],
            "message": "人流状态正常"
        }
        
        if occupancy_rate > self.max_occupancy_rate:
            recommendation["action"] = "redirect"
            recommendation["direction"] = "out"
            recommendation["message"] = f"区域人流过载({occupancy_rate*100:.1f}%)，建议引导人流流出"
        elif occupancy_rate > self.flow_adjustment_threshold:
            recommendation["action"] = "monitor"
            recommendation["message"] = f"区域人流接近饱和({occupancy_rate*100:.1f}%)，密切监控"
        elif occupancy_rate < 0.2:
            recommendation["action"] = "attract"
            recommendation["direction"] = "in"
            recommendation["message"] = f"区域人流稀疏({occupancy_rate*100:.1f}%)，可吸引人流"
        
        return recommendation
    
    def _calculate_confidence(self, zone_state: ZoneState) -> float:
        base_confidence = 0.6
        
        occupancy_rate = zone_state.occupancy_rate
        if occupancy_rate > self.max_occupancy_rate:
            base_confidence += 0.25
        elif occupancy_rate > self.flow_adjustment_threshold:
            base_confidence += 0.15
        
        return min(1.0, base_confidence)
    
    def _generate_reasoning(self, zone_state: ZoneState) -> str:
        reasons = []
        occupancy_rate = zone_state.occupancy_rate
        
        if occupancy_rate > self.max_occupancy_rate:
            reasons.append(f"区域人流密度过高({occupancy_rate*100:.1f}%)，超过最大承载率({self.max_occupancy_rate*100:.0f}%)")
            reasons.append("建议降低温度以减少区域吸引力，同时引导人流分流")
        elif occupancy_rate > self.flow_adjustment_threshold:
            reasons.append(f"区域人流密度较高({occupancy_rate*100:.1f}%)，接近调整阈值({self.flow_adjustment_threshold*100:.0f}%)")
            reasons.append("建议适度调整环境参数以平衡舒适度和人流分布")
        elif occupancy_rate < 0.2:
            reasons.append(f"区域人流密度过低({occupancy_rate*100:.1f}%)，空间资源未充分利用")
            reasons.append("建议优化环境参数以提升区域吸引力")
        else:
            reasons.append(f"区域人流密度适中({occupancy_rate*100:.1f}%)，空间利用效率良好")
        
        return "；".join(reasons)
    
    def evaluate_proposal(self, proposal: Dict[str, Any], zone_state: ZoneState) -> float:
        score = 0.5
        
        occupancy_rate = zone_state.occupancy_rate
        target_temp = proposal.get("target_temperature", zone_state.temperature)
        
        if occupancy_rate > self.max_occupancy_rate:
            if target_temp < zone_state.temperature:
                temp_score = 0.4
            else:
                temp_score = 0.1
            score += temp_score
        elif occupancy_rate < 0.2:
            if target_temp > zone_state.temperature:
                temp_score = 0.4
            else:
                temp_score = 0.1
            score += temp_score
        else:
            temp_diff = abs(target_temp - zone_state.optimal_temp)
            temp_score = 1.0 - min(1.0, temp_diff / 5.0) * 0.5
            score += temp_score * 0.4
        
        if occupancy_rate > self.flow_adjustment_threshold:
            score += 0.3
        elif occupancy_rate > 0.3:
            score += 0.15
        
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
        
        occupancy_rate = original_proposal.get("current_occupancy_rate", 0.5)
        
        if occupancy_rate > self.max_occupancy_rate:
            adjusted_factor = compromise_factor * 0.3
        elif occupancy_rate < 0.2:
            adjusted_factor = compromise_factor * 0.3
        else:
            adjusted_factor = compromise_factor
        
        if "target_temperature" in original_proposal and "target_temperature" in other_proposal:
            compromised["target_temperature"] = (
                original_proposal["target_temperature"] * (1 - adjusted_factor) +
                other_proposal["target_temperature"] * adjusted_factor
            )
        
        if "temp_adjustment" in original_proposal and "temp_adjustment" in other_proposal:
            compromised["temp_adjustment"] = (
                original_proposal["temp_adjustment"] * (1 - adjusted_factor) +
                other_proposal["temp_adjustment"] * adjusted_factor
            )
        
        compromised["compromised"] = True
        compromised["compromise_factor"] = adjusted_factor
        
        return compromised
    
    def suggest_flow_redirection(
        self,
        source_zone: ZoneState,
        target_zones: List[ZoneState]
    ) -> Dict[str, Any]:
        if not target_zones:
            return {"action": "none", "message": "无可用目标区域"}
        
        available_zones = [
            z for z in target_zones
            if z.occupancy_rate < self.flow_adjustment_threshold
        ]
        
        if not available_zones:
            return {
                "action": "wait",
                "message": "所有区域均已接近饱和，请等待",
                "estimated_wait": max(0, (source_zone.occupancy_rate - self.max_occupancy_rate) * 10)
            }
        
        best_target = max(
            available_zones,
            key=lambda z: (self.calculate_utility(z), -z.occupancy_rate)
        )
        
        return {
            "action": "redirect",
            "source_zone": source_zone.zone_id,
            "target_zone": best_target.zone_id,
            "target_occupancy_rate": best_target.occupancy_rate,
            "message": f"建议将{source_zone.zone_id}的部分人流引导至{best_target.zone_id}"
        }
