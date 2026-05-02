"""
智能体增强模块 - 自适应学习、预测功能、冲突协商增强
"""
import threading
import math
from typing import Any, Dict, Optional, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque
from enum import Enum
import random


class PredictionType(Enum):
    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    OCCUPANCY = "occupancy"
    ENERGY = "energy"


@dataclass
class Prediction:
    prediction_type: PredictionType
    zone_id: str
    predicted_value: float
    confidence: float
    timestamp: datetime = field(default_factory=datetime.now)
    prediction_horizon_minutes: float = 30.0
    actual_value: Optional[float] = None


@dataclass
class LearningState:
    zone_id: str
    success_count: int = 0
    failure_count: int = 0
    total_reward: float = 0.0
    last_update: datetime = field(default_factory=datetime.now)
    
    q_values: Dict[str, float] = field(default_factory=dict)
    visit_counts: Dict[str, int] = field(default_factory=dict)
    
    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        if total == 0:
            return 0.5
        return self.success_count / total


class SimplePredictor:
    def __init__(self, history_size: int = 100):
        self._history: Dict[str, deque] = {}
        self._history_size = history_size
        self._lock = threading.Lock()
    
    def add_observation(self, key: str, value: float, timestamp: Optional[datetime] = None):
        with self._lock:
            if key not in self._history:
                self._history[key] = deque(maxlen=self._history_size)
            self._history[key].append((value, timestamp or datetime.now()))
    
    def predict_linear(self, key: str, steps_ahead: int = 1) -> Tuple[float, float]:
        with self._lock:
            if key not in self._history or len(self._history[key]) < 3:
                if key in self._history and self._history[key]:
                    return self._history[key][-1][0], 0.5
                return 0.0, 0.0
            
            history = list(self._history[key])
            values = [h[0] for h in history]
            
            n = len(values)
            sum_x = sum(range(n))
            sum_y = sum(values)
            sum_xy = sum(i * v for i, v in enumerate(values))
            sum_x2 = sum(i * i for i in range(n))
            
            denominator = n * sum_x2 - sum_x * sum_x
            if denominator == 0:
                return values[-1], 0.5
            
            slope = (n * sum_xy - sum_x * sum_y) / denominator
            intercept = (sum_y - slope * sum_x) / n
            
            predicted = intercept + slope * (n + steps_ahead - 1)
            
            residuals = [values[i] - (intercept + slope * i) for i in range(n)]
            std_dev = math.sqrt(sum(r * r for r in residuals) / n) if n > 0 else 0
            
            confidence = max(0.1, min(0.95, 1.0 - std_dev / (abs(values[-1]) + 1e-10)))
            
            return predicted, confidence
    
    def predict_ma(self, key: str, window: int = 5) -> Tuple[float, float]:
        with self._lock:
            if key not in self._history or len(self._history[key]) < 1:
                return 0.0, 0.0
            
            values = [h[0] for h in self._history[key]]
            window = min(window, len(values))
            
            recent = values[-window:]
            predicted = sum(recent) / window
            
            if len(recent) > 1:
                variance = sum((v - predicted) ** 2 for v in recent) / len(recent)
                std_dev = math.sqrt(variance)
                confidence = max(0.3, min(0.9, 1.0 - std_dev / (abs(predicted) + 1e-10)))
            else:
                confidence = 0.5
            
            return predicted, confidence
    
    def predict_ewma(self, key: str, alpha: float = 0.3) -> Tuple[float, float]:
        with self._lock:
            if key not in self._history or len(self._history[key]) < 1:
                return 0.0, 0.0
            
            values = [h[0] for h in self._history[key]]
            
            ewma = values[0]
            for v in values[1:]:
                ewma = alpha * v + (1 - alpha) * ewma
            
            confidence = min(0.9, 0.5 + len(values) * 0.02)
            
            return ewma, confidence
    
    def predict_with_trend(self, key: str) -> Tuple[float, float]:
        with self._lock:
            if key not in self._history or len(self._history[key]) < 5:
                return self.predict_linear(key)
            
            history = list(self._history[key])
            values = [h[0] for h in history]
            
            recent = values[-10:]
            trend = (recent[-1] - recent[0]) / len(recent)
            
            ma_pred, ma_conf = self.predict_ma(key, 5)
            
            predicted = ma_pred + trend * 2
            
            confidence = min(0.95, ma_conf + 0.1 if abs(trend) < 1 else ma_conf - 0.1)
            
            return predicted, max(0.1, confidence)


