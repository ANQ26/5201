"""
校园微气候自适应调节系统 - 主程序入口
基于多智能体协商机制的校园环境智能调节系统
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime
from typing import Dict, Any
from collections import deque

from config.settings import WEB_CONFIG

from core.system_coordinator import SystemCoordinator

try:
    import dash
    from dash import dcc, html, Input, Output, State, callback
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    DASH_AVAILABLE = True
except ImportError:
    DASH_AVAILABLE = False
    print("警告: Dash未安装，无法运行Web界面。请运行: pip install dash plotly")


MAX_HISTORY_POINTS = 100


class CampusClimateSystem:
    def __init__(self):
        self.coordinator = SystemCoordinator()
        
        self.temperature_history: Dict[str, deque] = {}
        self.humidity_history: Dict[str, deque] = {}
        self.occupancy_history: Dict[str, deque] = {}
        self.energy_history: deque = deque(maxlen=MAX_HISTORY_POINTS)
        self.comfort_history: deque = deque(maxlen=MAX_HISTORY_POINTS)
        self.timestamps: deque = deque(maxlen=MAX_HISTORY_POINTS)
        
        self._initialize_history()
    
    def _initialize_history(self):
        from config.settings import CAMPUS_ZONES
        for zone_id in CAMPUS_ZONES.keys():
            self.temperature_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
            self.humidity_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
            self.occupancy_history[zone_id] = deque(maxlen=MAX_HISTORY_POINTS)
    
    def start(self):
        self.coordinator.start()
        self.coordinator.add_callback(self._on_data_update)
    
    def stop(self):
        self.coordinator.stop()
    
    def _on_data_update(self, data: Dict[str, Any]):
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if data.get("type") == "zone_update":
            zone_id = data.get("zone_id")
            decision = data.get("decision", {})
            sensor_data = data.get("sensor_data", {})
            
            if zone_id in self.temperature_history:
                self.temperature_history[zone_id].append(
                    sensor_data.get("temperature", 24.0)
                )
                self.humidity_history[zone_id].append(
                    sensor_data.get("humidity", 50.0)
                )
                self.occupancy_history[zone_id].append(
                    sensor_data.get("occupancy_rate", 0.3) * 100
                )
            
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
    
    def get_system_status(self) -> Dict[str, Any]:
        return self.coordinator.get_system_status()
    
    def get_zone_data(self) -> Dict[str, Any]:
        from config.settings import CAMPUS_ZONES
        
        zone_decisions = self.coordinator.get_all_zone_decisions()
        sensor_data = self.coordinator.sensor_network.get_all_zone_data()
        
        zones_info = {}
        for zone_id, zone_config in CAMPUS_ZONES.items():
            decision = zone_decisions.get(zone_id)
            sensor = sensor_data.get(zone_id)
            
            zones_info[zone_id] = {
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
        
        return zones_info
    
    def simulate_scenario(self, scenario: str):
        from config.settings import CAMPUS_ZONES
        
        if scenario == "peak_hour":
            for zone_id in CAMPUS_ZONES.keys():
                zone_config = CAMPUS_ZONES[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.9),
                    temperature=zone_config["optimal_temp"] + 2.0
                )
        elif scenario == "low_usage":
            for zone_id in CAMPUS_ZONES.keys():
                zone_config = CAMPUS_ZONES[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.1),
                    temperature=zone_config["optimal_temp"] - 1.0
                )
        elif scenario == "normal":
            for zone_id in CAMPUS_ZONES.keys():
                zone_config = CAMPUS_ZONES[zone_id]
                self.coordinator.simulate_zone_state(
                    zone_id=zone_id,
                    occupancy=int(zone_config["max_capacity"] * 0.5),
                    temperature=zone_config["optimal_temp"]
                )


def create_dash_app(system: CampusClimateSystem) -> dash.Dash:
    app = dash.Dash(
        __name__,
        title="校园微气候自适应调节系统"
    )
    
    zone_colors = {
        "library": "#1f77b4",
        "classroom_a": "#ff7f0e",
        "classroom_b": "#2ca02c",
        "dormitory": "#d62728",
        "cafeteria": "#9467bd",
        "gymnasium": "#8c564b"
    }
    
    app.layout = html.Div([
        html.Div([
            html.H1("校园微气候自适应调节系统", 
                    style={"textAlign": "center", "color": "#2c3e50", "marginBottom": "10px"}),
            html.P("基于多智能体协商机制的智能环境调节系统", 
                   style={"textAlign": "center", "color": "#7f8c8d", "marginBottom": "20px"})
        ], style={"backgroundColor": "#f8f9fa", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("系统状态", style={"color": "#2c3e50"}),
            html.Div(id="system-status", style={"display": "flex", "flexWrap": "wrap", "gap": "20px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("校园区域实时状态", style={"color": "#2c3e50", "marginBottom": "15px"}),
            html.Div(id="zones-overview", style={"display": "flex", "flexWrap": "wrap", "gap": "15px"})
        ], style={"backgroundColor": "#ffffff", "padding": "20px", "borderRadius": "10px", "marginBottom": "20px"}),
        
        html.Div([
            html.H3("能耗与舒适度趋势", style={"color": "#2c3e50", "marginBottom": "15px"}),
            dcc.Graph(id="trends-chart", style={"height": "400px"})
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
            interval=WEB_CONFIG.get("refresh_interval", 2000),
            n_intervals=0
        )
    ], style={"maxWidth": "1400px", "margin": "0 auto", "padding": "20px", "backgroundColor": "#ecf0f1"})
    
    @callback(
        Output("system-status", "children"),
        Input("interval-component", "n_intervals")
    )
    def update_system_status(n):
        status = system.get_system_status()
        savings = system.coordinator.get_energy_savings_estimate()
        
        return [
            html.Div([
                html.H4("系统状态", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(status.get("status", "unknown").upper(), 
                       style={"fontSize": "24px", "fontWeight": "bold", 
                              "color": "#27ae60" if status.get("running") else "#e74c3c"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("管理区域", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{status.get('zones_count', 0)} 个", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": "#3498db"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("节能估计", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{savings.get('savings_percent', 0):.1f}%", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": "#27ae60"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"}),
            
            html.Div([
                html.H4("决策次数", style={"color": "#7f8c8d", "marginBottom": "5px"}),
                html.P(f"{status.get('decisions_count', 0)}", 
                       style={"fontSize": "24px", "fontWeight": "bold", "color": "#9b59b6"})
            ], style={"flex": "1", "minWidth": "150px", "padding": "15px", "backgroundColor": "#f8f9fa", "borderRadius": "8px"})
        ]
    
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


def main():
    print("=" * 60)
    print("校园微气候自适应调节系统")
    print("基于多智能体协商机制的智能环境调节系统")
    print("=" * 60)
    
    system = CampusClimateSystem()
    system.start()
    
    if DASH_AVAILABLE:
        app = create_dash_app(system)
        
        print(f"\nWeb界面将在以下地址运行: http://{WEB_CONFIG['host']}:{WEB_CONFIG['port']}")
        print("按 Ctrl+C 停止系统\n")
        
        try:
            app.run_server(
                host=WEB_CONFIG["host"],
                port=WEB_CONFIG["port"],
                debug=WEB_CONFIG.get("debug", False)
            )
        except KeyboardInterrupt:
            print("\n正在停止系统...")
            system.stop()
            print("系统已停止")
    else:
        print("\n警告: Dash未安装，无法启动Web界面")
        print("请安装依赖: pip install dash plotly")
        print("\n系统核心功能仍在运行...")
        print("按 Ctrl+C 停止系统\n")
        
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
