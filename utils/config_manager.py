"""
配置管理系统 - 独立的配置管理，支持热更新
"""
import os
import json
import threading
from typing import Any, Dict, Optional, Callable
from dataclasses import dataclass, field, asdict, is_dataclass
from datetime import datetime
from pathlib import Path


class ConfigUpdateEvent:
    def __init__(self, key: str, old_value: Any, new_value: Any):
        self.key = key
        self.old_value = old_value
        self.new_value = new_value
        self.timestamp = datetime.now()


class ConfigManager:
    _instance: Optional['ConfigManager'] = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, config_dir: Optional[str] = None):
        if self._initialized:
            return
        
        from config.settings import DATA_CONFIG, BASE_DIR
        
        if config_dir is None:
            config_dir = DATA_CONFIG.get("data_directory", os.path.join(BASE_DIR, "data"))
        
        self._config_dir = Path(config_dir)
        self._config_dir.mkdir(parents=True, exist_ok=True)
        
        self._config: Dict[str, Any] = {}
        self._default_config: Dict[str, Any] = {}
        self._callbacks: Dict[str, list[Callable]] = {}
        self._global_callbacks: list[Callable] = []
        self._lock = threading.Lock()
        
        self._load_defaults()
        self._load_user_config()
        
        self._initialized = True
    
    def _load_defaults(self):
        from config.settings import (
            CAMPUS_ZONES, AGENT_CONFIG, SENSOR_CONFIG,
            NEGOTIATION_CONFIG, WEB_CONFIG, DATA_CONFIG
        )
        
        self._default_config = {
            "campus_zones": CAMPUS_ZONES,
            "agent_config": AGENT_CONFIG,
            "sensor_config": SENSOR_CONFIG,
            "negotiation_config": NEGOTIATION_CONFIG,
            "web_config": WEB_CONFIG,
            "data_config": DATA_CONFIG,
            "alert_config": {
                "temperature_high_threshold": 30.0,
                "temperature_low_threshold": 18.0,
                "humidity_high_threshold": 70.0,
                "humidity_low_threshold": 30.0,
                "occupancy_high_threshold": 0.9,
                "cooldown_seconds": 60.0
            },
            "security_config": {
                "session_timeout_minutes": 30,
                "max_login_attempts": 5,
                "lockout_minutes": 15,
                "require_https": False
            },
            "learning_config": {
                "enabled": True,
                "learning_rate": 0.01,
                "history_window_hours": 24,
                "prediction_horizon_minutes": 30
            },
            "device_config": {
                "mqtt_broker": "localhost",
                "mqtt_port": 1883,
                "mqtt_topic_prefix": "campus/climate",
                "modbus_timeout": 5.0
            }
        }
        
        self._config = self._default_config.copy()
    
    def _load_user_config(self):
        config_file = self._config_dir / "config.json"
        
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                    self._deep_update(self._config, user_config)
            except Exception as e:
                print(f"Warning: Failed to load user config: {e}")
    
    def _deep_update(self, base: Dict, update: Dict):
        for key, value in update.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_update(base[key], value)
            else:
                old_value = base.get(key)
                base[key] = value
                self._notify_callbacks(key, old_value, value)
    
    def _notify_callbacks(self, key: str, old_value: Any, new_value: Any):
        event = ConfigUpdateEvent(key, old_value, new_value)
        
        for callback in self._global_callbacks:
            try:
                callback(event)
            except Exception:
                pass
        
        if key in self._callbacks:
            for callback in self._callbacks[key]:
                try:
                    callback(event)
                except Exception:
                    pass
    
    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            keys = key.split('.')
            value = self._config
            
            for k in keys:
                if isinstance(value, dict) and k in value:
                    value = value[k]
                else:
                    return default
            
            return value
    
    def set(self, key: str, value: Any, save: bool = True) -> bool:
        with self._lock:
            keys = key.split('.')
            config = self._config
            
            for k in keys[:-1]:
                if k not in config:
                    config[k] = {}
                config = config[k]
            
            old_value = config.get(keys[-1])
            config[keys[-1]] = value
            
            self._notify_callbacks(key, old_value, value)
            
            if save:
                self._save_config()
            
            return True
    
    def _save_config(self):
        config_file = self._config_dir / "config.json"
        
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, indent=2, default=str)
        except Exception as e:
            print(f"Warning: Failed to save config: {e}")
    
    def add_callback(self, key: str, callback: Callable[[ConfigUpdateEvent], None]):
        with self._lock:
            if key not in self._callbacks:
                self._callbacks[key] = []
            self._callbacks[key].append(callback)
    
    def add_global_callback(self, callback: Callable[[ConfigUpdateEvent], None]):
        with self._lock:
            self._global_callbacks.append(callback)
    
    def remove_callback(self, key: str, callback: Callable):
        with self._lock:
            if key in self._callbacks and callback in self._callbacks[key]:
                self._callbacks[key].remove(callback)
    
    def reset_to_defaults(self, key: Optional[str] = None):
        with self._lock:
            if key is None:
                self._config = self._default_config.copy()
            else:
                keys = key.split('.')
                default_value = self._default_config
                
                for k in keys:
                    if isinstance(default_value, dict) and k in default_value:
                        default_value = default_value[k]
                    else:
                        return
                
                config = self._config
                for k in keys[:-1]:
                    config = config[k]
                
                old_value = config.get(keys[-1])
                config[keys[-1]] = default_value
                self._notify_callbacks(key, old_value, default_value)
            
            self._save_config()
    
    def get_all_config(self) -> Dict[str, Any]:
        with self._lock:
            return self._config.copy()
    
    @property
    def campus_zones(self) -> Dict[str, Dict]:
        return self.get("campus_zones", {})
    
    @property
    def agent_config(self) -> Dict[str, Dict]:
        return self.get("agent_config", {})
    
    @property
    def sensor_config(self) -> Dict:
        return self.get("sensor_config", {})
    
    @property
    def negotiation_config(self) -> Dict:
        return self.get("negotiation_config", {})
    
    @property
    def web_config(self) -> Dict:
        return self.get("web_config", {})
    
    @property
    def alert_config(self) -> Dict:
        return self.get("alert_config", {})
    
    @property
    def security_config(self) -> Dict:
        return self.get("security_config", {})
    
    @property
    def learning_config(self) -> Dict:
        return self.get("learning_config", {})
    
    @property
    def device_config(self) -> Dict:
        return self.get("device_config", {})


config_manager = ConfigManager()
