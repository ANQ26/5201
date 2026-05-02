"""
传感器网络管理器 - 管理所有传感器并协调数据收集
"""
import threading
import time
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

from config.settings import CAMPUS_ZONES, SENSOR_CONFIG
from sensors.base_sensor import BaseSensor, SensorReading


@dataclass
class ZoneSensorData:
    zone_id: str
    zone_name: str
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    occupancy: Optional[int] = None
    max_capacity: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    readings: Dict[str, SensorReading] = field(default_factory=dict)
    
    @property
    def occupancy_rate(self) -> float:
        if self.max_capacity <= 0 or self.occupancy is None:
            return 0.0
        return self.occupancy / self.max_capacity
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "zone_name": self.zone_name,
            "temperature": self.temperature,
            "humidity": self.humidity,
            "occupancy": self.occupancy,
            "max_capacity": self.max_capacity,
            "occupancy_rate": self.occupancy_rate,
            "timestamp": self.timestamp.isoformat()
        }


class SensorNetwork:
    def __init__(self):
        self.zones: Dict[str, ZoneSensorData] = {}
        self.sensors: Dict[str, Dict[str, BaseSensor]] = {}
        
        self.update_interval = SENSOR_CONFIG.get("update_interval", 5.0)
        self._callbacks: List[Callable] = []
        
        self.running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        
        self._initialize_zones()
    
    def _initialize_zones(self):
        for zone_id, zone_config in CAMPUS_ZONES.items():
            self.zones[zone_id] = ZoneSensorData(
                zone_id=zone_id,
                zone_name=zone_config["name"],
                max_capacity=zone_config["max_capacity"]
            )
            self.sensors[zone_id] = {}
    
    def register_sensor(self, sensor: BaseSensor):
        with self._lock:
            zone_id = sensor.zone_id
            if zone_id not in self.sensors:
                self.sensors[zone_id] = {}
            self.sensors[zone_id][sensor.sensor_id] = sensor
            
            sensor.set_callback(lambda r, zid=zone_id: self._on_sensor_reading(r, zid))
    
    def _on_sensor_reading(self, reading: SensorReading, zone_id: str):
        with self._lock:
            if zone_id not in self.zones:
                return
            
            zone_data = self.zones[zone_id]
            zone_data.readings[reading.sensor_id] = reading
            
            if reading.sensor_type == "temperature":
                zone_data.temperature = reading.value
            elif reading.sensor_type == "humidity":
                zone_data.humidity = reading.value
            elif reading.sensor_type == "occupancy":
                zone_data.occupancy = int(reading.value)
            
            zone_data.timestamp = datetime.now()
        
        self._notify_callbacks(zone_id, reading)
    
    def _notify_callbacks(self, zone_id: str, reading: SensorReading):
        for callback in self._callbacks:
            try:
                callback(zone_id, reading)
            except Exception as e:
                print(f"传感器数据回调执行失败: {e}")
    
    def add_callback(self, callback: Callable):
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def start(self):
        if not self.running:
            self.running = True
            
            for zone_id in self.sensors:
                for sensor in self.sensors[zone_id].values():
                    sensor.start()
            
            self._thread = threading.Thread(target=self._run_monitor, daemon=True)
            self._thread.start()
    
    def stop(self):
        self.running = False
        
        for zone_id in self.sensors:
            for sensor in self.sensors[zone_id].values():
                sensor.stop()
        
        if self._thread:
            self._thread.join(timeout=2.0)
    
    def _run_monitor(self):
        while self.running:
            time.sleep(self.update_interval)
    
    def get_zone_data(self, zone_id: str) -> Optional[ZoneSensorData]:
        with self._lock:
            return self.zones.get(zone_id)
    
    def get_all_zone_data(self) -> Dict[str, ZoneSensorData]:
        with self._lock:
            return self.zones.copy()
    
    def get_sensor_status(self, zone_id: str, sensor_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            if zone_id not in self.sensors:
                return None
            if sensor_id not in self.sensors[zone_id]:
                return None
            return self.sensors[zone_id][sensor_id].get_status()
    
    def get_all_sensors_status(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        with self._lock:
            status = {}
            for zone_id in self.sensors:
                status[zone_id] = {}
                for sensor_id, sensor in self.sensors[zone_id].items():
                    status[zone_id][sensor_id] = sensor.get_status()
            return status
    
    def set_zone_target_temperature(self, zone_id: str, target_temp: float):
        with self._lock:
            if zone_id not in self.sensors:
                return
            
            for sensor_id, sensor in self.sensors[zone_id].items():
                if sensor.sensor_type == "temperature":
                    sensor.set_target_value(target_temp)
    
    def simulate_zone_state(
        self,
        zone_id: str,
        temperature: Optional[float] = None,
        humidity: Optional[float] = None,
        occupancy: Optional[int] = None
    ):
        with self._lock:
            if zone_id not in self.zones:
                return
            
            zone_data = self.zones[zone_id]
            
            if temperature is not None:
                zone_data.temperature = temperature
            if humidity is not None:
                zone_data.humidity = humidity
            if occupancy is not None:
                zone_data.occupancy = min(occupancy, zone_data.max_capacity)
            
            zone_data.timestamp = datetime.now()
    
    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "running": self.running,
                "zones_count": len(self.zones),
                "sensors_count": sum(len(sensors) for sensors in self.sensors.values()),
                "update_interval": self.update_interval,
                "callbacks_count": len(self._callbacks)
            }
