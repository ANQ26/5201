"""
设备控制接口模块 - 与实际设备通信（MQTT、HTTP API等）
"""
import threading
import json
import time
from typing import Any, Dict, Optional, Callable, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from abc import ABC, abstractmethod


class DeviceType(Enum):
    TEMPERATURE_SENSOR = "temp_sensor"
    HUMIDITY_SENSOR = "humidity_sensor"
    OCCUPANCY_SENSOR = "occupancy_sensor"
    HVAC_CONTROLLER = "hvac_controller"
    AIR_CONDITIONER = "ac_unit"
    VENTILATION = "ventilation"
    WINDOW_ACTUATOR = "window"


class DeviceStatus(Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    ERROR = "error"
    MAINTENANCE = "maintenance"


@dataclass
class DeviceInfo:
    device_id: str
    device_type: DeviceType
    zone_id: str
    name: str
    status: DeviceStatus = DeviceStatus.OFFLINE
    ip_address: Optional[str] = None
    mqtt_topic: Optional[str] = None
    last_seen: Optional[datetime] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_type": self.device_type.value,
            "zone_id": self.zone_id,
            "name": self.name,
            "status": self.status.value,
            "ip_address": self.ip_address,
            "mqtt_topic": self.mqtt_topic,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
            "metadata": self.metadata
        }


@dataclass
class DeviceCommand:
    command_id: str
    device_id: str
    action: str
    parameters: Dict[str, Any]
    priority: int = 0
    issued_at: datetime = field(default_factory=datetime.now)
    executed_at: Optional[datetime] = None
    status: str = "pending"
    result: Optional[str] = None


class BaseDeviceAdapter(ABC):
    def __init__(self, device_info: DeviceInfo):
        self.device_info = device_info
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()
    
    @abstractmethod
    def connect(self) -> bool:
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        pass
    
    @abstractmethod
    def read_value(self) -> Optional[Any]:
        pass
    
    @abstractmethod
    def send_command(self, action: str, **kwargs) -> bool:
        pass
    
    def add_callback(self, callback: Callable[[Any], None]):
        with self._lock:
            self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)
    
    def _notify_callbacks(self, data: Any):
        for callback in self._callbacks:
            try:
                callback(data)
            except Exception:
                pass


class MQTTDeviceAdapter(BaseDeviceAdapter):
    def __init__(
        self,
        device_info: DeviceInfo,
        broker_host: str = "localhost",
        broker_port: int = 1883,
        username: Optional[str] = None,
        password: Optional[str] = None
    ):
        super().__init__(device_info)
        self._broker_host = broker_host
        self._broker_port = broker_port
        self._username = username
        self._password = password
        self._client = None
        self._connected = False
        self._last_value = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
    
    def connect(self) -> bool:
        try:
            import paho.mqtt.client as mqtt
            
            self._client = mqtt.Client()
            
            if self._username and self._password:
                self._client.username_pw_set(self._username, self._password)
            
            self._client.on_connect = self._on_connect
            self._client.on_message = self._on_message
            self._client.on_disconnect = self._on_disconnect
            
            self._client.connect(self._broker_host, self._broker_port, 60)
            self._client.loop_start()
            
            self._running = True
            self.device_info.status = DeviceStatus.ONLINE
            
            from utils.logger import system_logger
            system_logger.log_system_event(
                "MQTT_CONNECT",
                f"Device {self.device_info.device_id} connected to {self._broker_host}"
            )
            
            return True
        except Exception as e:
            self.device_info.status = DeviceStatus.ERROR
            from utils.exception_handler import exception_handler, ErrorSeverity, ErrorCategory
            exception_handler.handle_exception(e, ErrorSeverity.ERROR, ErrorCategory.NETWORK, "MQTT连接失败")
            return False
    
    def disconnect(self) -> bool:
        self._running = False
        if self._client:
            self._client.loop_stop()
            self._client.disconnect()
        self.device_info.status = DeviceStatus.OFFLINE
        return True
    
    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected = True
            if self.device_info.mqtt_topic:
                self._client.subscribe(self.device_info.mqtt_topic)
        else:
            self._connected = False
            self.device_info.status = DeviceStatus.ERROR
    
    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode('utf-8')
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                data = payload
            
            self._last_value = data
            self.device_info.last_seen = datetime.now()
            
            self._notify_callbacks(data)
            
        except Exception as e:
            from utils.exception_handler import exception_handler
            exception_handler.handle_exception(e, context="处理MQTT消息失败")
    
    def _on_disconnect(self, client, userdata, rc):
        self._connected = False
        self.device_info.status = DeviceStatus.OFFLINE
    
    def read_value(self) -> Optional[Any]:
        return self._last_value
    
    def send_command(self, action: str, **kwargs) -> bool:
        if not self._connected:
            return False
        
        try:
            command_topic = f"{self.device_info.mqtt_topic or 'device'}/command"
            payload = {
                "action": action,
                "parameters": kwargs,
                "timestamp": datetime.now().isoformat()
            }
            self._client.publish(command_topic, json.dumps(payload))
            
            from utils.logger import system_logger
            system_logger.log_system_event(
                "MQTT_COMMAND",
                f"Sent command {action} to {self.device_info.device_id}"
            )
            
            return True
        except Exception as e:
            from utils.exception_handler import exception_handler
            exception_handler.handle_exception(e, context="发送MQTT命令失败")
            return False


