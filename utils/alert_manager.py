"""
告警系统 - 阈值监控和告警通知
"""
import threading
import time
from typing import Any, Dict, Optional, List, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from collections import defaultdict


class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertType(Enum):
    TEMPERATURE_HIGH = "temperature_high"
    TEMPERATURE_LOW = "temperature_low"
    HUMIDITY_HIGH = "humidity_high"
    HUMIDITY_LOW = "humidity_low"
    OCCUPANCY_HIGH = "occupancy_high"
    ENERGY_HIGH = "energy_high"
    COMFORT_LOW = "comfort_low"
    SYSTEM_ERROR = "system_error"
    AGENT_FAILURE = "agent_failure"
    SENSOR_FAILURE = "sensor_failure"


@dataclass
class Alert:
    alert_id: str
    alert_type: AlertType
    severity: AlertSeverity
    zone_id: Optional[str]
    message: str
    threshold_value: Optional[float]
    current_value: Optional[float]
    timestamp: datetime = field(default_factory=datetime.now)
    acknowledged: bool = False
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[datetime] = None
    is_active: bool = True
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "alert_type": self.alert_type.value,
            "severity": self.severity.value,
            "zone_id": self.zone_id,
            "message": self.message,
            "threshold_value": self.threshold_value,
            "current_value": self.current_value,
            "timestamp": self.timestamp.isoformat(),
            "acknowledged": self.acknowledged,
            "is_active": self.is_active
        }