class AdaptiveLearner:
    def __init__(self, learning_rate: float = 0.01, discount_factor: float = 0.9):
        self._learning_rate = learning_rate
        self._discount_factor = discount_factor
        self._epsilon = 0.1
        
        self._learning_states: Dict[str, LearningState] = {}
        self._lock = threading.Lock()
        
        self._predictor = SimplePredictor()
    
    def get_learning_state(self, zone_id: str) -> LearningState:
        with self._lock:
            if zone_id not in self._learning_states:
                self._learning_states[zone_id] = LearningState(zone_id=zone_id)
            return self._learning_states[zone_id]
    
    def update_reward(
        self,
        zone_id: str,
        action: str,
        reward: float,
        success: bool
    ):
        with self._lock:
            state = self.get_learning_state(zone_id)
            
            if success:
                state.success_count += 1
            else:
                state.failure_count += 1
            
            state.total_reward += reward
            state.last_update = datetime.now()
            
            if action not in state.q_values:
                state.q_values[action] = 0.0
                state.visit_counts[action] = 0
            
            state.visit_counts[action] += 1
            
            current_q = state.q_values[action]
            state.q_values[action] = current_q + self._learning_rate * (reward - current_q)
    
    def select_action(
        self,
        zone_id: str,
        available_actions: List[str]
    ) -> str:
        with self._lock:
            state = self.get_learning_state(zone_id)
            
            if random.random() < self._epsilon:
                return random.choice(available_actions) if available_actions else ""
            
            best_q = float('-inf')
            best_action = available_actions[0] if available_actions else ""
            
            for action in available_actions:
                q_value = state.q_values.get(action, 0.0)
                if q_value > best_q:
                    best_q = q_value
                    best_action = action
            
            return best_action
    
    def get_action_value(self, zone_id: str, action: str) -> float:
        with self._lock:
            state = self.get_learning_state(zone_id)
            return state.q_values.get(action, 0.0)
    
    def add_observation(
        self,
        zone_id: str,
        observation_type: str,
        value: float
    ):
        key = f"{zone_id}:{observation_type}"
        self._predictor.add_observation(key, value)
    
    def predict(
        self,
        zone_id: str,
        prediction_type: PredictionType,
        horizon_minutes: float = 30.0
    ) -> Prediction:
        key = f"{zone_id}:{prediction_type.value}"
        
        predicted_value, confidence = self._predictor.predict_with_trend(key)
        
        return Prediction(
            prediction_type=prediction_type,
            zone_id=zone_id,
            predicted_value=predicted_value,
            confidence=confidence,
            prediction_horizon_minutes=horizon_minutes
        )
    
    def get_statistics(self, zone_id: str) -> Dict[str, Any]:
        with self._lock:
            state = self.get_learning_state(zone_id)
            return {
                "zone_id": zone_id,
                "success_count": state.success_count,
                "failure_count": state.failure_count,
                "success_rate": state.success_rate,
                "total_reward": state.total_reward,
                "last_update": state.last_update.isoformat() if state.last_update else None,
                "learned_actions": len(state.q_values),
                "q_values": dict(state.q_values)
            }


class EnhancedNegotiation:
    def __init__(self):
        self._learner = AdaptiveLearner()
        self._negotiation_history: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
    
    def record_negotiation_result(
        self,
        zone_id: str,
        convergence_score: float,
        rounds: int,
        winner: str,
        reward: float
    ):
        with self._lock:
            success = convergence_score > 0.8
            action = f"negotiate_{winner}"
            
            self._learner.update_reward(
                zone_id=zone_id,
                action=action,
                reward=reward,
                success=success
            )
            
            self._negotiation_history.append({
                "zone_id": zone_id,
                "convergence_score": convergence_score,
                "rounds": rounds,
                "winner": winner,
                "reward": reward,
                "timestamp": datetime.now()
            })
    
    def get_adaptive_compromise_factor(
        self,
        zone_id: str,
        agent_priorities: Dict[str, float]
    ) -> Dict[str, float]:
        factors = {}
        
        for agent_id, priority in agent_priorities.items():
            action_value = self._learner.get_action_value(
                zone_id,
                f"negotiate_{agent_id}"
            )
            
            adjusted_priority = priority * (1.0 + action_value * 0.1)
            factors[agent_id] = adjusted_priority
        
        total = sum(factors.values())
        if total > 0:
            factors = {k: v / total for k, v in factors.items()}
        
        return factors
    
    def predict_conflict_level(
        self,
        zone_id: str,
        current_temp: float,
        occupancy_rate: float
    ) -> float:
        if occupancy_rate > 0.8:
            return 0.7
        elif occupancy_rate > 0.5:
            return 0.4
        else:
            return 0.2
    
    def get_learner(self) -> AdaptiveLearner:
        return self._learner


adaptive_learner = AdaptiveLearner()
enhanced_negotiation = EnhancedNegotiation()
