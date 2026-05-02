@echo off
echo ========================================
echo   校园微气候自适应调节系统
echo   Windows 部署脚本
echo ========================================

echo.
echo [1/3] 检查 Python 环境...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)
echo [OK] Python 已找到

echo.
echo [2/3] 创建虚拟环境...
if not exist ".venv" (
    python -m venv .venv
    echo [OK] 虚拟环境已创建
) else (
    echo [OK] 虚拟环境已存在
)

echo.
echo [3/3] 安装依赖包...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo.
echo ========================================
echo   部署完成！
echo ========================================
echo.
echo 使用方法:
echo   1. 激活虚拟环境: .venv\Scripts\activate.bat
echo   2. 验证系统: python verify_enhanced.py
echo   3. 启动系统: python main.py
echo.
echo 默认账户:
echo   管理员: admin / admin123
echo   操作员: operator / operator123
echo   观察者: viewer / viewer123
echo.
echo Web界面地址: http://127.0.0.1:8050
echo.
pause