class HTTPDeviceAdapter(BaseDeviceAdapter):
    def __init__(
        self,
        device_info: DeviceInfo,
        base_url: str,
        api_key: Optional[str] = None
    ):
        super().__init__(device_info)
        self._base_url = base_url.rstrip('/')
        self._api_key = api_key
        self._session = None
    
    def connect(self) -> bool:
        try:
            import requests
            self._session = requests.Session()
            if self._api_key:
                self._session.headers.update({"Authorization": f"Bearer {self._api_key}"})
            
            response = self._session.get(f"{self._base_url}/health", timeout=5)
            if response.status_code == 200:
                self.device_info.status = DeviceStatus.ONLINE
                self.device_info.last_seen = datetime.now()
                return True
            else:
                self.device_info.status = DeviceStatus.ERROR
                return False
        except Exception as e:
            self.device_info.status = DeviceStatus.ERROR
            from utils.exception_handler import exception_handler
            exception_handler.handle_exception(e, context="HTTP设备连接失败")
            return False
    
    def disconnect(self) -> bool:
        if self._session:
            self._session.close()
        self.device_info.status = DeviceStatus.OFFLINE
        return True
    
    def read_value(self) -> Optional[Any]:
        if not self._session:
            return None
        
        try:
            response = self._session.get(f"{self._base_url}/value", timeout=5)
            if response.status_code == 200:
                self.device_info.last_seen = datetime.now()
                return response.json()
            return None
        except Exception as e:
            self.device_info.status = DeviceStatus.ERROR
            return None
    
    def send_command(self, action: str, **kwargs) -> bool:
        if not self._session:
            return False
        
        try:
            payload = {
                "action": action,
                "parameters": kwargs
            }
            response = self._session.post(
                f"{self._base_url}/command",
                json=payload,
                timeout=5
            )
            return response.status_code in [200, 201, 204]
        except Exception as e:
            return False


