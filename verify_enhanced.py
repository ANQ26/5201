"""
增强版系统验证脚本
验证所有新增模块：全局异常处理、数据库、日志、告警、认证、缓存、学习模块、设备控制
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from datetime import datetime

print("=" * 60)
print("校园微气候自适应调节系统 - 增强版验证")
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

def test_module(obj, description, name_override: str = None):
    try:
        name = name_override or (obj.__name__ if hasattr(obj, '__name__') else type(obj).__name__)
        print(f"[OK] {description}")
        successes.append(name)
        return True
    except Exception as e:
        name = name_override or (obj.__name__ if hasattr(obj, '__name__') else type(obj).__name__)
        print(f"[FAIL] {description}: {e}")
        errors.append((name, str(e)))
        return False

print("\n[1/10] 验证核心模块导入...")
test_import("utils.exception_handler", "全局异常处理器模块")
test_import("utils.logger", "日志系统模块")
test_import("utils.cache", "缓存模块")
test_import("utils.database", "数据库模块")
test_import("utils.config_manager", "配置管理模块")
test_import("utils.alert_manager", "告警系统模块")
test_import("utils.auth_manager", "用户认证模块")
test_import("utils.agent_learning", "智能体学习模块")
test_import("utils.device_controller", "设备控制模块")

print("\n[2/10] 验证全局异常处理器...")
try:
    from utils.exception_handler import (
        GlobalExceptionHandler,
        ErrorSeverity,
        ErrorCategory,
        safe_execute
    )
    
    handler = GlobalExceptionHandler()
    test_module(handler, "GlobalExceptionHandler 实例创建")
    
    try:
        raise ValueError("测试异常")
    except Exception as e:
        handler.handle_exception(e, ErrorSeverity.MEDIUM, ErrorCategory.UNKNOWN, "测试")
        print(f"  [OK] 异常处理记录成功")
    
    @safe_execute(default_return="安全返回", severity=ErrorSeverity.LOW)
    def test_func():
        raise RuntimeError("测试安全执行")
    
    result = test_func()
    if result == "安全返回":
        print(f"  [OK] safe_execute 装饰器工作正常")
        successes.append("safe_execute decorator")
    else:
        print(f"  [FAIL] safe_execute 装饰器返回值不正确")
        errors.append(("safe_execute", "返回值不正确"))
    
except Exception as e:
    print(f"  [FAIL] 全局异常处理器验证失败: {e}")
    errors.append(("GlobalExceptionHandler", str(e)))

print("\n[3/10] 验证日志系统...")
try:
    from utils.logger import SystemLogger, LogLevel, system_logger
    
    test_module(system_logger, "SystemLogger 实例")
    
    system_logger.log_system_event("TEST", "测试日志事件", LogLevel.INFO)
    print(f"  [OK] 日志记录成功")
    successes.append("logger_logging")
    
except Exception as e:
    print(f"  [FAIL] 日志系统验证失败: {e}")
    errors.append(("SystemLogger", str(e)))

print("\n[4/10] 验证缓存系统...")
try:
    from utils.cache import (
        SimpleCache,
        zone_status_cache,
        system_status_cache
    )
    
    cache = SimpleCache(default_ttl_seconds=60, max_size=100)
    test_module(cache, "SimpleCache 实例")
    
    cache.set("test_key", "test_value", ttl_seconds=60)
    value = cache.get("test_key")
    if value == "test_value":
        print(f"  [OK] 缓存写入/读取正常")
        successes.append("cache_rw")
    else:
        print(f"  [FAIL] 缓存读取值不正确")
        errors.append(("SimpleCache", "读取值不正确"))
    
    stats = cache.get_stats()
    print(f"  [OK] 缓存统计: {stats}")
    
except Exception as e:
    print(f"  [FAIL] 缓存系统验证失败: {e}")
    errors.append(("SimpleCache", str(e)))

print("\n[5/10] 验证数据库模块...")
try:
    from utils.database import DatabaseManager, db_manager
    
    test_module(db_manager, "DatabaseManager 单例实例")
    
    reading_id = db_manager.insert_sensor_reading(
        zone_id="test_zone",
        sensor_type="temperature",
        value=24.5,
        unit="°C"
    )
    print(f"  [OK] 传感器读数写入成功 (ID: {reading_id})")
    
    decision_id = db_manager.insert_zone_decision(
        zone_id="test_zone",
        target_temperature=24.0,
        target_humidity=50.0,
        energy_estimate=0.8,
        comfort_estimate=0.9
    )
    print(f"  [OK] 决策记录写入成功 (ID: {decision_id})")
    
    readings = db_manager.get_recent_sensor_readings("test_zone", limit=10)
    print(f"  [OK] 历史读数查询成功 ({len(readings)} 条记录)")
    
    successes.extend(["db_insert", "db_query"])
    
except Exception as e:
    print(f"  [FAIL] 数据库模块验证失败: {e}")
    errors.append(("DatabaseManager", str(e)))

print("\n[6/10] 验证配置管理系统...")
try:
    from utils.config_manager import ConfigManager, config_manager
    
    test_module(config_manager, "ConfigManager 单例实例")
    
    campus_zones = config_manager.campus_zones
    print(f"  [OK] 校园区域配置: {len(campus_zones)} 个区域")
    
    agent_config = config_manager.agent_config
    print(f"  [OK] 智能体配置: {len(agent_config)} 个智能体")
    
    test_value = "test_value"
    config_manager.set("test_config.test_key", test_value)
    retrieved = config_manager.get("test_config.test_key")
    if retrieved == test_value:
        print(f"  [OK] 配置动态设置/读取正常")
        successes.append("config_dynamic")
    else:
        print(f"  [WARN] 配置动态读取值: {retrieved}")
    
    all_config = config_manager.get_all_config()
    print(f"  [OK] 完整配置获取成功 (键数: {len(all_config)})")
    
except Exception as e:
    print(f"  [FAIL] 配置管理系统验证失败: {e}")
    errors.append(("ConfigManager", str(e)))

print("\n[7/10] 验证告警系统...")
try:
    from utils.alert_manager import (
        AlertManager,
        AlertType,
        AlertSeverity,
        alert_manager
    )
    
    test_module(alert_manager, "AlertManager 单例实例")
    
    alert = alert_manager.check_temperature(
        zone_id="test_zone",
        current_temp=32.0,
        optimal_temp=24.0
    )
    print(f"  [OK] 温度告警检查完成")
    
    alert = alert_manager.check_occupancy(
        zone_id="test_zone",
        occupancy_rate=0.95
    )
    print(f"  [OK] 人流告警检查完成")
    
    active_alerts = alert_manager.get_active_alerts()
    print(f"  [OK] 活跃告警查询成功 ({len(active_alerts)} 条)")
    
    stats = alert_manager.check_zone_status()
    print(f"  [OK] 告警统计: {stats}")
    
    successes.append("alert_system")
    
except Exception as e:
    print(f"  [FAIL] 告警系统验证失败: {e}")
    errors.append(("AlertManager", str(e)))

print("\n[8/10] 验证用户认证系统...")
try:
    from utils.auth_manager import (
        AuthenticationManager,
        UserRole,
        hash_password,
        verify_password,
        auth_manager
    )
    
    test_module(auth_manager, "AuthenticationManager 单例实例")
    
    test_pwd = "test_password123"
    pwd_hash, salt = hash_password(test_pwd)
    if verify_password(test_pwd, pwd_hash, salt):
        print(f"  [OK] 密码哈希/验证正常")
        successes.append("password_hash")
    else:
        print(f"  [FAIL] 密码验证失败")
        errors.append(("hash_password", "验证失败"))
    
    session = auth_manager.authenticate(
        username="admin",
        password="admin123"
    )
    if session:
        print(f"  [OK] 管理员登录成功")
        successes.append("admin_login")
        
        user = auth_manager.validate_session(session.session_token)
        if user and user.has_permission(UserRole.ADMIN):
            print(f"  [OK] 会话验证/权限检查正常")
            successes.append("session_validate")
        
        auth_manager.logout(session.session_token)
        print(f"  [OK] 登出成功")
    else:
        print(f"  [FAIL] 管理员登录失败")
        errors.append(("auth_login", "登录失败"))
    
    all_users = auth_manager.get_all_users()
    print(f"  [OK] 用户列表查询成功 ({len(all_users)} 个用户)")
    
    active_sessions = auth_manager.get_active_sessions()
    print(f"  [OK] 活跃会话查询成功 ({len(active_sessions)} 个会话)")
    
except Exception as e:
    print(f"  [FAIL] 用户认证系统验证失败: {e}")
    errors.append(("AuthenticationManager", str(e)))

print("\n[9/10] 验证智能体学习模块...")
try:
    from utils.agent_learning import (
        AdaptiveLearner,
        SimplePredictor,
        PredictionType,
        adaptive_learner,
        enhanced_negotiation
    )
    
    test_module(adaptive_learner, "AdaptiveLearner 实例")
    
    for i in range(10):
        adaptive_learner.add_observation(
            zone_id="test_zone",
            observation_type="temperature",
            value=24.0 + i * 0.1
        )
    print(f"  [OK] 学习观察数据添加成功")
    
    prediction = adaptive_learner.predict(
        zone_id="test_zone",
        prediction_type=PredictionType.TEMPERATURE
    )
    print(f"  [OK] 温度预测: {prediction.predicted_value:.2f}°C (置信度: {prediction.confidence*100:.0f}%)")
    
    adaptive_learner.update_reward(
        zone_id="test_zone",
        action="temp_up",
        reward=0.8,
        success=True
    )
    print(f"  [OK] 奖励更新成功")
    
    stats = adaptive_learner.get_statistics("test_zone")
    print(f"  [OK] 学习统计: 成功率 {stats['success_rate']*100:.0f}%")
    
    compromise = enhanced_negotiation.get_adaptive_compromise_factor(
        zone_id="test_zone",
        agent_priorities={"energy": 0.3, "comfort": 0.4, "flow": 0.3}
    )
    print(f"  [OK] 自适应协商因子: {compromise}")
    
    successes.extend(["agent_learning", "prediction"])
    
except Exception as e:
    print(f"  [FAIL] 智能体学习模块验证失败: {e}")
    errors.append(("AdaptiveLearner", str(e)))

print("\n[10/10] 验证设备控制模块...")
try:
    from utils.device_controller import (
        DeviceController,
        DeviceInfo,
        DeviceType,
        DeviceStatus,
        device_controller
    )
    
    test_module(device_controller, "DeviceController 实例")
    
    device_info = DeviceInfo(
        device_id="test_ac_001",
        device_type=DeviceType.AIR_CONDITIONER,
        zone_id="library",
        name="测试空调控制器"
    )
    
    print(f"  [OK] 设备信息创建: {device_info.device_id}")
    
    statuses = device_controller.get_all_device_statuses()
    print(f"  [OK] 设备状态查询成功 ({len(statuses)} 个设备)")
    
    successes.append("device_controller")
    
except Exception as e:
    print(f"  [FAIL] 设备控制模块验证失败: {e}")
    errors.append(("DeviceController", str(e)))

print("\n" + "=" * 60)
print("验证结果汇总")
print("=" * 60)

print(f"\n成功项: {len(successes)} 个")
for s in successes:
    print(f"  [OK] {s}")

if errors:
    print(f"\n失败项: {len(errors)} 个")
    for module, error in errors:
        print(f"  [FAIL] {module}: {error}")
else:
    print(f"\n所有验证通过!")

print("\n" + "=" * 60)
print("系统信息")
print("=" * 60)
print(f"\nPython 版本: {sys.version}")
print(f"工作目录: {os.getcwd()}")
print(f"\n默认账户:")
print(f"  管理员: admin / admin123")
print(f"  操作员: operator / operator123")
print(f"  观察者: viewer / viewer123")
print(f"\n启动命令: python main.py")
print(f"Web界面: http://127.0.0.1:8050")
print("=" * 60)

if errors:
    sys.exit(1)
else:
    sys.exit(0)
