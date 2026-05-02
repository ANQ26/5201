"""
温度传感器 - 模拟校园区域温度数据采集
"""
import random
from typing import Dict, Any
from .base_sensor import BaseSensor, SensorReading


class TemperatureSensor(BaseSensor):
    def __init__(
        self,
        sensor_id: str,
        zone_id: str,
        min_value: float = 18.0,
        max_value: float = 35.0,
        update_interval: float = 5.0,
        noise_level: float = 0.3
    ):
        super().__init__(
            sensor_id=sensor_id,
            zone_id=zone_id,
            sensor_type="temperature",
            unit="°C",
            min_value=min_value,
            max_value=max_value,
            update_interval=update_interval,
            noise_level=noise_level
        )
        self._convergence_rate = 0.1
        self._random_walk = 0.0
    
    def _update_value(self):
        diff = self.target_value - self.current_value
        
        if abs(diff) > 0.01:
            self.current_value += diff * self._convergence_rate
        
        self._random_walk += random.gauss(0, 0.05)
        self._random_walk = max(-0.5, min(0.5, self._random_walk))
        self.current_value += self._random_walk * 0.1
        
        self.current_value = max(
            self.min_value,
            min(self.max_value, self.current_value)
        )
    
    def set_target_value(self, value: float):
        super().set_target_value(value)
        self._random_walk = 0.0
    
    def get_status(self) -> Dict[str, Any]:
        status = super().get_status()
        status.update({
            "target_temperature": self.target_value,
            "current_temperature": self.current_value,
            "random_walk_state": self._random_walk
        })
        return status
