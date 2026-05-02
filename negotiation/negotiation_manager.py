"""
协商管理器 - 负责多智能体之间的协商协调
"""
import threading
import time
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from config.settings import NEGOTIATION_CONFIG
from agents.base_agent import BaseAgent, ZoneState, AgentMessage


class NegotiationStatus(Enum):
    IDLE = "idle"
    INITIATING = "initiating"
    PROPOSING = "proposing"
    EVALUATING = "evaluating"
    COMPROMISING = "compromising"
    CONVERGED = "converged"
    TIMEOUT = "timeout"
    FAILED = "failed"


@dataclass
class NegotiationResult:
    zone_id: str
    status: NegotiationStatus
    final_proposal: Optional[Dict[str, Any]] = None
    rounds: int = 0
    convergence_score: float = 0.0
    agent_scores: Dict[str, float] = field(default_factory=dict)
    reasoning: str = ""
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "status": self.status.value,
            "final_proposal": self.final_proposal,
            "rounds": self.rounds,
            "convergence_score": self.convergence_score,
            "agent_scores": self.agent_scores,
            "reasoning": self.reasoning,
            "timestamp": self.timestamp.isoformat()
        }


class NegotiationManager:
    def __init__(self):
        self.agents: Dict[str, BaseAgent] = {}
        self.max_rounds = NEGOTIATION_CONFIG.get("max_rounds", 10)
        self.convergence_threshold = NEGOTIATION_CONFIG.get("convergence_threshold", 0.05)
        self.compromise_factor = NEGOTIATION_CONFIG.get("compromise_factor", 0.5)
        self.time_weight = NEGOTIATION_CONFIG.get("time_weight", 0.1)
        
        self.current_negotiation: Optional[str] = None
        self.negotiation_history: List[NegotiationResult] = []
        self._lock = threading.Lock()
        
    def register_agent(self, agent: BaseAgent):
        with self._lock:
            self.agents[agent.agent_id] = agent
            
    def unregister_agent(self, agent_id: str):
        with self._lock:
            if agent_id in self.agents:
                del self.agents[agent_id]
    
    def get_agents(self) -> Dict[str, BaseAgent]:
        with self._lock:
            return self.agents.copy()
    
    def initiate_negotiation(
        self,
        zone_id: str,
        zone_state: ZoneState
    ) -> NegotiationResult:
        with self._lock:
            if not self.agents:
                return NegotiationResult(
                    zone_id=zone_id,
                    status=NegotiationStatus.FAILED,
                    reasoning="没有注册的智能体可参与协商"
                )
            
            self.current_negotiation = zone_id
            
            proposals = self._collect_proposals(zone_state)
            
            if not proposals:
                return NegotiationResult(
                    zone_id=zone_id,
                    status=NegotiationStatus.FAILED,
                    reasoning="智能体未能生成有效提案"
                )
            
            current_round = 0
            convergence_score = 0.0
            best_proposal = None
            best_scores = {}
            
            while current_round < self.max_rounds:
                scores = self._evaluate_proposals(proposals, zone_state)
                convergence_score = self._calculate_convergence(proposals)
                
                if convergence_score >= (1.0 - self.convergence_threshold):
                    best_proposal, best_scores = self._select_best_proposal(proposals, scores)
                    break
                
                if current_round < self.max_rounds - 1:
                    proposals = self._generate_compromised_proposals(
                        proposals,
                        scores,
                        zone_state,
                        current_round
                    )
                
                current_round += 1
            
            if best_proposal is None:
                best_proposal, best_scores = self._select_best_proposal(proposals, scores)
            
            status = (
                NegotiationStatus.CONVERGED
                if convergence_score >= (1.0 - self.convergence_threshold)
                else NegotiationStatus.TIMEOUT
            )
            
            result = NegotiationResult(
                zone_id=zone_id,
                status=status,
                final_proposal=best_proposal,
                rounds=current_round,
                convergence_score=convergence_score,
                agent_scores=best_scores,
                reasoning=self._generate_negotiation_reasoning(
                    zone_state, best_proposal, best_scores, convergence_score, current_round
                )
            )
            
            self.negotiation_history.append(result)
            self.current_negotiation = None
            
            return result
    
    def _collect_proposals(
        self,
        zone_state: ZoneState
    ) -> Dict[str, Dict[str, Any]]:
        proposals = {}
        
        for agent_id, agent in self.agents.items():
            try:
                proposal = agent.generate_proposal(zone_state)
                if proposal:
                    proposals[agent_id] = proposal
            except Exception as e:
                print(f"智能体 {agent_id} 生成提案失败: {e}")
        
        return proposals
    
    def _evaluate_proposals(
        self,
        proposals: Dict[str, Dict[str, Any]],
        zone_state: ZoneState
    ) -> Dict[str, Dict[str, float]]:
        scores = {}
        
        for evaluator_id, evaluator in self.agents.items():
            evaluator_scores = {}
            for proposer_id, proposal in proposals.items():
                try:
                    score = evaluator.evaluate_proposal(proposal, zone_state)
                    evaluator_scores[proposer_id] = score
                except Exception as e:
                    print(f"智能体 {evaluator_id} 评估 {proposer_id} 的提案失败: {e}")
                    evaluator_scores[proposer_id] = 0.0
            scores[evaluator_id] = evaluator_scores
        
        return scores
    
    def _calculate_convergence(
        self,
        proposals: Dict[str, Dict[str, Any]]
    ) -> float:
        if len(proposals) < 2:
            return 1.0
        
        temps = []
        for proposal in proposals.values():
            if "target_temperature" in proposal:
                temps.append(proposal["target_temperature"])
        
        if len(temps) < 2:
            return 0.5
        
        max_temp = max(temps)
        min_temp = min(temps)
        temp_range = max_temp - min_temp
        
        if temp_range == 0:
            return 1.0
        
        convergence = 1.0 - min(1.0, temp_range / 10.0)
        return convergence
    
    def _generate_compromised_proposals(
        self,
        proposals: Dict[str, Dict[str, Any]],
        scores: Dict[str, Dict[str, float]],
        zone_state: ZoneState,
        current_round: int
    ) -> Dict[str, Dict[str, Any]]:
        compromised = {}
        time_factor = current_round / self.max_rounds
        
        for agent_id, agent in self.agents.items():
            if agent_id not in proposals:
                continue
            
            original_proposal = proposals[agent_id]
            
            avg_scores = {}
            for proposer_id in proposals:
                total_score = 0.0
                count = 0
                for evaluator_id in scores:
                    if proposer_id in scores[evaluator_id]:
                        total_score += scores[evaluator_id][proposer_id] * self.agents[evaluator_id].priority
                        count += self.agents[evaluator_id].priority
                
                if count > 0:
                    avg_scores[proposer_id] = total_score / count
            
            if not avg_scores:
                compromised[agent_id] = original_proposal
                continue
            
            best_proposer_id = max(avg_scores.keys(), key=lambda pid: avg_scores[pid])
            
            if best_proposer_id == agent_id:
                compromised[agent_id] = original_proposal
            else:
                best_proposal = proposals[best_proposer_id]
                compromise_factor = self.compromise_factor + time_factor * self.time_weight
                
                try:
                    new_proposal = agent.compromise_proposal(
                        original_proposal,
                        best_proposal,
                        min(0.8, compromise_factor)
                    )
                    compromised[agent_id] = new_proposal
                except Exception as e:
                    print(f"智能体 {agent_id} 妥协提案失败: {e}")
                    compromised[agent_id] = original_proposal
        
        return compromised
    
    def _select_best_proposal(
        self,
        proposals: Dict[str, Dict[str, Any]],
        scores: Dict[str, Dict[str, float]]
    ) -> Tuple[Optional[Dict[str, Any]], Dict[str, float]]:
        if not proposals:
            return None, {}
        
        weighted_scores = {}
        total_priority = sum(agent.priority for agent in self.agents.values())
        
        for proposer_id in proposals:
            total_score = 0.0
            for evaluator_id, evaluator in self.agents.items():
                if proposer_id in scores.get(evaluator_id, {}):
                    total_score += (
                        scores[evaluator_id][proposer_id] * 
                        (evaluator.priority / total_priority if total_priority > 0 else 1.0)
                    )
            weighted_scores[proposer_id] = total_score
        
        best_proposer_id = max(weighted_scores.keys(), key=lambda pid: weighted_scores[pid])
        
        return proposals[best_proposer_id], weighted_scores
    
    def _generate_negotiation_reasoning(
        self,
        zone_state: ZoneState,
        best_proposal: Optional[Dict[str, Any]],
        agent_scores: Dict[str, float],
        convergence_score: float,
        rounds: int
    ) -> str:
        reasons = []
        
        if convergence_score >= 0.9:
            reasons.append(f"智能体快速达成共识（收敛度{convergence_score*100:.1f}%），经过{rounds}轮协商")
        elif convergence_score >= 0.7:
            reasons.append(f"经过{rounds}轮协商，智能体基本达成共识（收敛度{convergence_score*100:.1f}%）")
        else:
            reasons.append(f"经过{rounds}轮协商后达到最大轮次限制（收敛度{convergence_score*100:.1f}%）")
        
        if best_proposal:
            target_temp = best_proposal.get("target_temperature", zone_state.temperature)
            temp_diff = target_temp - zone_state.temperature
            
            if abs(temp_diff) > 0.1:
                direction = "升高" if temp_diff > 0 else "降低"
                reasons.append(f"建议将目标温度{direction}{abs(temp_diff):.1f}°C，从{zone_state.temperature:.1f}°C调整为{target_temp:.1f}°C")
            
            if "reasoning" in best_proposal:
                reasons.append(f"决策依据：{best_proposal['reasoning']}")
        
        if agent_scores:
            best_agent = max(agent_scores.keys(), key=lambda aid: agent_scores[aid])
            reasons.append(f"最优提案来自{best_agent}，综合评分{agent_scores[best_agent]:.3f}")
        
        return "；".join(reasons)
    
    def get_negotiation_history(self, zone_id: Optional[str] = None, last_n: int = 10) -> List[NegotiationResult]:
        with self._lock:
            history = self.negotiation_history
            
            if zone_id:
                history = [h for h in history if h.zone_id == zone_id]
            
            return history[-last_n:]
    
    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "registered_agents": list(self.agents.keys()),
                "current_negotiation": self.current_negotiation,
                "history_count": len(self.negotiation_history),
                "max_rounds": self.max_rounds,
                "convergence_threshold": self.convergence_threshold
            }
