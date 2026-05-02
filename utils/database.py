"""
数据库模块 - 数据持久化
使用SQLite进行数据存储
"""
import os
import sqlite3
import json
import threading
from typing import Any, Optional, List, Dict
from datetime import datetime, date
from contextlib import contextmanager
from dataclasses import dataclass, asdict, is_dataclass
from enum import Enum


def adapt_datetime(dt: datetime) -> str:
    return dt.isoformat()


def convert_datetime(s: bytes) -> datetime:
    return datetime.fromisoformat(s.decode())


sqlite3.register_adapter(datetime, adapt_datetime)
sqlite3.register_converter("datetime", convert_datetime)


class JSONEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, date):
            return obj.isoformat()
        if isinstance(obj, Enum):
            return obj.value
        if is_dataclass(obj):
            return asdict(obj)
        return super().default(obj)


class DatabaseManager:
    _instance: Optional['DatabaseManager'] = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, db_path: Optional[str] = None):
        if self._initialized:
            return
        
        from config.settings import DATA_CONFIG
        
        if db_path is None:
            data_dir = DATA_CONFIG.get("data_directory", "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "climate_system.db")
        
        self._db_path = db_path
        self._local = threading.local()
        self._lock = threading.Lock()
        self._initialized = True
        
        self._create_tables()
    
    @contextmanager
    def get_connection(self):
        if not hasattr(self._local, 'connection'):
            self._local.connection = sqlite3.connect(
                self._db_path,
                detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
                check_same_thread=False
            )
            self._local.connection.row_factory = sqlite3.Row
        
        try:
            yield self._local.connection
        except Exception:
            self._local.connection.rollback()
            raise
        finally:
            self._local.connection.commit()
    
    def _create_tables(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sensor_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    zone_id TEXT NOT NULL,
                    sensor_type TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT,
                    timestamp datetime NOT NULL,
                    confidence REAL DEFAULT 1.0
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sensor_zone ON sensor_readings(zone_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sensor_timestamp ON sensor_readings(timestamp)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sensor_type ON sensor_readings(sensor_type)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS zone_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    zone_id TEXT NOT NULL,
                    target_temperature REAL NOT NULL,
                    target_humidity REAL,
                    energy_estimate REAL,
                    comfort_estimate REAL,
                    flow_status TEXT,
                    reasoning TEXT,
                    negotiation_status TEXT,
                    convergence_score REAL,
                    negotiation_rounds INTEGER,
                    timestamp datetime NOT NULL
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_decision_zone ON zone_decisions(zone_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_decision_timestamp ON zone_decisions(timestamp)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_type TEXT NOT NULL,
                    zone_id TEXT,
                    message TEXT NOT NULL,
                    threshold_value REAL,
                    current_value REAL,
                    severity TEXT DEFAULT 'warning',
                    acknowledged BOOLEAN DEFAULT 0,
                    acknowledged_by TEXT,
                    acknowledged_at datetime,
                    timestamp datetime NOT NULL
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_alert_severity ON system_alerts(severity)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_alert_acknowledged ON system_alerts(acknowledged)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_alert_timestamp ON system_alerts(timestamp)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS negotiation_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    zone_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    rounds INTEGER NOT NULL,
                    convergence_score REAL NOT NULL,
                    final_proposal TEXT,
                    agent_scores TEXT,
                    timestamp datetime NOT NULL
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_negotiation_zone ON negotiation_history(zone_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_negotiation_timestamp ON negotiation_history(timestamp)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    logger_name TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    module TEXT,
                    line_no INTEGER,
                    timestamp datetime NOT NULL
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_level ON system_logs(level)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_timestamp ON system_logs(timestamp)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    session_token TEXT UNIQUE NOT NULL,
                    ip_address TEXT,
                    user_agent TEXT,
                    created_at datetime NOT NULL,
                    expires_at datetime NOT NULL,
                    is_active BOOLEAN DEFAULT 1
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_token ON user_sessions(session_token)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_active ON user_sessions(is_active)")
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    metric_name TEXT NOT NULL,
                    metric_value REAL NOT NULL,
                    zone_id TEXT,
                    timestamp datetime NOT NULL
                )
            """)
            
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_metric_name ON system_metrics(metric_name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_metric_timestamp ON system_metrics(timestamp)")
            
            conn.commit()
    
    def insert_sensor_reading(
        self,
        zone_id: str,
        sensor_type: str,
        value: float,
        unit: str = "",
        confidence: float = 1.0,
        timestamp: Optional[datetime] = None
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO sensor_readings 
                (zone_id, sensor_type, value, unit, confidence, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                zone_id, sensor_type, value, unit, confidence,
                timestamp or datetime.now()
            ))
            return cursor.lastrowid
    
    def insert_zone_decision(
        self,
        zone_id: str,
        target_temperature: float,
        target_humidity: Optional[float] = None,
        energy_estimate: float = 0.0,
        comfort_estimate: float = 0.0,
        flow_status: str = "normal",
        reasoning: str = "",
        negotiation_status: str = "unknown",
        convergence_score: float = 0.0,
        negotiation_rounds: int = 0,
        timestamp: Optional[datetime] = None
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO zone_decisions 
                (zone_id, target_temperature, target_humidity, energy_estimate, 
                 comfort_estimate, flow_status, reasoning, negotiation_status,
                 convergence_score, negotiation_rounds, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                zone_id, target_temperature, target_humidity, energy_estimate,
                comfort_estimate, flow_status, reasoning, negotiation_status,
                convergence_score, negotiation_rounds,
                timestamp or datetime.now()
            ))
            return cursor.lastrowid
    
    def insert_alert(
        self,
        alert_type: str,
        message: str,
        zone_id: Optional[str] = None,
        threshold_value: Optional[float] = None,
        current_value: Optional[float] = None,
        severity: str = "warning",
        timestamp: Optional[datetime] = None
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO system_alerts 
                (alert_type, zone_id, message, threshold_value, current_value, 
                 severity, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                alert_type, zone_id, message, threshold_value, current_value,
                severity, timestamp or datetime.now()
            ))
            return cursor.lastrowid
    
    def insert_negotiation_result(
        self,
        zone_id: str,
        status: str,
        rounds: int,
        convergence_score: float,
        final_proposal: Optional[Dict] = None,
        agent_scores: Optional[Dict] = None,
        timestamp: Optional[datetime] = None
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO negotiation_history 
                (zone_id, status, rounds, convergence_score, final_proposal, 
                 agent_scores, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                zone_id, status, rounds, convergence_score,
                json.dumps(final_proposal, cls=JSONEncoder) if final_proposal else None,
                json.dumps(agent_scores, cls=JSONEncoder) if agent_scores else None,
                timestamp or datetime.now()
            ))
            return cursor.lastrowid
    
    def get_recent_sensor_readings(
        self,
        zone_id: str,
        sensor_type: Optional[str] = None,
        limit: int = 100
    ) -> List[sqlite3.Row]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            if sensor_type:
                cursor.execute("""
                    SELECT * FROM sensor_readings 
                    WHERE zone_id = ? AND sensor_type = ?
                    ORDER BY timestamp DESC LIMIT ?
                """, (zone_id, sensor_type, limit))
            else:
                cursor.execute("""
                    SELECT * FROM sensor_readings 
                    WHERE zone_id = ?
                    ORDER BY timestamp DESC LIMIT ?
                """, (zone_id, limit))
            
            return cursor.fetchall()
    
    def get_unacknowledged_alerts(
        self,
        severity: Optional[str] = None
    ) -> List[sqlite3.Row]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            if severity:
                cursor.execute("""
                    SELECT * FROM system_alerts 
                    WHERE acknowledged = 0 AND severity = ?
                    ORDER BY timestamp DESC
                """, (severity,))
            else:
                cursor.execute("""
                    SELECT * FROM system_alerts 
                    WHERE acknowledged = 0
                    ORDER BY timestamp DESC
                """)
            
            return cursor.fetchall()
    
    def acknowledge_alert(
        self,
        alert_id: int,
        username: str
    ) -> bool:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE system_alerts 
                SET acknowledged = 1, acknowledged_by = ?, acknowledged_at = ?
                WHERE id = ?
            """, (username, datetime.now(), alert_id))
            return cursor.rowcount > 0
    
    def get_zone_decisions_history(
        self,
        zone_id: str,
        limit: int = 100
    ) -> List[sqlite3.Row]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM zone_decisions 
                WHERE zone_id = ?
                ORDER BY timestamp DESC LIMIT ?
            """, (zone_id, limit))
            return cursor.fetchall()
    
    def get_system_metrics(
        self,
        metric_name: str,
        zone_id: Optional[str] = None,
        limit: int = 100
    ) -> List[sqlite3.Row]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            if zone_id:
                cursor.execute("""
                    SELECT * FROM system_metrics 
                    WHERE metric_name = ? AND zone_id = ?
                    ORDER BY timestamp DESC LIMIT ?
                """, (metric_name, zone_id, limit))
            else:
                cursor.execute("""
                    SELECT * FROM system_metrics 
                    WHERE metric_name = ?
                    ORDER BY timestamp DESC LIMIT ?
                """, (metric_name, limit))
            
            return cursor.fetchall()
    
    def insert_metric(
        self,
        metric_name: str,
        metric_value: float,
        zone_id: Optional[str] = None,
        timestamp: Optional[datetime] = None
    ) -> int:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO system_metrics 
                (metric_name, metric_value, zone_id, timestamp)
                VALUES (?, ?, ?, ?)
            """, (metric_name, metric_value, zone_id, timestamp or datetime.now()))
            return cursor.lastrowid
    
    def execute_query(self, query: str, parameters: tuple = ()) -> List[sqlite3.Row]:
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, parameters)
            return cursor.fetchall()
    
    def close(self):
        if hasattr(self._local, 'connection'):
            self._local.connection.close()
            delattr(self._local, 'connection')


db_manager = DatabaseManager()
