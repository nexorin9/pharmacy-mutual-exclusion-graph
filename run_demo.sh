#!/bin/bash
# 药房处方互斥知识图谱检测引擎 - Unix 一键运行脚本

echo ""
echo "============================================================"
echo "  药房处方互斥知识图谱检测引擎 - 一键体验"
echo "============================================================"
echo ""

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 检查 Python 是否安装
if ! command -v python3 &> /dev/null; then
    if ! command -v python &> /dev/null; then
        echo "错误: 未找到 Python，请先安装 Python 3.8+"
        echo "下载地址: https://www.python.org/downloads/"
        exit 1
    fi
    PYTHON_CMD="python"
else
    PYTHON_CMD="python3"
fi

# 检查依赖是否已安装
$PYTHON_CMD -c "import rich" &> /dev/null
if [ $? -ne 0 ]; then
    echo "正在安装依赖..."
    pip install -q -r requirements.txt
    echo "依赖安装完成"
fi

# 设置 Python 路径
export PYTHONPATH="$SCRIPT_DIR"

# 运行演示脚本
echo "开始运行检测..."
echo ""
$PYTHON_CMD run_demo.py

if [ $? -ne 0 ]; then
    echo ""
    echo "运行出错，请检查错误信息"
fi

echo ""
read -p "按 Enter 键退出..."