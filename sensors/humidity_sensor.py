"""
湿度传感器 - 模拟校园区域湿度数据采集
"""
import random
from typing import Dict, Any
from .base_sensor import BaseSensor, SensorReading


class HumiditySensor(BaseSensor):
    def __init__(
        self,
        sensor_id: str,
        zone_id: str,
        min_value: float = 20.0,
        max_value: float = 80.0,
        update_interval: float = 5.0,
        noise_level: float = 0.5
    ):
        super().__init__(
            sensor_id=sensor_id,
            zone_id=zone_id,
            sensor_type="humidity",
            unit="%",
            min_value=min_value,
            max_value=max_value,
            update_interval=update_interval,
            noise_level=noise_level
        )
        self._convergence_rate = 0.05
        self._baseline_humidity = (min_value + max_value) / 2
    
    def _update_value(self):
        diff = self.target_value - self.current_value
        
        if abs(diff) > 0.1:
            self.current_value += diff * self._convergence_rate
        
        temp_effect = random.gauss(0, 0.2)
        self.current_value += temp_effect
        
        seasonal_variation = random.gauss(0, 0.3)
        self.current_value += seasonal_variation
        
        self.current_value = max(
            self.min_value,
            min(self.max_value, self.current_value)
        )
    
    def set_baseline(self, value: float):
        self._baseline_humidity = max(
            self.min_value,
            min(self.max_value, value)
        )
        self.set_target_value(self._baseline_humidity)
    
    def get_status(self) -> Dict[str, Any]:
        status = super().get_status()
        status.update({
            "target_humidity": self.target_value,
            "current_humidity": self.current_value,
            "baseline_humidity": self._baseline_humidity
        })
        return status
