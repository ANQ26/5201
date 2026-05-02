"""
人流密度传感器 - 模拟校园区域人流数据采集
"""
import random
import threading
from typing import Dict, Any, Optional
from .base_sensor import BaseSensor, SensorReading


class OccupancySensor(BaseSensor):
    def __init__(
        self,
        sensor_id: str,
        zone_id: str,
        max_capacity: int = 100,
        update_interval: float = 5.0,
        noise_level: float = 0.1
    ):
        super().__init__(
            sensor_id=sensor_id,
            zone_id=zone_id,
            sensor_type="occupancy",
            unit="people",
            min_value=0,
            max_value=max_capacity,
            update_interval=update_interval,
            noise_level=noise_level
        )
        self.max_capacity = max_capacity
        self._target_occupancy = int(max_capacity * 0.3)
        self._change_rate = 0.1
        self._incoming_flow = 0.0
        self._outgoing_flow = 0.0
        self._flow_lock = threading.Lock()
    
    def _update_value(self):
        with self._flow_lock:
            net_flow = self._incoming_flow - self._outgoing_flow
            self.current_value += net_flow * self._change_rate
            
            diff = self._target_occupancy - self.current_value
            if abs(diff) > 5:
                self.current_value += diff * 0.02
            
            random_variation = random.gauss(0, self.max_capacity * 0.01)
            self.current_value += random_variation
            
            self.current_value = max(
                self.min_value,
                min(self.max_capacity, self.current_value)
            )
            
            self._incoming_flow *= 0.9
            self._outgoing_flow *= 0.9
    
    def set_target_occupancy(self, value: int):
        self._target_occupancy = max(
            self.min_value,
            min(self.max_capacity, value)
        )
    
    def set_incoming_flow(self, flow_rate: float):
        with self._flow_lock:
            self._incoming_flow = max(0, flow_rate)
    
    def set_outgoing_flow(self, flow_rate: float):
        with self._flow_lock:
            self._outgoing_flow = max(0, flow_rate)
    
    def simulate_peak_hour(self):
        with self._flow_lock:
            self._incoming_flow = self.max_capacity * 0.1
            self._outgoing_flow = 0
    
    def simulate_low_usage(self):
        with self._flow_lock:
            self._incoming_flow = 0
            self._outgoing_flow = self.max_capacity * 0.05
    
    def get_occupancy_rate(self) -> float:
        return self.current_value / self.max_capacity if self.max_capacity > 0 else 0.0
    
    def get_status(self) -> Dict[str, Any]:
        status = super().get_status()
        status.update({
            "max_capacity": self.max_capacity,
            "current_occupancy": int(self.current_value),
            "target_occupancy": self._target_occupancy,
            "occupancy_rate": self.get_occupancy_rate(),
            "incoming_flow": self._incoming_flow,
            "outgoing_flow": self._outgoing_flow
        })
        return status
