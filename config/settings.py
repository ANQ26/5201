"""
系统配置文件
"""
import os

# 基础配置
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 校园区域配置
CAMPUS_ZONES = {
    "library": {
        "name": "图书馆",
        "max_capacity": 500,
        "optimal_temp": 24.0,
        "optimal_humidity": 50.0,
        "base_energy_consumption": 100.0
    },
    "classroom_a": {
        "name": "教学楼A区",
        "max_capacity": 300,
        "optimal_temp": 25.0,
        "optimal_humidity": 45.0,
        "base_energy_consumption": 80.0
    },
    "classroom_b": {
        "name": "教学楼B区",
        "max_capacity": 250,
        "optimal_temp": 25.0,
        "optimal_humidity": 45.0,
        "base_energy_consumption": 75.0
    },
    "dormitory": {
        "name": "学生宿舍",
        "max_capacity": 1000,
        "optimal_temp": 26.0,
        "optimal_humidity": 55.0,
        "base_energy_consumption": 120.0
    },
    "cafeteria": {
        "name": "食堂",
        "max_capacity": 800,
        "optimal_temp": 23.0,
        "optimal_humidity": 50.0,
        "base_energy_consumption": 150.0
    },
    "gymnasium": {
        "name": "体育馆",
        "max_capacity": 600,
        "optimal_temp": 22.0,
        "optimal_humidity": 40.0,
        "base_energy_consumption": 200.0
    }
}

# 智能体配置
AGENT_CONFIG = {
    "energy_agent": {
        "name": "节能Agent",
        "priority": 0.3,
        "target_energy_reduction": 0.15,
        "max_temp_increase": 3.0,
        "min_temp_decrease": 1.0
    },
    "comfort_agent": {
        "name": "舒适度Agent",
        "priority": 0.4,
        "temp_tolerance": 2.0,
        "humidity_tolerance": 10.0,
        "min_comfort_score": 0.7
    },
    "flow_agent": {
        "name": "人流调度Agent",
        "priority": 0.3,
        "max_occupancy_rate": 0.85,
        "flow_adjustment_threshold": 0.6
    }
}

# 传感器配置
SENSOR_CONFIG = {
    "update_interval": 5.0,  # 秒
    "temp_range": (18.0, 35.0),
    "humidity_range": (20.0, 80.0),
    "noise_level": 0.5  # 传感器读数噪声
}

# 协商机制配置
NEGOTIATION_CONFIG = {
    "max_rounds": 10,
    "convergence_threshold": 0.05,
    "compromise_factor": 0.5,
    "time_weight": 0.1  # 时间压力权重
}

# Web界面配置
WEB_CONFIG = {
    "host": "127.0.0.1",
    "port": 8050,
    "refresh_interval": 2000,  # 毫秒
    "debug": True
}

# 数据存储配置
DATA_CONFIG = {
    "history_buffer_size": 1000,
    "data_directory": os.path.join(BASE_DIR, "data"),
    "log_directory": os.path.join(BASE_DIR, "logs")
}

# 确保数据目录存在
os.makedirs(DATA_CONFIG["data_directory"], exist_ok=True)
os.makedirs(DATA_CONFIG["log_directory"], exist_ok=True)
