#!/usr/bin/env python3
"""
药房处方互斥知识图谱检测引擎 - 一键运行脚本

功能：生成示例数据 → 运行冲突检测 → 生成HTML报告 → 自动打开报告
"""

import os
import sys
import json
import logging
import webbrowser
import subprocess
import platform
from pathlib import Path

# 设置项目根目录
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
SRC_DIR = PROJECT_ROOT / "src"

# 确保项目根目录在 Python 路径中
sys.path.insert(0, str(PROJECT_ROOT))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def ensure_directories():
    """确保必要的目录存在"""
    DATA_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)
    logger.info(f"数据目录: {DATA_DIR}")
    logger.info(f"输出目录: {OUTPUT_DIR}")


def generate_sample_data():
    """生成示例数据（如果不存在）"""
    sample_orders_path = DATA_DIR / "sample_orders.json"

    if sample_orders_path.exists():
        logger.info(f"示例数据已存在: {sample_orders_path}")
        return sample_orders_path

    logger.info("正在生成示例数据...")

    # 使用 data_adapter 生成示例数据
    try:
        from src.data_adapter import OrderAdapter

        adapter = OrderAdapter()
        orders = adapter.generate_sample_orders(count=100)

        with open(sample_orders_path, 'w', encoding='utf-8') as f:
            json.dump({"orders": orders}, f, ensure_ascii=False, indent=2)

        logger.info(f"示例数据已生成: {sample_orders_path} ({len(orders)} 条医嘱)")
        return sample_orders_path

    except Exception as e:
        logger.error(f"生成示例数据失败: {e}")
        raise


def run_detection(orders_path: Path) -> dict:
    """运行冲突检测"""
    logger.info("正在运行冲突检测...")

    try:
        from src.data_adapter import OrderAdapter
        from src.knowledge_graph import DrugContraindicationGraph
        from src.detection_engine import MutualExclusionDetector
        from src.rule_config_loader import RuleConfigLoader

        # 加载规则
        config_path = PROJECT_ROOT / "config" / "rules.json"
        if not config_path.exists():
            config_path = PROJECT_ROOT / "config" / "default_config.json"

        if config_path.exists():
            rule_loader = RuleConfigLoader(str(config_path))
            rules = rule_loader.load_rules_from_config()
            logger.info(f"已加载 {len(rules)} 条互斥规则")
        else:
            logger.warning("未找到规则配置文件，使用默认规则")
            rules = []

        # 构建知识图谱
        graph = DrugContraindicationGraph()

        # 根据规则类型添加边
        for rule in rules:
            rule_type = rule.get('type')
            drug_code = rule.get('drug_code', '')
            drug_name = rule.get('drug_name', drug_code)

            if rule_type == 'drug_diagnosis':
                graph.add_drug_diagnosis_edge(
                    drug_code,
                    drug_name,
                    rule.get('diagnosis_code', ''),
                    rule.get('diagnosis_name', rule.get('diagnosis_code', '')),
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )
            elif rule_type == 'drug_drug':
                graph.add_drug_drug_edge(
                    rule.get('drug1_code', ''),
                    rule.get('drug1_name', rule.get('drug1_code', '')),
                    rule.get('drug2_code', ''),
                    rule.get('drug2_name', rule.get('drug2_code', '')),
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )
            elif rule_type == 'drug_test':
                graph.add_drug_test_edge(
                    drug_code,
                    drug_name,
                    rule.get('test_code', ''),
                    rule.get('test_name', rule.get('test_code', '')),
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )

        logger.info(f"知识图谱构建完成: {graph.graph.number_of_nodes()} 节点, {graph.graph.number_of_edges()} 边")

        # 加载医嘱数据
        adapter = OrderAdapter()
        orders = adapter.load_orders_from_json(str(orders_path))
        logger.info(f"已加载 {len(orders)} 条医嘱")

        # 执行检测
        detector = MutualExclusionDetector(graph)
        conflicts = detector.detect_all_conflicts(orders)
        summary = detector.get_conflict_summary()

        logger.info(f"检测完成: 发现 {len(conflicts)} 个冲突")
        logger.info(f"汇总: {summary}")

        return {
            "conflicts": conflicts,
            "summary": summary,
            "graph": graph,
            "detector": detector
        }

    except Exception as e:
        logger.error(f"冲突检测失败: {e}")
        raise