class AlertManager:
    _instance: Optional['AlertManager'] = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        from utils.config_manager import config_manager
        
        self._config = config_manager
        self._alerts: Dict[str, Alert] = {}
        self._active_alerts: Dict[str, Alert] = {}
        self._last_alerts: Dict[str, datetime] = defaultdict(lambda: datetime.min)
        self._callbacks: List[Callable[[Alert], None]] = []
        self._lock = threading.Lock()
        self._alert_count = 0
        
        self._cooldown_seconds = self._config.get(
            "alert_config.cooldown_seconds", 60.0
        )
        
        self._initialized = True
    
    def add_callback(self, callback: Callable[[Alert], None]):
        with self._lock:
            self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)
    
    def _generate_alert_id(self) -> str:
        self._alert_count += 1
        return f"ALERT-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{self._alert_count:04d}"
    
    def _should_suppress_alert(self, alert_type: AlertType, zone_id: Optional[str]) -> bool:
        key = f"{alert_type.value}:{zone_id or 'global'}"
        now = datetime.now()
        last_alert = self._last_alerts.get(key, datetime.min)
        elapsed = (now - last_alert).total_seconds()
        return elapsed < self._cooldown_seconds
    
    def _update_last_alert(self, alert_type: AlertType, zone_id: Optional[str]):
        key = f"{alert_type.value}:{zone_id or 'global'}"
        self._last_alerts[key] = datetime.now()
    
    def check_temperature(
        self,
        zone_id: str,
        current_temp: float,
        optimal_temp: float
    ) -> Optional[Alert]:
        high_threshold = self._config.get("alert_config.temperature_high_threshold", 30.0)
        low_threshold = self._config.get("alert_config.temperature_low_threshold", 18.0)
        
        if current_temp > high_threshold:
            if self._should_suppress_alert(AlertType.TEMPERATURE_HIGH, zone_id):
                return None
            
            self._update_last_alert(AlertType.TEMPERATURE_HIGH, zone_id)
            return self._create_alert(
                alert_type=AlertType.TEMPERATURE_HIGH,
                severity=AlertSeverity.WARNING,
                zone_id=zone_id,
                message=f"温度过高: {current_temp:.1f}°C (阈值: {high_threshold}°C)",
                threshold_value=high_threshold,
                current_value=current_temp
            )
        
        if current_temp < low_threshold:
            if self._should_suppress_alert(AlertType.TEMPERATURE_LOW, zone_id):
                return None
            
            self._update_last_alert(AlertType.TEMPERATURE_LOW, zone_id)
            return self._create_alert(
                alert_type=AlertType.TEMPERATURE_LOW,
                severity=AlertSeverity.WARNING,
                zone_id=zone_id,
                message=f"温度过低: {current_temp:.1f}°C (阈值: {low_threshold}°C)",
                threshold_value=low_threshold,
                current_value=current_temp
            )
        
        return None
    
    def check_humidity(
        self,
        zone_id: str,
        current_humidity: float
    ) -> Optional[Alert]:
        high_threshold = self._config.get("alert_config.humidity_high_threshold", 70.0)
        low_threshold = self._config.get("alert_config.humidity_low_threshold", 30.0)
        
        if current_humidity > high_threshold:
            if self._should_suppress_alert(AlertType.HUMIDITY_HIGH, zone_id):
                return None
            
            self._update_last_alert(AlertType.HUMIDITY_HIGH, zone_id)
            return self._create_alert(
                alert_type=AlertType.HUMIDITY_HIGH,
                severity=AlertSeverity.WARNING,
                zone_id=zone_id,
                message=f"湿度过高: {current_humidity:.1f}% (阈值: {high_threshold}%)",
                threshold_value=high_threshold,
                current_value=current_humidity
            )
        
        if current_humidity < low_threshold:
            if self._should_suppress_alert(AlertType.HUMIDITY_LOW, zone_id):
                return None
            
            self._update_last_alert(AlertType.HUMIDITY_LOW, zone_id)
            return self._create_alert(
                alert_type=AlertType.HUMIDITY_LOW,
                severity=AlertSeverity.WARNING,
                zone_id=zone_id,
                message=f"湿度过低: {current_humidity:.1f}% (阈值: {low_threshold}%)",
                threshold_value=low_threshold,
                current_value=current_humidity
            )
        
        return None
    
    def check_occupancy(
        self,
        zone_id: str,
        occupancy_rate: float
    ) -> Optional[Alert]:
        high_threshold = self._config.get("alert_config.occupancy_high_threshold", 0.9)
        
        if occupancy_rate > high_threshold:
            if self._should_suppress_alert(AlertType.OCCUPANCY_HIGH, zone_id):
                return None
            
            self._update_last_alert(AlertType.OCCUPANCY_HIGH, zone_id)
            return self._create_alert(
                alert_type=AlertType.OCCUPANCY_HIGH,
                severity=AlertSeverity.ERROR,
                zone_id=zone_id,
                message=f"人流密度过高: {occupancy_rate*100:.0f}% (阈值: {high_threshold*100:.0f}%)",
                threshold_value=high_threshold,
                current_value=occupancy_rate
            )
        
        return None
    
    def check_comfort(
        self,
        zone_id: str,
        comfort_score: float,
        min_comfort: float = 0.5
    ) -> Optional[Alert]:
        if comfort_score < min_comfort:
            if self._should_suppress_alert(AlertType.COMFORT_LOW, zone_id):
                return None
            
            self._update_last_alert(AlertType.COMFORT_LOW, zone_id)
            return self._create_alert(
                alert_type=AlertType.COMFORT_LOW,
                severity=AlertSeverity.WARNING,
                zone_id=zone_id,
                message=f"舒适度过低: {comfort_score:.2f} (最低要求: {min_comfort})",
                threshold_value=min_comfort,
                current_value=comfort_score
            )
        
        return None
    
    def _create_alert(
        self,
        alert_type: AlertType,
        severity: AlertSeverity,
        zone_id: Optional[str],
        message: str,
        threshold_value: Optional[float] = None,
        current_value: Optional[float] = None
    ) -> Alert:
        alert = Alert(
            alert_id=self._generate_alert_id(),
            alert_type=alert_type,
            severity=severity,
            zone_id=zone_id,
            message=message,
            threshold_value=threshold_value,
            current_value=current_value
        )
        
        with self._lock:
            self._alerts[alert.alert_id] = alert
            self._active_alerts[alert.alert_id] = alert
        
        for callback in self._callbacks:
            try:
                callback(alert)
            except Exception:
                pass
        
        from utils.database import db_manager
        try:
            db_manager.insert_alert(
                alert_type=alert_type.value,
                message=message,
                zone_id=zone_id,
                threshold_value=threshold_value,
                current_value=current_value,
                severity=severity.value
            )
        except Exception:
            pass
        
        from utils.logger import system_logger
        log_level_map = {
            AlertSeverity.INFO: "INFO",
            AlertSeverity.WARNING: "WARNING",
            AlertSeverity.ERROR: "ERROR",
            AlertSeverity.CRITICAL: "CRITICAL"
        }
        system_logger.log_alert(
            alert_type=alert_type.value,
            zone_id=zone_id or "global",
            message=message,
            threshold=threshold_value,
            value=current_value
        )
        
        return alert
    
    def acknowledge_alert(self, alert_id: str, username: str) -> bool:
        with self._lock:
            if alert_id in self._alerts:
                alert = self._alerts[alert_id]
                alert.acknowledged = True
                alert.acknowledged_by = username
                alert.acknowledged_at = datetime.now()
                alert.is_active = False
                
                if alert_id in self._active_alerts:
                    del self._active_alerts[alert_id]
                
                from utils.database import db_manager
                try:
                    db_manager.acknowledge_alert(int(alert_id.split('-')[-1]), username)
                except Exception:
                    pass
                
                return True
            return False
    
    def get_active_alerts(self) -> List[Alert]:
        with self._lock:
            return list(self._active_alerts.values())
    
    def get_recent_alerts(self, count: int = 50) -> List[Alert]:
        with self._lock:
            sorted_alerts = sorted(
                self._alerts.values(),
                key=lambda a: a.timestamp,
                reverse=True
            )
            return sorted_alerts[:count]
    
    def get_alerts_by_zone(self, zone_id: str) -> List[Alert]:
        with self._lock:
            return [
                alert for alert in self._alerts.values()
                if alert.zone_id == zone_id
            ]
    
    def check_zone_status(self) -> Dict[str, Any]:
        with self._lock:
            severity_counts = {s: 0 for s in AlertSeverity}
            type_counts = {t: 0 for t in AlertType}
            
            for alert in self._active_alerts.values():
                severity_counts[alert.severity] += 1
                type_counts[alert.alert_type] += 1
            
            return {
                "active_alerts_count": len(self._active_alerts),
                "total_alerts_count": len(self._alerts),
                "severity_distribution": {k.value: v for k, v in severity_counts.items()},
                "type_distribution": {k.value: v for k, v in type_counts.items()}
            }


alert_manager = AlertManager()
