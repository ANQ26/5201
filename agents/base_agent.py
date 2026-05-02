"""
基础智能体类
"""
import threading
import time
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AgentMessage:
    sender: str
    receiver: str
    message_type: str
    content: Dict[str, Any]
    timestamp: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sender": self.sender,
            "receiver": self.receiver,
            "message_type": self.message_type,
            "content": self.content,
            "timestamp": self.timestamp.isoformat()
        }


@dataclass
class ZoneState:
    zone_id: str
    temperature: float
    humidity: float
    occupancy: int
    max_capacity: int
    energy_consumption: float
    optimal_temp: float
    optimal_humidity: float
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def occupancy_rate(self) -> float:
        return self.occupancy / self.max_capacity if self.max_capacity > 0 else 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "temperature": self.temperature,
            "humidity": self.humidity,
            "occupancy": self.occupancy,
            "max_capacity": self.max_capacity,
            "energy_consumption": self.energy_consumption,
            "optimal_temp": self.optimal_temp,
            "optimal_humidity": self.optimal_humidity,
            "occupancy_rate": self.occupancy_rate,
            "timestamp": self.timestamp.isoformat()
        }


class BaseAgent(ABC):
    def __init__(
        self,
        agent_id: str,
        name: str,
        priority: float = 0.5,
        config: Optional[Dict[str, Any]] = None
    ):
        self.agent_id = agent_id
        self.name = name
        self.priority = priority
        self.config = config or {}
        self.message_inbox: List[AgentMessage] = []
        self.message_outbox: List[AgentMessage] = []
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.negotiation_round = 0
        self.current_proposal: Optional[Dict[str, Any]] = None
        self.best_proposal: Optional[Dict[str, Any]] = None
        
    def start(self):
        if not self.running:
            self.running = True
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
    
    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=2.0)
    
    def _run_loop(self):
        while self.running:
            self._process_messages()
            self._cycle()
            time.sleep(0.1)
    
    @abstractmethod
    def _cycle(self):
        pass
    
    def _process_messages(self):
        with self._lock:
            messages = self.message_inbox.copy()
            self.message_inbox.clear()
        
        for msg in messages:
            self._handle_message(msg)
    
    @abstractmethod
    def _handle_message(self, message: AgentMessage):
        pass
    
    def send_message(self, receiver: str, message_type: str, content: Dict[str, Any]):
        msg = AgentMessage(
            sender=self.agent_id,
            receiver=receiver,
            message_type=message_type,
            content=content
        )
        with self._lock:
            self.message_outbox.append(msg)
    
    def receive_message(self, message: AgentMessage):
        with self._lock:
            self.message_inbox.append(message)
    
    def get_outbox_messages(self) -> List[AgentMessage]:
        with self._lock:
            messages = self.message_outbox.copy()
            self.message_outbox.clear()
        return messages
    
    @abstractmethod
    def evaluate_proposal(self, proposal: Dict[str, Any], zone_state: ZoneState) -> float:
        pass
    
    @abstractmethod
    def generate_proposal(self, zone_state: ZoneState) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def calculate_utility(self, zone_state: ZoneState) -> float:
        pass
    
    def get_status(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "priority": self.priority,
            "running": self.running,
            "negotiation_round": self.negotiation_round,
            "inbox_size": len(self.message_inbox),
            "outbox_size": len(self.message_outbox)
        }