def export_html_report(detector, output_path: Path):
    """导出HTML报告"""
    logger.info(f"正在生成HTML报告: {output_path}")

    try:
        from src.html_exporter import HTMLExporter

        exporter = HTMLExporter(template_dir=str(PROJECT_ROOT / "templates"))
        exporter.export_conflict_report(detector, str(output_path))

        logger.info(f"HTML报告已生成: {output_path}")
        return output_path

    except Exception as e:
        logger.error(f"生成HTML报告失败: {e}")
        raise


def export_json_report(result: dict, output_path: Path):
    """导出JSON格式报告"""
    logger.info(f"正在生成JSON报告: {output_path}")

    report = {
        "detection_time": str(Path(__file__).stat().st_mtime),
        "summary": result["summary"],
        "conflicts": result["conflicts"]
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    logger.info(f"JSON报告已生成: {output_path}")
    return output_path


def open_in_browser(file_path: Path):
    """在浏览器中打开文件"""
    logger.info(f"正在打开报告: {file_path}")

    try:
        # 处理Windows路径
        url = str(file_path.resolve())

        if platform.system() == 'Windows':
            # Windows 使用 file:// URL
            url = "file:///" + url.replace('\\', '/')
        else:
            url = "file://" + url

        webbrowser.open(url)
        logger.info("已在浏览器中打开报告")

    except Exception as e:
        logger.warning(f"无法自动打开浏览器: {e}")
        logger.info(f"请手动打开: {file_path}")


def print_summary(result: dict):
    """打印检测汇总"""
    summary = result["summary"]

    print("\n" + "="*60)
    print("  药房处方互斥知识图谱检测 - 检测报告")
    print("="*60)
    print(f"\n  总医嘱数: {summary.get('total_orders', 0)}")
    print(f"  无冲突医嘱: {summary.get('orders_without_conflicts', 0)}")
    print(f"  冲突医嘱数: {summary.get('orders_with_conflicts', 0)}")
    print(f"  冲突总数: {summary.get('total_conflicts', 0)}")
    print(f"\n  冲突类型分布:")
    for ctype, count in summary.get('by_type', {}).items():
        print(f"    {ctype}: {count}")
    print(f"\n  严重程度分布:")
    for severity, count in summary.get('by_severity', {}).items():
        print(f"    {severity}: {count}")
    print("\n" + "="*60 + "\n")


def main():
    """主函数"""
    print("\n" + "="*60)
    print("  药房处方互斥知识图谱检测引擎 - 一键体验")
    print("="*60 + "\n")

    try:
        # 1. 确保目录存在
        ensure_directories()

        # 2. 生成示例数据
        orders_path = generate_sample_data()

        # 3. 运行检测
        result = run_detection(orders_path)

        # 4. 打印汇总
        print_summary(result)

        # 5. 导出HTML报告
        html_report_path = OUTPUT_DIR / "conflict_report.html"
        export_html_report(result["detector"], html_report_path)

        # 6. 导出JSON报告
        json_report_path = OUTPUT_DIR / "conflict_report.json"
        export_json_report(result, json_report_path)

        # 7. 打开HTML报告
        open_in_browser(html_report_path)

        print("\n检测完成！")
        print(f"  HTML报告: {html_report_path}")
        print(f"  JSON报告: {json_report_path}")

    except KeyboardInterrupt:
        print("\n\n用户中断操作")
        sys.exit(0)
    except EOFError:
        # 非交互式环境（如 CI/CD），静默退出
        logger.info("非交互式环境，检测完成")
        sys.exit(0)
    except Exception as e:
        logger.error(f"执行失败: {e}")
        print(f"\n错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()