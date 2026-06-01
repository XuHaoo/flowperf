@echo off
REM 代码格式化脚本 (Windows)

echo 🔧 开始格式化代码...
echo.

REM 检查工具是否安装
where isort >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo ❌ isort 未安装，请运行: pip install isort
    exit /b 1
)

where black >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo ❌ black 未安装，请运行: pip install black
    exit /b 1
)

where flake8 >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo ❌ flake8 未安装，请运行: pip install flake8
    exit /b 1
)

echo 1️⃣ 运行 isort 排序 imports...
isort .
echo.

echo 2️⃣ 运行 black 格式化代码...
black .
echo.

echo 3️⃣ 运行 flake8 检查代码风格...
flake8 .
if %ERRORLEVEL% EQU 0 (
    echo.
    echo ✅ 代码格式化完成，无风格问题！
) else (
    echo.
    echo ⚠️  代码格式化完成，但存在风格问题，请查看上方输出
    exit /b 1
)