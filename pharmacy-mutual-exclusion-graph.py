#!/usr/bin/env python3
"""药房处方互象知识图谱检测引擎 - CLI入口脚本

Usage:
    python pharmacy-mutual-exclusion-graph.py --help
    python pharmacy-mutual-exclusion-graph.py detect --input data/sample_orders.json --rules data/drug_contraindication_rules.json
"""

import sys
import os

# 获取项目根目录（入口脚本所在目录）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = SCRIPT_DIR

# 将 src 目录添加到 Python 路径
SRC_PATH = os.path.join(PROJECT_ROOT, 'src')
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)

# 使用 runpy 运行 src.__main__
import runpy
runpy.run_module('src', run_name='__main__', alter_sys=True)