"""
全局异常处理器 - 防止系统崩溃，提供稳定的错误处理
"""
import sys
import traceback
import logging
from functools import wraps
from typing import Callable, Any, Optional, Type
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum


class ErrorSeverity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    SENSOR = "sensor"
    AGENT = "agent"
    NEGOTIATION = "negotiation"
    DATABASE = "database"
    NETWORK = "network"
    UI = "ui"
    CONFIG = "config"
    UNKNOWN = "unknown"


@dataclass
class SystemError:
    error_id: str
    severity: ErrorSeverity
    category: ErrorCategory
    message: str
    exception: Optional[Exception] = None
    traceback: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    
    def to_dict(self) -> dict:
        return {
            "error_id": self.error_id,
            "severity": self.severity.value,
            "category": self.category.value,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "resolved": self.resolved
        }


class GlobalExceptionHandler:
    _instance: Optional['GlobalExceptionHandler'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self.error_history: list[SystemError] = []
        self._error_count = 0
        self._max_history = 1000
        self._logger = logging.getLogger("ExceptionHandler")
        self._callbacks: list[Callable] = []
        self._fatal_errors = 0
        self._max_fatal_errors = 5
    
    def add_callback(self, callback: Callable[[SystemError], None]):
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable):
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def handle_exception(
        self,
        exception: Exception,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        category: ErrorCategory = ErrorCategory.UNKNOWN,
        context: str = ""
    ) -> SystemError:
        error_id = f"ERR-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{self._error_count:04d}"
        self._error_count += 1
        
        tb_str = traceback.format_exc()
        
        error = SystemError(
            error_id=error_id,
            severity=severity,
            category=category,
            message=f"{context}: {str(exception)}" if context else str(exception),
            exception=exception,
            traceback=tb_str
        )
        
        self.error_history.append(error)
        if len(self.error_history) > self._max_history:
            self.error_history = self.error_history[-self._max_history:]
        
        self._log_error(error)
        
        for callback in self._callbacks:
            try:
                callback(error)
            except Exception as e:
                self._logger.error(f"Error callback failed: {e}")
        
        if severity == ErrorSeverity.CRITICAL:
            self._fatal_errors += 1
        
        return error
    
    def _log_error(self, error: SystemError):
        log_msg = f"[{error.severity.value.upper()}] {error.category.value}: {error.message}"
        
        if error.severity == ErrorSeverity.LOW:
            self._logger.debug(log_msg)
        elif error.severity == ErrorSeverity.MEDIUM:
            self._logger.warning(log_msg)
        elif error.severity == ErrorSeverity.HIGH:
            self._logger.error(log_msg)
        else:
            self._logger.critical(log_msg)
        
        if error.traceback:
            self._logger.debug(f"Traceback:\n{error.traceback}")
    
    def can_continue(self) -> bool:
        return self._fatal_errors < self._max_fatal_errors
    
    def get_recent_errors(self, count: int = 10) -> list[SystemError]:
        return self.error_history[-count:]
    
    def get_unresolved_errors(self) -> list[SystemError]:
        return [e for e in self.error_history if not e.resolved]
    
    def mark_resolved(self, error_id: str) -> bool:
        for error in self.error_history:
            if error.error_id == error_id:
                error.resolved = True
                error.resolved_at = datetime.now()
                return True
        return False
    
    def get_statistics(self) -> dict:
        unresolved = self.get_unresolved_errors()
        severity_counts = {s: 0 for s in ErrorSeverity}
        category_counts = {c: 0 for c in ErrorCategory}
        
        for error in self.error_history:
            severity_counts[error.severity] += 1
            category_counts[error.category] += 1
        
        return {
            "total_errors": len(self.error_history),
            "unresolved_count": len(unresolved),
            "fatal_errors": self._fatal_errors,
            "can_continue": self.can_continue(),
            "severity_distribution": {k.value: v for k, v in severity_counts.items()},
            "category_distribution": {k.value: v for k, v in category_counts.items()}
        }


def safe_execute(
    default_return: Any = None,
    severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    category: ErrorCategory = ErrorCategory.UNKNOWN
):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            handler = GlobalExceptionHandler()
            try:
                return func(*args, **kwargs)
            except Exception as e:
                handler.handle_exception(
                    e,
                    severity=severity,
                    category=category,
                    context=f"Function: {func.__name__}"
                )
                return default_return
        return wrapper
    return decorator


def thread_safe_execute(
    func: Callable,
    default_return: Any = None,
    severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    category: ErrorCategory = ErrorCategory.UNKNOWN
) -> Any:
    handler = GlobalExceptionHandler()
    try:
        return func()
    except Exception as e:
        handler.handle_exception(
            e,
            severity=severity,
            category=category,
            context=f"Thread: {func.__name__ if hasattr(func, '__name__') else 'unknown'}"
        )
        return default_return


exception_handler = GlobalExceptionHandler()
