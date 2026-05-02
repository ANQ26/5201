"""
基础传感器类
"""
import threading
import time
import random
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SensorReading:
    sensor_id: str
    zone_id: str
    sensor_type: str
    value: float
    unit: str
    timestamp: datetime = field(default_factory=datetime.now)
    confidence: float = 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "sensor_id": self.sensor_id,
            "zone_id": self.zone_id,
            "sensor_type": self.sensor_type,
            "value": self.value,
            "unit": self.unit,
            "timestamp": self.timestamp.isoformat(),
            "confidence": self.confidence
        }


class BaseSensor(ABC):
    def __init__(
        self,
        sensor_id: str,
        zone_id: str,
        sensor_type: str,
        unit: str,
        min_value: float,
        max_value: float,
        update_interval: float = 5.0,
        noise_level: float = 0.1
    ):
        self.sensor_id = sensor_id
        self.zone_id = zone_id
        self.sensor_type = sensor_type
        self.unit = unit
        self.min_value = min_value
        self.max_value = max_value
        self.update_interval = update_interval
        self.noise_level = noise_level
        
        self.current_value: float = (min_value + max_value) / 2
        self.target_value: float = self.current_value
        self.last_reading: Optional[SensorReading] = None
        self.reading_history: list = []
        
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._callback = None
        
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
            self._update_value()
            self._create_reading()
            time.sleep(self.update_interval)
    
    @abstractmethod
    def _update_value(self):
        pass
    
    def _create_reading(self):
        with self._lock:
            noise = random.gauss(0, self.noise_level)
            value = max(self.min_value, min(self.max_value, self.current_value + noise))
            
            reading = SensorReading(
                sensor_id=self.sensor_id,
                zone_id=self.zone_id,
                sensor_type=self.sensor_type,
                value=value,
                unit=self.unit,
                confidence=1.0 - min(0.5, self.noise_level * 0.5)
            )
            
            self.last_reading = reading
            self.reading_history.append(reading)
            
            if len(self.reading_history) > 100:
                self.reading_history = self.reading_history[-100:]
        
        if self._callback:
            self._callback(reading)
    
    def set_callback(self, callback):
        self._callback = callback
    
    def get_reading(self) -> Optional[SensorReading]:
        with self._lock:
            return self.last_reading
    
    def get_history(self, last_n: int = 10) -> list:
        with self._lock:
            return self.reading_history[-last_n:]
    
    def set_target_value(self, value: float):
        with self._lock:
            self.target_value = max(self.min_value, min(self.max_value, value))
    
    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "sensor_id": self.sensor_id,
                "zone_id": self.zone_id,
                "sensor_type": self.sensor_type,
                "unit": self.unit,
                "current_value": self.current_value,
                "target_value": self.target_value,
                "min_value": self.min_value,
                "max_value": self.max_value,
                "update_interval": self.update_interval,
                "noise_level": self.noise_level,
                "running": self.running,
                "last_reading": self.last_reading.to_dict() if self.last_reading else None,
                "history_count": len(self.reading_history)
            }
