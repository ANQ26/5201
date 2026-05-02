"""
日志系统 - 结构化日志记录
"""
import os
import sys
import logging
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from typing import Optional
from datetime import datetime
from enum import Enum


class LogLevel(Enum):
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


class SystemLogger:
    _instance: Optional['SystemLogger'] = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._loggers: dict[str, logging.Logger] = {}
        self._setup_root_logger()
    
    def _setup_root_logger(self):
        from config.settings import DATA_CONFIG
        
        log_dir = DATA_CONFIG.get("log_directory", "logs")
        os.makedirs(log_dir, exist_ok=True)
        
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        
        root_logger.handlers.clear()
        
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)
        
        main_log_file = os.path.join(log_dir, "system.log")
        file_handler = TimedRotatingFileHandler(
            main_log_file,
            when='midnight',
            interval=1,
            backupCount=7,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
        
        error_log_file = os.path.join(log_dir, "errors.log")
        error_handler = RotatingFileHandler(
            error_log_file,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(file_formatter)
        root_logger.addHandler(error_handler)
    
    def get_logger(self, name: str, level: Optional[LogLevel] = None) -> logging.Logger:
        if name in self._loggers:
            return self._loggers[name]
        
        logger = logging.getLogger(name)
        
        if level:
            logger.setLevel(level.value)
        
        self._loggers[name] = logger
        return logger
    
    def log_sensor_event(
        self,
        zone_id: str,
        sensor_type: str,
        event: str,
        value: Optional[float] = None,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("Sensors")
        msg = f"[{zone_id}] {sensor_type}: {event}"
        if value is not None:
            msg += f" (value={value})"
        
        logger.log(level.value, msg)
    
    def log_agent_action(
        self,
        agent_name: str,
        action: str,
        zone_id: Optional[str] = None,
        details: Optional[str] = None,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("Agents")
        msg = f"[{agent_name}] {action}"
        if zone_id:
            msg += f" - Zone: {zone_id}"
        if details:
            msg += f" - {details}"
        
        logger.log(level.value, msg)
    
    def log_negotiation(
        self,
        zone_id: str,
        rounds: int,
        convergence: float,
        result: str,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("Negotiation")
        msg = (
            f"[{zone_id}] Negotiation completed - "
            f"Rounds: {rounds}, Convergence: {convergence:.2%}, Result: {result}"
        )
        logger.log(level.value, msg)
    
    def log_decision(
        self,
        zone_id: str,
        target_temp: float,
        reasoning: str,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("Decisions")
        msg = (
            f"[{zone_id}] Decision - Target Temp: {target_temp:.1f}°C, "
            f"Reasoning: {reasoning}"
        )
        logger.log(level.value, msg)
    
    def log_alert(
        self,
        alert_type: str,
        zone_id: str,
        message: str,
        threshold: Optional[float] = None,
        value: Optional[float] = None,
        level: LogLevel = LogLevel.WARNING
    ):
        logger = self.get_logger("Alerts")
        msg = f"[{alert_type}] [{zone_id}] {message}"
        if threshold is not None and value is not None:
            msg += f" (Threshold: {threshold}, Value: {value})"
        
        logger.log(level.value, msg)
    
    def log_system_event(
        self,
        event: str,
        details: Optional[str] = None,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("System")
        msg = event
        if details:
            msg += f" - {details}"
        
        logger.log(level.value, msg)
    
    def log_user_action(
        self,
        username: str,
        action: str,
        details: Optional[str] = None,
        level: LogLevel = LogLevel.INFO
    ):
        logger = self.get_logger("Security")
        msg = f"User '{username}': {action}"
        if details:
            msg += f" - {details}"
        
        logger.log(level.value, msg)
    
    def log_database_operation(
        self,
        operation: str,
        table: str,
        success: bool = True,
        error: Optional[str] = None,
        level: LogLevel = LogLevel.DEBUG
    ):
        logger = self.get_logger("Database")
        msg = f"{operation} on {table}"
        if success:
            msg = f"[SUCCESS] {msg}"
        else:
            msg = f"[FAILED] {msg}"
            if error:
                msg += f" - Error: {error}"
        
        logger.log(level.value if success else LogLevel.ERROR.value, msg)


system_logger = SystemLogger()
