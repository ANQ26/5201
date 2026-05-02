"""
系统语法验证脚本
用于验证项目代码的语法和导入结构
"""
import sys
import os

project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

print("=" * 60)
print("校园微气候自适应调节系统 - 代码验证")
print("=" * 60)

errors = []
successes = []

def test_import(module_name, description):
    try:
        __import__(module_name)
        print(f"[OK] {description}")
        successes.append(module_name)
        return True
    except Exception as e:
        print(f"[FAIL] {description}: {e}")
        errors.append((module_name, str(e)))
        return False

def test_module_structure():
    print("\n[检查包结构]")
    
    test_import("config.settings", "配置模块")
    test_import("config", "config包")
    
    test_import("sensors.base_sensor", "基础传感器模块")
    test_import("sensors.temperature_sensor", "温度传感器模块")
    test_import("sensors.humidity_sensor", "湿度传感器模块")
    test_import("sensors.occupancy_sensor", "人流传感器模块")
    test_import("sensors.sensor_network", "传感器网络模块")
    test_import("sensors", "sensors包")
    
    test_import("agents.base_agent", "基础智能体模块")
    test_import("agents.energy_agent", "节能Agent模块")
    test_import("agents.comfort_agent", "舒适度Agent模块")
    test_import("agents.flow_agent", "人流调度Agent模块")
    test_import("agents", "agents包")
    
    test_import("negotiation.negotiation_manager", "协商管理器模块")
    test_import("negotiation", "negotiation包")
    
    test_import("core.system_coordinator", "系统协调器模块")
    test_import("core", "core包")
    
    test_import("visualization.digital_twin", "数字孪生可视化模块")
    test_import("visualization", "visualization包")

def test_class_definitions():
    print("\n[检查类定义]")
    
    from config.settings import CAMPUS_ZONES
    print(f"[OK] 校园区域配置: {len(CAMPUS_ZONES)} 个区域")
    
    from config.settings import AGENT_CONFIG
    print(f"[OK] 智能体配置: {len(AGENT_CONFIG)} 个智能体")
    
    from config.settings import WEB_CONFIG
    print(f"[OK] Web配置: 端口 {WEB_CONFIG.get('port')}")
    
    from sensors.base_sensor import BaseSensor, SensorReading
    print(f"[OK] BaseSensor 类定义")
    print(f"[OK] SensorReading 数据类定义")
    
    from sensors.sensor_network import SensorNetwork, ZoneSensorData
    print(f"[OK] SensorNetwork 类定义")
    print(f"[OK] ZoneSensorData 数据类定义")
    
    from agents.base_agent import BaseAgent, ZoneState, AgentMessage
    print(f"[OK] BaseAgent 抽象类定义")
    print(f"[OK] ZoneState 数据类定义")
    print(f"[OK] AgentMessage 数据类定义")
    
    from agents.energy_agent import EnergyAgent
    print(f"[OK] EnergyAgent 类定义")
    
    from agents.comfort_agent import ComfortAgent
    print(f"[OK] ComfortAgent 类定义")
    
    from agents.flow_agent import FlowAgent
    print(f"[OK] FlowAgent 类定义")
    
    from negotiation.negotiation_manager import (
        NegotiationManager, 
        NegotiationStatus, 
        NegotiationResult
    )
    print(f"[OK] NegotiationManager 类定义")
    print(f"[OK] NegotiationStatus 枚举定义")
    print(f"[OK] NegotiationResult 数据类定义")
    
    from core.system_coordinator import (
        SystemCoordinator,
        SystemStatus,
        ZoneControlDecision
    )
    print(f"[OK] SystemCoordinator 类定义")
    print(f"[OK] SystemStatus 枚举定义")
    print(f"[OK] ZoneControlDecision 数据类定义")
    
    from visualization.digital_twin import (
        DigitalTwinVisualizer,
        ZoneTwinState,
        ZoneHealthStatus
    )
    print(f"[OK] DigitalTwinVisualizer 类定义")
    print(f"[OK] ZoneTwinState 数据类定义")
    print(f"[OK] ZoneHealthStatus 枚举定义")

def test_campus_zones():
    print("\n[检查校园区域配置]")
    from config.settings import CAMPUS_ZONES
    
    for zone_id, config in CAMPUS_ZONES.items():
        print(f"  - {config['name']} ({zone_id}):")
        print(f"    容量: {config['max_capacity']} 人")
        print(f"    最优温度: {config['optimal_temp']}°C")
        print(f"    最优湿度: {config['optimal_humidity']}%")
        print(f"    基础能耗: {config['base_energy_consumption']} kWh/h")

def test_agent_priorities():
    print("\n[检查智能体优先级配置]")
    from config.settings import AGENT_CONFIG
    
    for agent_id, config in AGENT_CONFIG.items():
        print(f"  - {config['name']}: 优先级 = {config['priority']}")
    
    total_priority = sum(c['priority'] for c in AGENT_CONFIG.values())
    print(f"  总优先级: {total_priority}")

if __name__ == "__main__":
    test_module_structure()
    test_class_definitions()
    test_campus_zones()
    test_agent_priorities()
    
    print("\n" + "=" * 60)
    if errors:
        print(f"验证完成 - 发现 {len(errors)} 个错误")
        for module, error in errors:
            print(f"  - {module}: {error}")
    else:
        print(f"验证完成 - 所有 {len(successes)} 个模块检查通过")
    print("=" * 60)
