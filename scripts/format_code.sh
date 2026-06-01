#!/bin/bash
# 代码格式化脚本

echo "🔧 开始格式化代码..."
echo ""

# 检查工具是否安装
check_tool() {
    if ! command -v $1 &> /dev/null; then
        echo "❌ $1 未安装，请运行: pip install $1"
        exit 1
    fi
}

check_tool isort
check_tool black
check_tool flake8

echo "1️⃣ 运行 isort 排序 imports..."
isort .
echo ""

echo "2️⃣ 运行 black 格式化代码..."
black .
echo ""

echo "3️⃣ 运行 flake8 检查代码风格..."
flake8 .
FLAKE8_EXIT=$?
echo ""

if [ $FLAKE8_EXIT -eq 0 ]; then
    echo "✅ 代码格式化完成，无风格问题！"
else
    echo "⚠️  代码格式化完成，但存在风格问题，请查看上方输出"
    exit 1
fi