"""
用户认证系统 - 用户登录、权限管理
"""
import os
import hashlib
import secrets
import threading
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from functools import wraps


class UserRole(Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


@dataclass
class User:
    username: str
    password_hash: str
    role: UserRole = UserRole.VIEWER
    email: Optional[str] = None
    is_active: bool = True
    created_at: datetime = field(default_factory=datetime.now)
    last_login: Optional[datetime] = None
    failed_login_attempts: int = 0
    locked_until: Optional[datetime] = None
    
    def has_permission(self, required_role: UserRole) -> bool:
        role_hierarchy = {
            UserRole.VIEWER: 0,
            UserRole.OPERATOR: 1,
            UserRole.ADMIN: 2
        }
        return role_hierarchy[self.role] >= role_hierarchy[required_role]


@dataclass
class Session:
    session_token: str
    username: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = field(default_factory=lambda: datetime.now() + timedelta(minutes=30))
    is_active: bool = True
    
    @property
    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at


def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(16)
    
    password_salt = password + salt
    password_hash = hashlib.sha256(password_salt.encode('utf-8')).hexdigest()
    
    return password_hash, salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    computed_hash, _ = hash_password(password, salt)
    return computed_hash == password_hash


class AuthenticationManager:
    _instance: Optional['AuthenticationManager'] = None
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
        self._users: Dict[str, User] = {}
        self._sessions: Dict[str, Session] = {}
        self._password_salts: Dict[str, str] = {}
        self._lock = threading.Lock()
        
        self._session_timeout = timedelta(
            minutes=self._config.get("security_config.session_timeout_minutes", 30)
        )
        self._max_login_attempts = self._config.get(
            "security_config.max_login_attempts", 5
        )
        self._lockout_minutes = self._config.get(
            "security_config.lockout_minutes", 15
        )
        
        self._init_default_users()
        self._initialized = True
    
    def _init_default_users(self):
        admin_hash, admin_salt = hash_password("admin123")
        self._users["admin"] = User(
            username="admin",
            password_hash=admin_hash,
            role=UserRole.ADMIN,
            email="admin@campus.edu"
        )
        self._password_salts["admin"] = admin_salt
        
        operator_hash, operator_salt = hash_password("operator123")
        self._users["operator"] = User(
            username="operator",
            password_hash=operator_hash,
            role=UserRole.OPERATOR,
            email="operator@campus.edu"
        )
        self._password_salts["operator"] = operator_salt
        
        viewer_hash, viewer_salt = hash_password("viewer123")
        self._users["viewer"] = User(
            username="viewer",
            password_hash=viewer_hash,
            role=UserRole.VIEWER,
            email="viewer@campus.edu"
        )
        self._password_salts["viewer"] = viewer_salt
    
    def authenticate(
        self,
        username: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> Optional[Session]:
        with self._lock:
            if username not in self._users:
                return None
            
            user = self._users[username]
            
            if not user.is_active:
                return None
            
            if user.locked_until and user.locked_until > datetime.now():
                return None
            
            salt = self._password_salts.get(username, "")
            if not verify_password(password, user.password_hash, salt):
                user.failed_login_attempts += 1
                
                if user.failed_login_attempts >= self._max_login_attempts:
                    user.locked_until = datetime.now() + timedelta(minutes=self._lockout_minutes)
                
                from utils.logger import system_logger
                system_logger.log_user_action(
                    username=username,
                    action="LOGIN_FAILED",
                    details=f"Failed attempt #{user.failed_login_attempts}",
                    level="WARNING"
                )
                return None
            
            user.failed_login_attempts = 0
            user.locked_until = None
            user.last_login = datetime.now()
            
            session_token = secrets.token_hex(32)
            session = Session(
                session_token=session_token,
                username=username,
                ip_address=ip_address,
                user_agent=user_agent,
                expires_at=datetime.now() + self._session_timeout
            )
            
            self._sessions[session_token] = session
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=username,
                action="LOGIN_SUCCESS",
                details=f"Session created, expires at {session.expires_at}"
            )
            
            return session
    
    def validate_session(self, session_token: str) -> Optional[User]:
        with self._lock:
            if session_token not in self._sessions:
                return None
            
            session = self._sessions[session_token]
            
            if not session.is_active:
                return None
            
            if session.is_expired:
                session.is_active = False
                return None
            
            if session.username not in self._users:
                return None
            
            return self._users[session.username]
    
    def logout(self, session_token: str) -> bool:
        with self._lock:
            if session_token in self._sessions:
                session = self._sessions[session_token]
                session.is_active = False
                
                from utils.logger import system_logger
                system_logger.log_user_action(
                    username=session.username,
                    action="LOGOUT",
                    details="Session terminated"
                )
                return True
            return False
    
    def refresh_session(self, session_token: str) -> Optional[Session]:
        with self._lock:
            if session_token not in self._sessions:
                return None
            
            session = self._sessions[session_token]
            
            if not session.is_active or session.is_expired:
                return None
            
            session.expires_at = datetime.now() + self._session_timeout
            return session
    
    def get_user(self, username: str) -> Optional[User]:
        with self._lock:
            return self._users.get(username)
    
    def create_user(
        self,
        username: str,
        password: str,
        role: UserRole = UserRole.VIEWER,
        email: Optional[str] = None,
        created_by: Optional[str] = None
    ) -> bool:
        with self._lock:
            if username in self._users:
                return False
            
            password_hash, salt = hash_password(password)
            
            self._users[username] = User(
                username=username,
                password_hash=password_hash,
                role=role,
                email=email
            )
            self._password_salts[username] = salt
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=created_by or "system",
                action="USER_CREATED",
                details=f"Created user: {username}, role: {role.value}"
            )
            
            return True
    
    def update_user_role(
        self,
        username: str,
        new_role: UserRole,
        updated_by: str
    ) -> bool:
        with self._lock:
            if username not in self._users:
                return False
            
            if username == updated_by:
                return False
            
            user = self._users[username]
            old_role = user.role
            user.role = new_role
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=updated_by,
                action="USER_ROLE_UPDATED",
                details=f"Updated {username} from {old_role.value} to {new_role.value}"
            )
            
            return True
    
    def change_password(
        self,
        username: str,
        old_password: str,
        new_password: str
    ) -> bool:
        with self._lock:
            if username not in self._users:
                return False
            
            user = self._users[username]
            salt = self._password_salts.get(username, "")
            
            if not verify_password(old_password, user.password_hash, salt):
                return False
            
            new_hash, new_salt = hash_password(new_password)
            user.password_hash = new_hash
            self._password_salts[username] = new_salt
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=username,
                action="PASSWORD_CHANGED"
            )
            
            return True
    
    def lock_user(self, username: str, locked_by: str) -> bool:
        with self._lock:
            if username not in self._users:
                return False
            
            if username == locked_by:
                return False
            
            user = self._users[username]
            user.is_active = False
            
            for token, session in self._sessions.items():
                if session.username == username and session.is_active:
                    session.is_active = False
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=locked_by,
                action="USER_LOCKED",
                details=f"Locked user: {username}"
            )
            
            return True
    
    def unlock_user(self, username: str, unlocked_by: str) -> bool:
        with self._lock:
            if username not in self._users:
                return False
            
            user = self._users[username]
            user.is_active = True
            user.failed_login_attempts = 0
            user.locked_until = None
            
            from utils.logger import system_logger
            system_logger.log_user_action(
                username=unlocked_by,
                action="USER_UNLOCKED",
                details=f"Unlocked user: {username}"
            )
            
            return True
    
    def get_all_users(self) -> List[User]:
        with self._lock:
            return list(self._users.values())
    
    def get_active_sessions(self) -> List[Session]:
        with self._lock:
            return [
                s for s in self._sessions.values()
                if s.is_active and not s.is_expired
            ]


def require_role(required_role: UserRole):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            auth_manager = AuthenticationManager()
            
            session_token = kwargs.get('session_token')
            if session_token is None and args:
                for arg in args:
                    if isinstance(arg, str) and len(arg) == 64:
                        session_token = arg
                        break
            
            user = auth_manager.validate_session(session_token) if session_token else None
            
            if user is None:
                raise PermissionError("Authentication required")
            
            if not user.has_permission(required_role):
                raise PermissionError(
                    f"Insufficient permissions. Required: {required_role.value}, "
                    f"Current: {user.role.value}"
                )
            
            return func(*args, **kwargs)
        return wrapper
    return decorator


auth_manager = AuthenticationManager()
