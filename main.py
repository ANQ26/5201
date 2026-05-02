"""
校园微气候自适应调节系统 - 增强版主程序
集成：全局异常处理、数据库持久化、日志系统、告警系统、用户认证、缓存优化、智能体学习
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import signal
import threading
from datetime import datetime
from typing import Dict, Any, Optional
from collections import deque
from functools import wraps

from utils.exception_handler import (
    GlobalExceptionHandler,
    ErrorSeverity,
    ErrorCategory,
    safe_execute
)
from utils.logger import SystemLogger, LogLevel, system_logger
from utils.cache import (
    zone_status_cache,
    system_status_cache,
    chart_data_cache
)
from utils.database import db_manager
from utils.config_manager import config_manager
from utils.alert_manager import alert_manager, AlertSeverity
from utils.auth_manager import auth_manager, UserRole, Session
from utils.agent_learning import adaptive_learner, PredictionType

from core.system_coordinator import SystemCoordinator

try:
    import dash
    from dash import dcc, html, Input, Output, State, callback, ctx, no_update
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    DASH_AVAILABLE = True
except ImportError:
    DASH_AVAILABLE = False
    print("警告: Dash未安装，无法运行Web界面。请运行: pip install dash plotly")


MAX_HISTORY_POINTS = 100
CURRENT_SESSION: Optional[str] = None


def handle_exception(exc: Exception, context: str = ""):
    exception_handler = GlobalExceptionHandler()
    exception_handler.handle_exception(
        exc,
        severity=ErrorSeverity.ERROR,
        category=ErrorCategory.UNKNOWN,
        context=context
    )
    system_logger.log_system_event(
        event="EXCEPTION",
        details=f"{context}: {str(exc)}",
        level=LogLevel.ERROR
    )


class EnhancedCampusClimateSystem:
    def __init__(self):
        self.coordinator = SystemCoordinator()
        
        self.temperature_history: Dict[str, deque] = {}
        self.humidity_history: Dict[str, deque] = {}
        self.occupancy_history: Dict[str, deque] = {}
        self.energy_history: deque = deque(maxlen=MAX_HISTORY_POINTS)
        self.comfort_history: deque = deque(maxlen=MAX_HISTORY_POINTS)
        self.timestamps: deque = deque(maxlen=MAX_HISTORY_POINTS)
        
        self._running = False
        self._lock = threading.Lock()
        
        self._initialize_history()
        self._setup_alert_callbacks()
    
    def _initialize_history(self):
        campus_zones = config_manager.campus_zones
        for zone_id in campus_zones.keys():
            self.temperature_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
            self.humidity_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
            self.occupancy_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
    
    def _setup_alert_callbacks(self):
        def on_alert(alert):
            system_logger.log_alert(
                alert_type=alert.alert_type.value,
                zone_id=alert.zone_id or "global",
                message=alert.message,
                threshold=alert.threshold_value,
                value=alert.current_value,
                level=LogLevel.WARNING if alert.severity == AlertSeverity.WARNING else LogLevel.ERROR
            )
        
        alert_manager.add_callback(on_alert)
    
    def start(self):
        with self._lock:
            if self._running:
                return
            
            self._running = True
            self.coordinator.start()
            self.coordinator.add_callback(self._on_data_update)
            
            system_logger.log_system_event(
                event="SYSTEM_START",
                details="校园微气候自适应调节系统已启动"
            )
    
    def stop(self):
        with self._lock:
            if not self._running:
                return
            
            self._running = False
            self.coordinator.stop()
            
            system_logger.log_system_event(
                event="SYSTEM_STOP",
                details="校园微气候自适应调节系统已停止"
            )
    
    @safe_execute(default_return=None, severity=ErrorSeverity.MEDIUM, category=ErrorCategory.AGENT)
    def _on_data_update(self, data: Dict[str, Any]):
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if data.get("type") == "zone_update":
            zone_id = data.get("zone_id")
            decision = data.get("decision", {})
            sensor_data = data.get("sensor_data", {})
            
            if zone_id in self.temperature_history:
                temp = sensor_data.get("temperature", 24.0)
                humidity = sensor_data.get("humidity", 50.0)
                occupancy_rate = sensor_data.get("occupancy_rate", 0.3)
                
                self.temperature_history[zone_id].append(temp)
                self.humidity_history[zone_id].append(humidity)
                self.occupancy_history[zone_id].append(occupancy_rate * 100)
                
                adaptive_learner.add_observation(
                    zone_id=zone_id,
                    observation_type="temperature",
                    value=temp
                )
                adaptive_learner.add_observation(
                    zone_id=zone_id,
                    observation_type="humidity",
                    value=humidity
                )
                adaptive_learner.add_observation(
                    zone_id=zone_id,
                    observation_type="occupancy",
                    value=occupancy_rate
                )
                
                self._check_alerts(zone_id, temp, humidity, occupancy_rate)
            
            if zone_id == list(self.temperature_history.keys())[0]:
                self.timestamps.append(timestamp)
                savings = self.coordinator.get_energy_savings_estimate()
                self.energy_history.append(savings.get("savings_percent", 0))
                
                avg_comfort = 0.0
                decisions = self.coordinator.get_all_zone_decisions()
                for d in decisions.values():
                    avg_comfort += d.comfort_estimate
                if decisions:
                    avg_comfort /= len(decisions)
                self.comfort_history.append(avg_comfort * 100)
            
            self._save_to_database(zone_id, decision, sensor_data)
    
    def _check_alerts(self, zone_id: str, temp: float, humidity: float, occupancy_rate: float):
        campus_zones = config_manager.campus_zones
        zone_config = campus_zones.get(zone_id, {})
        optimal_temp = zone_config.get("optimal_temp", 24.0)
        
        alert_manager.check_temperature(zone_id, temp, optimal_temp)
        alert_manager.check_humidity(zone_id, humidity)
        alert_manager.check_occupancy(zone_id, occupancy_rate)
    
    def _save_to_database(self, zone_id: str, decision: Dict, sensor_data: Dict):
        try:
            temp = sensor_data.get("temperature")
            humidity = sensor_data.get("humidity")
            
            if temp is not None:
                db_manager.insert_sensor_reading(
                    zone_id=zone_id,
                    sensor_type="temperature",
                    value=temp,
                    unit="°C"
                )
            
            if humidity is not None:
                db_manager.insert_sensor_reading(
                    zone_id=zone_id,
                    sensor_type="humidity",
                    value=humidity,
                    unit="%"
                )
            
            db_manager.insert_zone_decision(
                zone_id=zone_id,
                target_temperature=decision.get("target_temperature", 24.0),
                target_humidity=decision.get("target_humidity", 50.0),
                energy_estimate=decision.get("energy_estimate", 0.5),
                comfort_estimate=decision.get("comfort_estimate", 0.5),
                flow_status=decision.get("flow_status", "normal"),
                reasoning=decision.get("reasoning", ""),
                negotiation_status=decision.get("negotiation_status", "unknown"),
                convergence_score=decision.get("convergence_score", 0.0)
            )
        except Exception as e:
            handle_exception(e, "保存数据到数据库失败")
    
    def get_system_status(self) -> Dict[str, Any]:
        cache_key = "system_status"
        cached = system_status_cache.get(cache_key)
        if cached is not None:
            return cached
        
        status = self.coordinator.get_system_status()
        savings = self.coordinator.get_energy_savings_estimate()
        
        result = {
            "status": status.get("status", "unknown"),
            "running": status.get("running", False),
            "zones_count": status.get("zones_count", 0),
            "decisions_count": status.get("decisions_count", 0),
            "savings_percent": savings.get("savings_percent", 0),
            "active_alerts": len(alert_manager.get_active_alerts()),
            "can_continue": GlobalExceptionHandler().can_continue()
        }
        
        system_status_cache.set(cache_key, result, ttl_seconds=1)
        return result
    
    def get_zone_data(self) -> Dict[str, Any]:
        campus_zones = config_manager.campus_zones
        zone_decisions = self.coordinator.get_all_zone_decisions()
        sensor_data = self.coordinator.sensor_network.get_all_zone_data()
        
        zones_info = {}
        for zone_id, zone_config in campus_zones.items():
            cache_key = f"zone:{zone_id}"
            cached = zone_status_cache.get(cache_key)
            if cached is not None:
                zones_info[zone_id] = cached
                continue
            
            decision = zone_decisions.get(zone_id)
            sensor = sensor_data.get(zone_id)
            
            zone_info = {
                "name": zone_config["name"],
                "current_temp": sensor.temperature if sensor else zone_config["optimal_temp"],
                "target_temp": decision.target_temperature if decision else zone_config["optimal_temp"],
                "current_humidity": sensor.humidity if sensor else zone_config["optimal_humidity"],
                "occupancy": sensor.occupancy if sensor else int(zone_config["max_capacity"] * 0.3),
                "max_capacity": zone_config["max_capacity"],
                "occupancy_rate": sensor.occupancy_rate if sensor else 0.3,
                "energy_estimate": decision.energy_estimate if decision else 0.5,
                "comfort_estimate": decision.comfort_estimate if decision else 0.5,
                "flow_status": decision.flow_status if decision else "normal",
                "reasoning": decision.reasoning if decision else "系统初始化中",
                "negotiation_status": (
                    decision.negotiation_result.status.value
                    if decision and decision.negotiation_result
                    else "unknown"
                ),
                "convergence_score": (
                    decision.negotiation_result.convergence_score
                    if decision and decision.negotiation_result
                    else 0.0
                )
            }
            
            zones_info[zone_id] = zone_info
            zone_status_cache.set(cache_key, zone_info, ttl_seconds=2)
        
        return zones_info
    
    def simulate_scenario(self, scenario: str):
        campus_zones = config_manager.campus_zones
        
        if scenario == "peak_hour":
            for zone_id in campus_zones.keys():
                zone_config = campus_zones[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.9),
                    temperature=zone_config["optimal_temp"] + 2.0
                )
            system_logger.log_system_event("SCENARIO_PEAK", "模拟高峰时段场景")
        elif scenario == "low_usage":
            for zone_id in campus_zones.keys():
                zone_config = campus_zones[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.1),
                    temperature=zone_config["optimal_temp"] - 1.0
                )
            system_logger.log_system_event("SCENARIO_LOW", "模拟低峰时段场景")
        elif scenario == "normal":
            for zone_id in campus_zones.keys():
                zone_config = campus_zones[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.5),
                    temperature=zone_config["optimal_temp"]
                )
            system_logger.log_system_event("SCENARIO_NORMAL", "模拟正常时段场景")
        
        zone_status_cache.clear()
        system_status_cache.clear()
    
    def get_predictions(self, zone_id: str) -> Dict[str, Any]:
        temp_pred = adaptive_learner.predict(
            zone_id=zone_id,
            prediction_type=PredictionType.TEMPERATURE
        )
        occupancy_pred = adaptive_learner.predict(
            zone_id=zone_id,
            prediction_type=PredictionType.OCCUPANCY
        )
        
        return {
            "temperature": {
                "predicted": temp_pred.predicted_value,
                "confidence": temp_pred.confidence,
                "horizon_minutes": temp_pred.prediction_horizon_minutes
            },
            "occupancy": {
                "predicted": occupancy_pred.predicted_value,
                "confidence": occupancy_pred.confidence,
                "horizon_minutes": occupancy_pred.prediction_horizon_minutes
            }
        }


def create_enhanced_dash_app(system: EnhancedCampusClimateSystem) -> dash.Dash:
    app = dash.Dash(
        __name__,
        title="校园微气候自适应调节系统 - 增强版",
        suppress_callback_exceptions=True
    )
    
    zone_colors = {
        "library": "#1f77b4",
        "classroom_a": "#ff7f0e",
        "classroom_b": "#2ca02c",
        "dormitory": "#d62728",
        "cafeteria": "#9467bd",
        "gymnasium": "#8c564b"
    }
    
    login_layout = html.Div([
        html.Div([
            html.H2("系统登录", style={"textAlign": "center", "marginBottom": "30px"}),
            html.Div([
                html.Div([
                    html.Label("用户名:", style={"fontWeight": "bold"}),
                    dcc.Input(
                        id="login-username",
                        type="text",
                        placeholder="请输入用户名",
                        style={"width": "100%", "padding": "10px", "marginTop": "5px", "marginBottom": "15px", "borderRadius": "5px", "border": "1px solid #ddd"}
                    ),
                ]),
                html.Div([
                    html.Label("密码:", style={"fontWeight": "bold"}),
                    dcc.Input(
                        id="login-password",
                        type="password",
                        placeholder="请输入密码",
                        style={"width": "100%", "padding": "10px", "marginTop": "5px", "marginBottom": "15px", "borderRadius": "5px", "border": "1px solid #ddd"}
                    ),
                ]),
                html.Button(
                    "登录",
                    id="login-button",
                    n_clicks=0,
                    style={"width": "100%", "padding": "12px", "backgroundColor": "#3498db", "color": "white", "border": "none", "borderRadius": "5px", "cursor": "pointer", "fontSize": "16px"}
                ),
                html.Div(id="login-error", style={"marginTop": "15px", "color": "#e74c3c", "textAlign": "center"})
            ], style={"maxWidth": "400px", "margin": "0 auto", "padding": "40px", "backgroundColor": "white", "borderRadius": "10px", "boxShadow": "0 4px 6px rgba(0,0,0,0.1)"})
        ], style={"padding": "50px", "minHeight": "100vh", "backgroundColor": "#ecf0f1"})
    ])
    
    main_layout = html.Div([
        dcc.Store(id="session-store", data={"token": None}),
        
        html.Div([
            html.H1("校园微气候自适应调节系统", 
                    style={"textAlign": "center", "color": "#2c3e50", "marginBottom": "10px", "display": "inline-block"}),
            html.Div([
                html.Span(id="user-display", style={"marginRight": "15px", "color": "#7f8c8d"}),
                html.Button("退出登录", id="logout-button", n_clicks=0,
                           style={"padding": "5px 15px", "backgroundColor": "#95a5a6", "color": "white", "border": "none", "borderRadius": "4px", "cursor": "pointer"})
            ], style={"float": "right", "marginTop": "15px"})
        ], style={"backgroundColor": "#f8f9fa", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("系统状态", style={"color": "#2c3e50"}),
            html.Div(id="system-status", style={"display": "flex", "flexWrap": "wrap", "gap": "20px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("活跃告警", style={"color": "#2c3e50", "marginBottom": "15px"}),
            html.Div(id="alerts-panel", style={"maxHeight": "150px", "overflowY": "auto"})
        ], style={"backgroundColor": "#fff3cd", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("校园区域实时状态", style={"color": "#2c3e50", "marginBottom": "15px"}),
            html.Div(id="zones-overview", style={"display": "flex", "flexWrap": "wrap", "gap": "15px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("能耗与舒适度趋势", style={"color": "#2c3e50", "marginBottom": "15px"}),
            dcc.Graph(id="trends-chart", style={"height": "400px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("预测分析", style={"color": "#2c3e50", "marginBottom": "15px"}),
            dcc.Dropdown(
                id="prediction-zone-selector",
                options=[
                    {"label": "图书馆", "value": "library"},
                    {"label": "教学楼A区", "value": "classroom_a"},
                    {"label": "教学楼B区", "value": "classroom_b"},
                    {"label": "学生宿舍", "value": "dormitory"},
                    {"label": "食堂", "value": "cafeteria"},
                    {"label": "体育馆", "value": "gymnasium"}
                ],
                value="library",
                style={"marginBottom": "15px"}
            ),
            html.Div(id="prediction-panel")
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("智能体协商详情", style={"color": "#2c3e50", "marginBottom": "15px"}),
            dcc.Dropdown(
                id="zone-selector",
                options=[
                    {"label": "图书馆", "value": "library"},
                    {"label": "教学楼A区", "value": "classroom_a"},
                    {"label": "教学楼B区", "value": "classroom_b"},
                    {"label": "学生宿舍", "value": "dormitory"},
                    {"label": "食堂", "value": "cafeteria"},
                    {"label": "体育馆", "value": "gymnasium"}
                ],
                value="library",
                style={"marginBottom": "15px"}
            ),
            html.Div(id="negotiation-details")
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("场景模拟", style={"color": "#2c3e50", "marginBottom": "15px"}),
            html.Div([
                html.Button("高峰时段", id="btn-peak", n_clicks=0, 
                           style={"marginRight": "10px", "padding": "10px 20px", "backgroundColor": "#e74c3c", "color": "white", "border": "none", "borderRadius": "5px", "cursor": "pointer"}),
                html.Button("正常时段", id="btn-normal", n_clicks=0,
                           style={"marginRight": "10px", "padding": "10px 20px", "backgroundColor": "#3498db", "color": "white", "border": "none", "borderRadius": "5px", "cursor": "pointer"}),
                html.Button("低峰时段", id="btn-low", n_clicks=0,
                           style={"padding": "10px 20px", "backgroundColor": "#95a5a6", "color": "white", "border": "none", "borderRadius": "5px", "cursor": "pointer"})
            ]),
            html.Div(id="scenario-status", style={"marginTop": "15px", "padding": "10px", "backgroundColor": "#e8f4f8", "borderRadius": "5px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        dcc.Interval(
            id="interval-component",
            interval=config_manager.web_config.get("refresh_interval", 2000),
            n_intervals=0
        )
    ], style={"maxWidth": "1400px", "margin": "0 auto", "padding": "20px", "backgroundColor": "#ecf0f1"})
    
    app.layout = html.Div([
        dcc.Location(id='url', refresh=False),
        dcc.Store(id='is-logged-in', data=False),
        html.Div(id='page-content')
    ])
    
    @app.callback(
        [Output('is-logged-in', 'data'),
         Output('page-content', 'children'),
         Output('session-store', 'data')],
        [Input('url', 'pathname')],
        [State('is-logged-in', 'data'),
         State('session-store', 'data')]
    )
    def display_page(pathname, is_logged_in, session_data):
        global CURRENT_SESSION
        
        if session_data and session_data.get("token"):
            user = auth_manager.validate_session(session_data["token"])
            if user:
                CURRENT_SESSION = session_data["token"]
                return True, main_layout, session_data
        
        CURRENT_SESSION = None
        return False, login_layout, {"token": None}
    
    @callback(
        [Output('login-error', 'children'),
         Output('is-logged-in', 'data', allow_duplicate=True),
         Output('session-store', 'data', allow_duplicate=True)],
        [Input('login-button', 'n_clicks')],
        [State('login-username', 'value'),
         State('login-password', 'value')],
        prevent_initial_call=True
    )
    def handle_login(n_clicks, username, password):
        if not username or not password:
            return "请输入用户名和密码", no_update, no_update
        
        session = auth_manager.authenticate(
            username=username,
            password=password
        )
        
        if session:
            global CURRENT_SESSION
            CURRENT_SESSION = session.session_token
            return "", True, {"token": session.session_token}
        else:
            user = auth_manager.get_user(username)
            if user and not user.is_active:
                return "账户已被锁定，请联系管理员", no_update, no_update
            return "用户名或密码错误", no_update, no_update
    
    @callback(
        Output('is-logged-in', 'data', allow_duplicate=True),
        [Input('logout-button', 'n_clicks')],
        prevent_initial_call=True
    )
    def handle_logout(n_clicks):
        global CURRENT_SESSION
        if CURRENT_SESSION:
            auth_manager.logout(CURRENT_SESSION)
            CURRENT_SESSION = None
        return False
    
    @callback(
        Output('user-display', 'children'),
        [Input('interval-component', 'n_intervals')],
        [State('session-store', 'data')]
    )
    def update_user_display(n, session_data):
        if not session_data or not session_data.get("token"):
            return ""
        
        user = auth_manager.validate_session(session_data["token"])
        if user:
            return f"当前用户: {user.username} ({user.role.value})"
        return ""
    
    @callback(
        Output("system-status", "children"),
        Input("interval-component", "n_intervals")
    )
    def update_system_status(n):
        status = system.get_system_status()
        
        status_color = "#27ae60" if status.get("running") else "#e74c3c"
        alerts_color = "#e74c3c" if status.get("active_alerts", 0) > 0 else "#95a5a6"
        
        return [
            html.Div([
                html.H4("系统状态", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(status.get("status", "unknown").upper(), 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": status_color})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("管理区域", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{status.get('zones_count', 0)} 个", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": "#3498db"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("节能估计", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{status.get('savings_percent', 0):.1f}%", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": "#27ae60"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("活跃告警", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{status.get('active_alerts', 0)}", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": alerts_color})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
        ]
    
    @callback(
        Output("alerts-panel", "children"),
        Input("interval-component", "n_intervals")
    )
    def update_alerts(n):
        alerts = alert_manager.get_active_alerts()
        
        if not alerts:
            return html.P("当前无活跃告警", style={"color": "#856404", "margin": "0"})
        
        alert_items = []
        for alert in alerts[:10]:
            severity_color = {
                "info": "#17a2b8",
                "warning": "#ffc107",
                "error": "#dc3545",
                "critical": "#dc3545"
            }.get(alert.severity.value, "#6c757d")
            
            alert_items.append(html.Div([
                html.Span(f"[{alert.severity.value.upper()}] ", 
                         style={"color": severity_color, "fontWeight": "bold"}),
                html.Span(f"{alert.zone_id or '系统'}: {alert.message}"),
                html.Span(f" ({alert.timestamp.strftime('%H:%M:%S')})", 
                         style={"color": "#856404", "fontSize": "12px"})
            ], style={"padding": "8px", "borderBottom": "1px solid #ffeaa7"}))
        
        return alert_items
    
    @callback(
        Output("zones-overview", "children"),
        Input("interval-component", "n_intervals")
    )
    def update_zones_overview(n):
        zones_data = system.get_zone_data()
        cards = []
        
        for zone_id, data in zones_data.items():
            occupancy_color = (
                "#e74c3c" if data["occupancy_rate"] > 0.85
                else "#f39c12" if data["occupancy_rate"] > 0.6
                else "#27ae60"
            )
            
            temp_diff = data["current_temp"] - data["target_temp"]
            temp_status = (
                "偏高" if temp_diff > 1.0
                else "偏低" if temp_diff < -1.0
                else "正常"
            )
            temp_color = "#e74c3c" if abs(temp_diff) > 1.0 else "#27ae60"
            
            flow_status_text = {
                "normal": "正常",
                "high": "较高",
                "overloaded": "过载",
                "low": "较低"
            }.get(data["flow_status"], "未知")
            
            cards.append(html.Div([
                html.H4(data["name"], style={"marginTop": "0", "color": zone_colors.get(zone_id, "#2c3e50")}),
                html.Div([
                    html.Div([
                        html.Small("温度", style={"color": "#7f8c8d"}),
                        html.P(f"{data['current_temp']:.1f}°C → {data['target_temp']:.1f}°C",
                               style={"margin": "5px 0", "fontSize": "16px", "fontWeight": "bold", "color": temp_color})
                    ], style={"flex": "1", "padding": "5px"}),
                    
                    html.Div([
                        html.Small("湿度", style={"color": "#7f8c8d"}),
                        html.P(f"{data['current_humidity']:.1f}%",
                               style={"margin": "5px 0", "fontSize": "16px", "fontWeight": "bold", "color": "#3498db"})
                    ], style={"flex": "1", "padding": "5px"}),
                    
                    html.Div([
                        html.Small("人流", style={"color": "#7f8c8d"}),
                        html.P(f"{data['occupancy']}/{data['max_capacity']} ({data['occupancy_rate']*100:.0f}%)",
                               style={"margin": "5px 0", "fontSize": "16px", "fontWeight": "bold", "color": occupancy_color})
                    ], style={"flex": "1", "padding": "5px"})
                ], style={"display": "flex", "marginBottom": "10px"}),
                
                html.Div([
                    html.Small(f"节能: {data['energy_estimate']*100:.0f}% | 舒适: {data['comfort_estimate']*100:.0f}%",
                               style={"color": "#7f8c8d"})
                ], style={"marginBottom": "5px"}),
                
                html.Div([
                    html.Small(f"协商状态: {data['negotiation_status']} (收敛度: {data['convergence_score']*100:.0f}%)",
                               style={"color": "#95a5a6", "fontSize": "12px"})
                ])
            ], style={"flex": "1", "minWidth": "300px", "padding": "15px", 
                      "backgroundColor": "#f8f9fa", "borderRadius": "10px",
                      "borderLeft": f"5px solid {zone_colors.get(zone_id, '#2c3e50')}"}))
        
        return cards
    
    @callback(
        Output("trends-chart", "figure"),
        Input("interval-component", "n_intervals")
    )
    def update_trends_chart(n):
        fig = make_subplots(
            rows=2, cols=1,
            subplot_titles=("能耗优化趋势", "舒适度趋势"),
            shared_xaxes=True
        )
        
        timestamps = list(system.timestamps)
        energy_data = list(system.energy_history)
        comfort_data = list(system.comfort_history)
        
        if timestamps and energy_data:
            fig.add_trace(
                go.Scatter(
                    x=timestamps,
                    y=energy_data,
                    mode="lines+markers",
                    name="节能百分比",
                    line=dict(color="#27ae60", width=2),
                    fill="tozeroy",
                    fillcolor="rgba(39, 174, 96, 0.2)"
                ),
                row=1, col=1
            )
        
        if timestamps and comfort_data:
            fig.add_trace(
                go.Scatter(
                    x=timestamps,
                    y=comfort_data,
                    mode="lines+markers",
                    name="舒适度评分",
                    line=dict(color="#3498db", width=2),
                    fill="tozeroy",
                    fillcolor="rgba(52, 152, 219, 0.2)"
                ),
                row=2, col=1
            )
        
        fig.update_layout(
            height=400,
            showlegend=False,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)"
        )
        
        fig.update_yaxes(range=[0, 100], row=1, col=1, title_text="%")
        fig.update_yaxes(range=[0, 100], row=2, col=1, title_text="%")
        
        return fig
    
    @callback(
        Output("prediction-panel", "children"),
        [Input("prediction-zone-selector", "value"),
         Input("interval-component", "n_intervals")]
    )
    def update_prediction_panel(zone_id, n):
        predictions = system.get_predictions(zone_id)
        zones_data = system.get_zone_data()
        zone_info = zones_data.get(zone_id, {})
        
        return html.Div([
            html.Div([
                html.Div([
                    html.H5("温度预测", style={"color": "#e67e22", "marginBottom": "10px"}),
                    html.P(f"当前温度: {zone_info.get('current_temp', 0):.1f}°C", style={"margin": "5px 0"}),
                    html.P(f"预测温度: {predictions['temperature']['predicted']:.1f}°C", 
                           style={"margin": "5px 0", "fontWeight": "bold"}),
                    html.P(f"置信度: {predictions['temperature']['confidence']*100:.0f}%", 
                           style={"margin": "5px 0", "color": "#7f8c8d"}),
                    html.P(f"预测时间: 未来{predictions['temperature']['horizon_minutes']}分钟", 
                           style={"margin": "5px 0", "color": "#95a5a6", "fontSize": "12px"})
                ], style={"flex": "1", "padding": "15px", "backgroundColor": "#fef9e7", "borderRadius": "8px", "marginRight": "10px"}),
                
                html.Div([
                    html.H5("人流预测", style={"color": "#27ae60", "marginBottom": "10px"}),
                    html.P(f"当前人流率: {zone_info.get('occupancy_rate', 0)*100:.0f}%", style={"margin": "5px 0"}),
                    html.P(f"预测人流率: {predictions['occupancy']['predicted']*100:.0f}%", 
                           style={"margin": "5px 0", "fontWeight": "bold"}),
                    html.P(f"置信度: {predictions['occupancy']['confidence']*100:.0f}%", 
                           style={"margin": "5px 0", "color": "#7f8c8d"}),
                    html.P(f"预测时间: 未来{predictions['occupancy']['horizon_minutes']}分钟", 
                           style={"margin": "5px 0", "color": "#95a5a6", "fontSize": "12px"})
                ], style={"flex": "1", "padding": "15px", "backgroundColor": "#eafaf1", "borderRadius": "8px"})
            ], style={"display": "flex"})
        ])
    
    @callback(
        Output("negotiation-details", "children"),
        [Input("zone-selector", "value"),
         Input("interval-component", "n_intervals")]
    )
    def update_negotiation_details(zone_id, n):
        zones_data = system.get_zone_data()
        data = zones_data.get(zone_id, {})
        
        if not data:
            return html.P("暂无数据", style={"color": "#95a5a6"})
        
        decision = system.coordinator.get_zone_decision(zone_id)
        
        learning_stats = adaptive_learner.get_statistics(zone_id)
        
        return html.Div([
            html.Div([
                html.H4(f"{data['name']} - 智能体协商详情", 
                        style={"color": zone_colors.get(zone_id, "#2c3e50"), "marginBottom": "15px"}),
                
                html.Div([
                    html.Div([
                        html.H5("节能Agent", style={"color": "#e67e22", "marginBottom": "10px"}),
                        html.P(f"优先级: 0.3", style={"margin": "5px 0", "color": "#7f8c8d"}),
                        html.P(f"效用评分: {data['energy_estimate']*100:.1f}%", 
                               style={"margin": "5px 0", "fontWeight": "bold"}),
                        html.P("目标: 降低空调能耗15%", style={"margin": "5px 0", "color": "#95a5a6", "fontSize": "12px"})
                    ], style={"flex": "1", "padding": "15px", "backgroundColor": "#fef9e7", "borderRadius": "8px", "marginRight": "10px"}),
                    
                    html.Div([
                        html.H5("舒适度Agent", style={"color": "#3498db", "marginBottom": "10px"}),
                        html.P(f"优先级: 0.4", style={"margin": "5px 0", "color": "#7f8c8d"}),
                        html.P(f"效用评分: {data['comfort_estimate']*100:.1f}%", 
                               style={"margin": "5px 0", "fontWeight": "bold"}),
                        html.P("目标: 维持PMV舒适度指数在±0.5", style={"margin": "5px 0", "color": "#95a5a6", "fontSize": "12px"})
                    ], style={"flex": "1", "padding": "15px", "backgroundColor": "#e8f4f8", "borderRadius": "8px", "marginRight": "10px"}),
                    
                    html.Div([
                        html.H5("人流调度Agent", style={"color": "#27ae60", "marginBottom": "10px"}),
                        html.P(f"优先级: 0.3", style={"margin": "5px 0", "color": "#7f8c8d"}),
                        html.P(f"人流状态: {data['flow_status']}", 
                               style={"margin": "5px 0", "fontWeight": "bold"}),
                        html.P("目标: 人流密度控制在85%以下", style={"margin": "5px 0", "color": "#95a5a6", "fontSize": "12px"})
                    ], style={"flex": "1", "padding": "15px", "backgroundColor": "#eafaf1", "borderRadius": "8px"})
                ], style={"display": "flex", "marginBottom": "20px"})
            ]),
            
            html.Div([
                html.H5("学习状态", style={"color": "#2c3e50", "marginBottom": "10px"}),
                html.Div([
                    html.P(f"成功决策: {learning_stats['success_count']} | 失败决策: {learning_stats['failure_count']}", 
                           style={"margin": "5px 0"}),
                    html.P(f"成功率: {learning_stats['success_rate']*100:.1f}%", 
                           style={"margin": "5px 0", "color": "#27ae60" if learning_stats['success_rate'] > 0.7 else "#e74c3c"}),
                    html.P(f"累计奖励: {learning_stats['total_reward']:.2f}", 
                           style={"margin": "5px 0", "color": "#7f8c8d"})
                ], style={"padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"})
            ], style={"marginBottom": "20px"}),
            
            html.Div([
                html.H5("决策推理", style={"color": "#2c3e50", "marginBottom": "10px"}),
                html.Div([
                    html.P(data.get("reasoning", "系统初始化中"), 
                           style={"margin": "0", "lineHeight": "1.6", "color": "#34495e"})
                ], style={"padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px", "borderLeft": "4px solid #3498db"})
            ])
        ])
    
    @callback(
        Output("scenario-status", "children"),
        [Input("btn-peak", "n_clicks"),
         Input("btn-normal", "n_clicks"),
         Input("btn-low", "n_clicks")]
    )
    def handle_scenario_buttons(peak_clicks, normal_clicks, low_clicks):
        import dash.callback_context as ctx
        
        if not ctx.triggered:
            return html.P("选择一个场景来模拟不同的校园环境状态", style={"margin": "0", "color": "#7f8c8d"})
        
        button_id = ctx.triggered[0]["prop_id"].split(".")[0]
        
        if button_id == "btn-peak":
            system.simulate_scenario("peak_hour")
            return html.P("已模拟高峰时段场景 - 高人流密度、高环境负荷", 
                          style={"margin": "0", "color": "#e74c3c", "fontWeight": "bold"})
        elif button_id == "btn-normal":
            system.simulate_scenario("normal")
            return html.P("已模拟正常时段场景 - 典型校园环境状态", 
                          style={"margin": "0", "color": "#3498db", "fontWeight": "bold"})
        elif button_id == "btn-low":
            system.simulate_scenario("low_usage")
            return html.P("已模拟低峰时段场景 - 低人流密度、节能优化优先", 
                          style={"margin": "0", "color": "#27ae60", "fontWeight": "bold"})
        
        return html.P("选择一个场景来模拟不同的校园环境状态", style={"margin": "0", "color": "#7f8c8d"})
    
    return app


system: Optional[EnhancedCampusClimateSystem] = None


def signal_handler(sig, frame):
    global system
    print("\n正在停止系统...")
    if system:
        system.stop()
    print("系统已停止")
    sys.exit(0)


def main():
    global system
    
    print("=" * 60)
    print("校园微气候自适应调节系统 - 增强版")
    print("基于多智能体协商机制的智能环境调节系统")
    print("=" * 60)
    
    print("\n[初始化] 加载系统组件...")
    
    print("  - 全局异常处理器")
    GlobalExceptionHandler()
    
    print("  - 日志系统")
    system_logger.log_system_event("SYSTEM_INIT", "系统初始化中")
    
    print("  - 数据库管理器")
    
    print("  - 配置管理器")
    
    print("  - 告警系统")
    
    print("  - 用户认证系统")
    
    print("  - 智能体学习模块")
    
    print("\n[信息] 默认账户:")
    print("  - 管理员: admin / admin123")
    print("  - 操作员: operator / operator123")
    print("  - 观察者: viewer / viewer123")
    
    system = EnhancedCampusClimateSystem()
    system.start()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    if DASH_AVAILABLE:
        app = create_enhanced_dash_app(system)
        
        web_config = config_manager.web_config
        print(f"\n[启动] Web界面将在以下地址运行: http://{web_config['host']}:{web_config['port']}")
        print("[提示] 按 Ctrl+C 停止系统\n")
        
        try:
            app.run_server(
                host=web_config["host"],
                port=web_config["port"],
                debug=web_config.get("debug", False),
                threaded=True
            )
        except KeyboardInterrupt:
            print("\n正在停止系统...")
            system.stop()
            print("系统已停止")
    else:
        print("\n[警告] Dash未安装，无法启动Web界面")
        print("请安装依赖: pip install dash plotly flask")
        print("\n[运行] 系统核心功能仍在运行...")
        print("[提示] 按 Ctrl+C 停止系统\n")
        
        try:
            while True:
                import time
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n正在停止系统...")
            system.stop()
            print("系统已停止")


if __name__ == "__main__":
    main()