class DeviceController:
    def __init__(self):
        self._devices: Dict[str, BaseDeviceAdapter] = {}
        self._commands: List[DeviceCommand] = []
        self._lock = threading.Lock()
        self._running = False
        self._command_thread: Optional[threading.Thread] = None
        
        from utils.logger import system_logger
        self._logger = system_logger.get_logger("DeviceController")
    
    def register_device(self, adapter: BaseDeviceAdapter) -> bool:
        with self._lock:
            if adapter.device_info.device_id in self._devices:
                return False
            self._devices[adapter.device_info.device_id] = adapter
            self._logger.info(f"Registered device: {adapter.device_info.device_id}")
            return True
    
    def unregister_device(self, device_id: str) -> bool:
        with self._lock:
            if device_id in self._devices:
                adapter = self._devices[device_id]
                adapter.disconnect()
                del self._devices[device_id]
                self._logger.info(f"Unregistered device: {device_id}")
                return True
            return False
    
    def get_device(self, device_id: str) -> Optional[BaseDeviceAdapter]:
        with self._lock:
            return self._devices.get(device_id)
    
    def get_devices_by_zone(self, zone_id: str) -> List[BaseDeviceAdapter]:
        with self._lock:
            return [
                adapter for adapter in self._devices.values()
                if adapter.device_info.zone_id == zone_id
            ]
    
    def get_devices_by_type(self, device_type: DeviceType) -> List[BaseDeviceAdapter]:
        with self._lock:
            return [
                adapter for adapter in self._devices.values()
                if adapter.device_info.device_type == device_type
            ]
    
    def connect_all(self) -> Dict[str, bool]:
        results = {}
        with self._lock:
            for device_id, adapter in self._devices.items():
                results[device_id] = adapter.connect()
        return results
    
    def disconnect_all(self):
        with self._lock:
            for adapter in self._devices.values():
                adapter.disconnect()
    
    def read_all_sensors(self) -> Dict[str, Any]:
        results = {}
        with self._lock:
            for device_id, adapter in self._devices.items():
                if adapter.device_info.device_type in [
                    DeviceType.TEMPERATURE_SENSOR,
                    DeviceType.HUMIDITY_SENSOR,
                    DeviceType.OCCUPANCY_SENSOR
                ]:
                    value = adapter.read_value()
                    if value is not None:
                        results[device_id] = value
        return results
    
    def set_zone_temperature(self, zone_id: str, target_temp: float) -> Dict[str, bool]:
        results = {}
        devices = self.get_devices_by_zone(zone_id)
        
        for adapter in devices:
            if adapter.device_info.device_type in [
                DeviceType.HVAC_CONTROLLER,
                DeviceType.AIR_CONDITIONER
            ]:
                success = adapter.send_command("set_temperature", temperature=target_temp)
                results[adapter.device_info.device_id] = success
                
                self._logger.info(
                    f"Set temperature for {adapter.device_info.device_id} to {target_temp}°C, "
                    f"success: {success}"
                )
        
        return results
    
    def queue_command(
        self,
        device_id: str,
        action: str,
        parameters: Dict[str, Any],
        priority: int = 0
    ) -> str:
        import uuid
        command_id = str(uuid.uuid4())
        
        command = DeviceCommand(
            command_id=command_id,
            device_id=device_id,
            action=action,
            parameters=parameters,
            priority=priority
        )
        
        with self._lock:
            self._commands.append(command)
            self._commands.sort(key=lambda c: c.priority, reverse=True)
        
        self._logger.info(f"Queued command {command_id}: {action} for {device_id}")
        
        return command_id
    
    def get_command_status(self, command_id: str) -> Optional[DeviceCommand]:
        with self._lock:
            for cmd in self._commands:
                if cmd.command_id == command_id:
                    return cmd
        return None
    
    def start_command_processor(self):
        if self._running:
            return
        
        self._running = True
        self._command_thread = threading.Thread(
            target=self._process_commands_loop,
            daemon=True
        )
        self._command_thread.start()
    
    def stop_command_processor(self):
        self._running = False
    
    def _process_commands_loop(self):
        while self._running:
            try:
                with self._lock:
                    if not self._commands:
                        time.sleep(0.1)
                        continue
                    
                    pending = [
                        cmd for cmd in self._commands
                        if cmd.status == "pending"
                    ]
                    if not pending:
                        time.sleep(0.1)
                        continue
                    
                    command = pending[0]
                
                adapter = self.get_device(command.device_id)
                if adapter:
                    command.status = "executing"
                    
                    try:
                        success = adapter.send_command(
                            command.action,
                            **command.parameters
                        )
                        command.status = "success" if success else "failed"
                        command.result = "OK" if success else "FAILED"
                    except Exception as e:
                        command.status = "failed"
                        command.result = str(e)
                    
                    command.executed_at = datetime.now()
                    
                    self._logger.info(
                        f"Command {command.command_id} {command.status}: "
                        f"{command.action} on {command.device_id}"
                    )
                
                time.sleep(0.01)
                
            except Exception as e:
                from utils.exception_handler import exception_handler
                exception_handler.handle_exception(e, context="命令处理循环出错")
                time.sleep(0.5)
    
    def get_all_device_statuses(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {
                device_id: adapter.device_info.to_dict()
                for device_id, adapter in self._devices.items()
            }


device_controller = DeviceController()
