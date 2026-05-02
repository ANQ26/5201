"""
缓存模块 - 用于优化界面刷新和数据访问性能
"""
import threading
import time
from typing import Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import wraps


@dataclass
class CacheEntry:
    key: str
    value: Any
    expires_at: datetime
    created_at: datetime = field(default_factory=datetime.now)
    access_count: int = 0
    
    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at
    
    @property
    def ttl(self) -> timedelta:
        return self.expires_at - datetime.now()


class SimpleCache:
    def __init__(self, default_ttl_seconds: int = 60, max_size: int = 1000):
        self._cache: dict[str, CacheEntry] = {}
        self._default_ttl = timedelta(seconds=default_ttl_seconds)
        self._max_size = max_size
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
    
    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            if key not in self._cache:
                self._misses += 1
                return None
            
            entry = self._cache[key]
            
            if entry.is_expired:
                del self._cache[key]
                self._misses += 1
                return None
            
            entry.access_count += 1
            self._hits += 1
            return entry.value
    
    def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        with self._lock:
            if len(self._cache) >= self._max_size:
                self._evict_oldest()
            
            expires_at = datetime.now() + (
                timedelta(seconds=ttl_seconds) if ttl_seconds 
                else self._default_ttl
            )
            
            self._cache[key] = CacheEntry(
                key=key,
                value=value,
                expires_at=expires_at
            )
    
    def _evict_oldest(self):
        if not self._cache:
            return
        
        oldest_key = min(
            self._cache.keys(),
            key=lambda k: self._cache[k].created_at
        )
        del self._cache[oldest_key]
    
    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False
    
    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0
    
    def get_stats(self) -> dict:
        with self._lock:
            total = self._hits + self._misses
            hit_rate = (self._hits / total * 100) if total > 0 else 0
            
            return {
                "size": len(self._cache),
                "max_size": self._max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate_percent": round(hit_rate, 2)
            }
    
    def get_or_set(
        self,
        key: str,
        value_factory: Callable[[], Any],
        ttl_seconds: Optional[int] = None
    ) -> Any:
        value = self.get(key)
        if value is not None:
            return value
        
        value = value_factory()
        self.set(key, value, ttl_seconds)
        return value


def cached(
    cache: SimpleCache,
    key_prefix: str = "",
    ttl_seconds: Optional[int] = None
):
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            key_parts = [key_prefix, func.__name__]
            key_parts.extend(str(a) for a in args)
            key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
            cache_key = ":".join(key_parts)
            
            result = cache.get(cache_key)
            if result is not None:
                return result
            
            result = func(*args, **kwargs)
            cache.set(cache_key, result, ttl_seconds)
            return result
        return wrapper
    return decorator


class AsyncDataBuffer:
    def __init__(self, max_age_seconds: float = 2.0):
        self._data: Optional[Any] = None
        self._timestamp: float = 0
        self._max_age = max_age_seconds
        self._lock = threading.Lock()
        self._update_callbacks: list[Callable] = []
    
    def is_fresh(self) -> bool:
        with self._lock:
            if self._data is None:
                return False
            age = time.time() - self._timestamp
            return age < self._max_age
    
    def get(self) -> Optional[Any]:
        with self._lock:
            return self._data
    
    def set(self, data: Any) -> None:
        with self._lock:
            self._data = data
            self._timestamp = time.time()
        
        for callback in self._update_callbacks:
            try:
                callback(data)
            except Exception:
                pass
    
    def add_update_callback(self, callback: Callable[[Any], None]) -> None:
        self._update_callbacks.append(callback)
    
    def clear(self) -> None:
        with self._lock:
            self._data = None
            self._timestamp = 0


zone_status_cache = SimpleCache(default_ttl_seconds=2, max_size=100)
system_status_cache = SimpleCache(default_ttl_seconds=1, max_size=10)
chart_data_cache = SimpleCache(default_ttl_seconds=5, max_size=50)
