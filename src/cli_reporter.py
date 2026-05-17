"""CLI彩色报告输出模块 - 使用Rich库实现彩色CLI报告，支持子命令"""

import argparse
import json
import logging
import sys
import csv
from pathlib import Path
from typing import Dict, List, Any, Optional

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
    from rich import print as rprint
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

from .data_adapter import OrderAdapter
from .knowledge_graph import DrugContraindicationGraph
from .detection_engine import MutualExclusionDetector
from .config_manager import ConfigManager
from .exceptions import (
    PharmacyGraphError,
    DataLoadError,
    GraphBuildError,
    DetectionError,
    ExportError,
    format_error_message
)

logger = logging.getLogger(__name__)


class ConflictReporter:
    """冲突报告生成器"""

    def __init__(self, use_rich: bool = True):
        self.use_rich = use_rich and RICH_AVAILABLE
        if self.use_rich:
            self.console = Console()
        else:
            self.console = None

    def format_severity_badge(self, severity: str) -> str:
        """严重程度徽章"""
        badges = {
            'critical': '[🔴 CRITICAL]',
            'high': '[🟠 HIGH]',
            'medium': '[🟡 MEDIUM]',
            'low': '[🟢 LOW]',
        }
        return badges.get(severity, f'[{severity.upper()}]')

    def format_severity_plain(self, severity: str) -> str:
        """纯文本严重程度徽章"""
        badges = {
            'critical': '[CRITICAL]',
            'high': '[HIGH]',
            'medium': '[MEDIUM]',
            'low': '[LOW]',
        }
        return badges.get(severity, f'[{severity.upper()}]')

    def _get_severity_color(self, severity: str) -> str:
        """获取严重程度对应的颜色"""
        colors = {
            'critical': 'red',
            'high': 'yellow',
            'medium': 'yellow',
            'low': 'green',
        }
        return colors.get(severity, 'white')

    def print_conflict_summary(self, detector: MutualExclusionDetector) -> None:
        """打印冲突汇总表"""
        summary = detector.get_conflict_summary()

        if self.use_rich:
            self._print_conflict_summary_rich(summary)
        else:
            self._print_conflict_summary_plain(summary)

    def _print_conflict_summary_rich(self, summary: Dict[str, Any]) -> None:
        """使用Rich打印冲突汇总"""
        self.console.print("\n[bold cyan]═══ 冲突检测汇总 ═══[/bold cyan]\n")

        # 总览卡片
        total = summary.get('total_conflicts', 0)
        orders = summary.get('orders_with_conflicts', 0)
        self.console.print(f"[bold]总冲突数:[/bold] {total}")
        self.console.print(f"[bold]涉及医嘱数:[/bold] {orders}\n")

        # 分类统计表
        if summary.get('by_type'):
            type_table = Table(title="按冲突类型")
            type_table.add_column("类型", style="cyan")
            type_table.add_column("数量", justify="right", style="magenta")
            for ctype, count in summary['by_type'].items():
                type_table.add_row(ctype, str(count))
            self.console.print(type_table)
            self.console.print()

        if summary.get('by_severity'):
            sev_table = Table(title="按严重程度")
            sev_table.add_column("严重程度", style="cyan")
            sev_table.add_column("数量", justify="right", style="magenta")
            for sev, count in summary['by_severity'].items():
                color = self._get_severity_color(sev)
                sev_table.add_row(f"[{color}]{sev.upper()}[/{color}]", str(count))
            self.console.print(sev_table)
            self.console.print()

        if summary.get('by_department'):
            dept_table = Table(title="按科室")
            dept_table.add_column("科室", style="cyan")
            dept_table.add_column("数量", justify="right", style="magenta")
            for dept, count in list(summary['by_department'].items())[:10]:
                dept_table.add_row(dept, str(count))
            self.console.print(dept_table)

    def _print_conflict_summary_plain(self, summary: Dict[str, Any]) -> None:
        """纯文本打印冲突汇总"""
        print("\n===== 冲突检测汇总 =====\n")
        print(f"总冲突数: {summary.get('total_conflicts', 0)}")
        print(f"涉及医嘱数: {summary.get('orders_with_conflicts', 0)}\n")

        if summary.get('by_type'):
            print("按冲突类型:")
            for ctype, count in summary['by_type'].items():
                print(f"  {ctype}: {count}")

        if summary.get('by_severity'):
            print("\n按严重程度:")
            for sev, count in summary['by_severity'].items():
                print(f"  {sev.upper()}: {count}")

    def print_conflict_detail(self, conflict: Dict[str, Any]) -> None:
        """打印单条冲突详情"""
        if self.use_rich:
            self._print_conflict_detail_rich(conflict)
        else:
            self._print_conflict_detail_plain(conflict)

    def _print_conflict_detail_rich(self, conflict: Dict[str, Any]) -> None:
        """使用Rich打印单条冲突详情"""
        severity = conflict.get('severity', 'medium')
        color = self._get_severity_color(severity)
        badge = self.format_severity_badge(severity)

        panel_content = f"""
[bold]医嘱编号:[/bold] {conflict.get('order_id', '')}
[bold]患者:[/bold] {conflict.get('patient_name', '')} ({conflict.get('patient_id', '')})
[bold]科室:[/bold] {conflict.get('department', '')}
[bold]医生:[/bold] {conflict.get('doctor', '')}
[bold]药品:[/bold] {conflict.get('drug_name', '')} ({conflict.get('drug_code', '')})
[bold]冲突类型:[/bold] {conflict.get('conflict_type', '')}
[bold]严重程度:[/bold] {badge}
[bold]描述:[/bold] {conflict.get('description', '')}
[bold]关联对象:[/bold] {conflict.get('conflicting_code', '')}
"""

        if conflict.get('interaction_type'):
            panel_content += f"[bold]相互作用类型:[/bold] {conflict.get('interaction_type', '')}\n"

        panel = Panel(
            panel_content.strip(),
            title=f"[{color}]{conflict.get('order_id', 'CONFLICT')}[/{color}]",
            border_style=color
        )
        self.console.print(panel)

    def _print_conflict_detail_plain(self, conflict: Dict[str, Any]) -> None:
        """纯文本打印单条冲突详情"""
        print(f"\n--- 冲突详情 ---")
        print(f"医嘱编号: {conflict.get('order_id', '')}")
        print(f"患者: {conflict.get('patient_name', '')} ({conflict.get('patient_id', '')})")
        print(f"科室: {conflict.get('department', '')}")
        print(f"医生: {conflict.get('doctor', '')}")
        print(f"药品: {conflict.get('drug_name', '')} ({conflict.get('drug_code', '')})")
        print(f"冲突类型: {conflict.get('conflict_type', '')}")
        print(f"严重程度: {self.format_severity_plain(conflict.get('severity', 'medium'))}")
        print(f"描述: {conflict.get('description', '')}")
        print(f"关联对象: {conflict.get('conflicting_code', '')}")
        if conflict.get('interaction_type'):
            print(f"相互作用类型: {conflict.get('interaction_type', '')}")

    def print_remediation_guide(self, conflict: Dict[str, Any]) -> None:
        """打印整改建议"""
        if self.use_rich:
            self._print_remediation_guide_rich(conflict)
        else:
            self._print_remediation_guide_plain(conflict)

    def _print_remediation_guide_rich(self, conflict: Dict[str, Any]) -> None:
        """使用Rich打印整改建议"""
        conflict_type = conflict.get('conflict_type', '')
        severity = conflict.get('severity', 'medium')
        drug_name = conflict.get('drug_name', '')
        conflicting_code = conflict.get('conflicting_code', '')

        suggestions = []

        if conflict_type == 'drug_diagnosis':
            suggestions = [
                f"1. 核对患者 [{conflict.get('patient_name', '')}] 的诊断 [{conflicting_code}] 是否正确",
                f"2. 如诊断正确，需评估药品 [{drug_name}] 的使用必要性",
                f"3. 如必须使用，请临床药师会诊并记录原因",
                f"4. 填写《药品-诊断禁忌用药申请表》备案",
            ]
        elif conflict_type == 'drug_drug':
            suggestions = [
                f"1. 核对同时使用的药品 [{drug_name}] 与 [{conflicting_code}]",
                f"2. 评估是否存在用药冲突",
                f"3. 如需联合用药，请临床药师审核",
                f"4. 填写《药品相互作用_override申请》并经主任医师签字",
            ]
        elif conflict_type == 'drug_test':
            suggestions = [
                f"1. 核对患者检验指标 [{conflicting_code}]",
                f"2. 如检验结果异常，需重新评估用药方案",
                f"3. 如必须用药，需先复查相关指标并记录",
                f"4. 填写《检验指标异常用药申请》备案",
            ]
        else:
            suggestions = [
                "1. 请联系信息科或医务处核实冲突详情",
                "2. 必要时请相关科室会诊",
            ]

        if severity == 'critical':
            suggestions.insert(0, "[red bold]⚠ 严重警告：该冲突可能导致严重不良后果，建议立即处理[/red bold]")

        guide_text = "\n".join([f"  {s}" for s in suggestions])
        panel = Panel(
            guide_text,
            title="[bold yellow]整改建议[/bold yellow]",
            border_style="yellow"
        )
        self.console.print(panel)

    def _print_remediation_guide_plain(self, conflict: Dict[str, Any]) -> None:
        """纯文本打印整改建议"""
        conflict_type = conflict.get('conflict_type', '')
        severity = conflict.get('severity', 'medium')
        drug_name = conflict.get('drug_name', '')
        conflicting_code = conflict.get('conflicting_code', '')

        print(f"\n--- 整改建议 ---")

        if severity == 'critical':
            print("[严重警告] 该冲突可能导致严重不良后果，建议立即处理")

        if conflict_type == 'drug_diagnosis':
            print(f"1. 核对患者 {conflict.get('patient_name', '')} 的诊断 [{conflicting_code}] 是否正确")
            print(f"2. 如诊断正确，需评估药品 [{drug_name}] 的使用必要性")
            print(f"3. 如必须使用，请临床药师会诊并记录原因")
            print(f"4. 填写《药品-诊断禁忌用药申请表》备案")
        elif conflict_type == 'drug_drug':
            print(f"1. 核对同时使用的药品 [{drug_name}] 与 [{conflicting_code}]")
            print(f"2. 评估是否存在用药冲突")
            print(f"3. 如需联合用药，请临床药师审核")
            print(f"4. 填写《药品相互作用_override申请》并经主任医师签字")
        elif conflict_type == 'drug_test':
            print(f"1. 核对患者检验指标 [{conflicting_code}]")
            print(f"2. 如检验结果异常，需重新评估用药方案")
            print(f"3. 如必须用药，需先复查相关指标并记录")
            print(f"4. 填写《检验指标异常用药申请》备案")

    def run(self) -> int:
        """CLI主入口"""
        # 创建主解析器
        parser = argparse.ArgumentParser(
            description='药房处方互斥知识图谱检测引擎',
            formatter_class=argparse.RawDescriptionHelpFormatter
        )

        # 全局参数
        parser.add_argument(
            '--quiet', '-q',
            action='store_true',
            help='静默模式，只输出结果'
        )
        parser.add_argument(
            '--verbose', '-v',
            action='store_true',
            help='详细输出'
        )
        parser.add_argument(
            '--format', '-f',
            choices=['table', 'json', 'yaml'],
            default='table',
            help='输出格式 (默认: table)'
        )
        parser.add_argument(
            '--config', '-c',
            help='配置文件路径'
        )
        parser.add_argument(
            '--theme',
            choices=['dark', 'light', 'auto'],
            default='auto',
            help='颜色主题 (默认: auto)'
        )
        parser.add_argument(
            '--interactive',
            action='store_true',
            help='交互式查询模式'
        )

        # 添加子命令
        subparsers = parser.add_subparsers(dest='command', help='子命令')

        # detect 子命令
        detect_parser = subparsers.add_parser('detect', help='检测医嘱冲突')
        detect_parser.add_argument(
            '--input', '-i',
            default='data/sample_orders.json',
            help='医嘱数据文件路径 (默认: data/sample_orders.json)'
        )
        detect_parser.add_argument(
            '--rules', '-r',
            default='data/drug_contraindication_rules.json',
            help='禁忌规则文件路径 (默认: data/drug_contraindication_rules.json)'
        )
        detect_parser.add_argument(
            '--output', '-o',
            help='输出文件路径'
        )
        detect_parser.add_argument(
            '--show-guide',
            action='store_true',
            help='显示整改建议'
        )

        # stats 子命令
        stats_parser = subparsers.add_parser('stats', help='显示冲突统计')
        stats_parser.add_argument(
            '--input', '-i',
            default='data/sample_orders.json',
            help='医嘱数据文件路径'
        )
        stats_parser.add_argument(
            '--rules', '-r',
            default='data/drug_contraindication_rules.json',
            help='禁忌规则文件路径'
        )
        stats_parser.add_argument(
            '--by-department',
            action='store_true',
            help='按科室统计'
        )
        stats_parser.add_argument(
            '--by-drug',
            action='store_true',
            help='按药品统计'
        )

        # export 子命令
        export_parser = subparsers.add_parser('export', help='导出报告')
        export_parser.add_argument(
            '--input', '-i',
            default='data/sample_orders.json',
            help='医嘱数据文件路径'
        )
        export_parser.add_argument(
            '--rules', '-r',
            default='data/drug_contraindication_rules.json',
            help='禁忌规则文件路径'
        )
        export_parser.add_argument(
            '--format', '-f',
            choices=['html', 'json', 'csv'],
            default='html',
            help='导出格式 (默认: html)'
        )
        export_parser.add_argument(
            '--output', '-o',
            required=True,
            help='输出文件路径'
        )

        # graph 子命令
        graph_parser = subparsers.add_parser('graph', help='图谱统计信息')
        graph_parser.add_argument(
            '--rules', '-r',
            default='data/drug_contraindication_rules.json',
            help='禁忌规则文件路径'
        )
        graph_parser.add_argument(
            '--detail',
            action='store_true',
            help='显示详细信息'
        )

        args = parser.parse_args()

        # 加载配置（如果提供）
        config = None
        if args.config:
            try:
                config_manager = ConfigManager()
                config = config_manager.load_config(args.config)
            except Exception as e:
                print(f"警告: 无法加载配置文件 - {e}", file=sys.stderr)

        # 处理交互式模式
        if args.interactive:
            return self._cmd_interactive(args, config)

        # 处理子命令
        if args.command == 'detect' or args.command is None:
            return self._cmd_detect(args, config)
        elif args.command == 'stats':
            return self._cmd_stats(args, config)
        elif args.command == 'export':
            return self._cmd_export(args, config)
        elif args.command == 'graph':
            return self._cmd_graph(args, config)
        else:
            # 无子命令时执行默认检测
            return self._cmd_detect(args, config)

    def _cmd_detect(self, args, config=None) -> int:
        """执行检测命令"""
        try:
            # 加载数据
            adapter = OrderAdapter()
            if args.input.endswith('.json'):
                orders = adapter.load_orders_from_json(args.input)
            elif args.input.endswith('.csv'):
                orders = adapter.load_orders_from_csv(args.input)
            else:
                orders = adapter.generate_sample_orders(50)

            # 加载图谱
            graph = DrugContraindicationGraph()
            graph.load_rules_from_json(args.rules)

            # 检测冲突
            detector = MutualExclusionDetector(graph)
            conflicts = detector.detect_all_conflicts(orders)

            # 输出结果
            if args.format == 'json':
                output = {
                    'summary': detector.get_conflict_summary(),
                    'conflicts': conflicts
                }
                if args.output:
                    with open(args.output, 'w', encoding='utf-8') as f:
                        json.dump(output, f, ensure_ascii=False, indent=2)
                    print(f"结果已保存到: {args.output}")
                else:
                    print(json.dumps(output, ensure_ascii=False, indent=2))
            else:
                summary = detector.get_conflict_summary()
                self._print_conflict_summary_rich(summary) if self.use_rich else self._print_conflict_summary_plain(summary)

                print(f"\n检测到 {len(conflicts)} 条冲突")
                for conflict in conflicts[:20]:
                    self.print_conflict_detail(conflict)
                    if args.show_guide:
                        self.print_remediation_guide(conflict)
                if len(conflicts) > 20:
                    print(f"\n... 还有 {len(conflicts) - 20} 条冲突未显示")

            return 0

        except PharmacyGraphError as e:
            print(format_error_message(e), file=sys.stderr)
            return 1
        except Exception as e:
            print(f"[ERR_UNKNOWN] 发生意外错误: {e}", file=sys.stderr)
            return 1

    def _cmd_stats(self, args, config=None) -> int:
        """执行统计命令"""
        try:
            # 加载数据
            adapter = OrderAdapter()
            if args.input.endswith('.json'):
                orders = adapter.load_orders_from_json(args.input)
            else:
                orders = adapter.load_orders_from_csv(args.input)

            # 加载图谱
            graph = DrugContraindicationGraph()
            graph.load_rules_from_json(args.rules)

            # 检测冲突
            detector = MutualExclusionDetector(graph)
            conflicts = detector.detect_all_conflicts(orders)
            summary = detector.get_conflict_summary()

            # 输出统计
            if self.use_rich:
                self.console.print("\n[bold cyan]═══ 冲突统计 ═══[/bold cyan]\n")
                self.console.print(f"[bold]总冲突数:[/bold] {summary['total_conflicts']}")
                self.console.print(f"[bold]涉及医嘱数:[/bold] {summary['orders_with_conflicts']}\n")

                if summary.get('by_type'):
                    type_table = Table(title="按冲突类型")
                    type_table.add_column("类型", style="cyan")
                    type_table.add_column("数量", justify="right", style="magenta")
                    for ctype, count in summary['by_type'].items():
                        type_table.add_row(ctype, str(count))
                    self.console.print(type_table)

                if summary.get('by_severity'):
                    sev_table = Table(title="按严重程度")
                    sev_table.add_column("严重程度", style="cyan")
                    sev_table.add_column("数量", justify="right", style="magenta")
                    for sev, count in summary['by_severity'].items():
                        sev_table.add_row(sev.upper(), str(count))
                    self.console.print(sev_table)

                if args.by_department and summary.get('by_department'):
                    dept_table = Table(title="按科室")
                    dept_table.add_column("科室", style="cyan")
                    dept_table.add_column("数量", justify="right", style="magenta")
                    for dept, count in sorted(summary['by_department'].items(), key=lambda x: -x[1]):
                        dept_table.add_row(dept, str(count))
                    self.console.print(dept_table)

                if args.by_drug and summary.get('by_drug'):
                    drug_table = Table(title="按药品")
                    drug_table.add_column("药品编码", style="cyan")
                    drug_table.add_column("数量", justify="right", style="magenta")
                    for drug, count in sorted(summary['by_drug'].items(), key=lambda x: -x[1]):
                        drug_table.add_row(drug, str(count))
                    self.console.print(drug_table)
            else:
                print("\n===== 冲突统计 =====\n")
                print(f"总冲突数: {summary['total_conflicts']}")
                print(f"涉及医嘱数: {summary['orders_with_conflicts']}\n")

                print("按冲突类型:")
                for ctype, count in summary.get('by_type', {}).items():
                    print(f"  {ctype}: {count}")

                print("\n按严重程度:")
                for sev, count in summary.get('by_severity', {}).items():
                    print(f"  {sev.upper()}: {count}")

            return 0

        except PharmacyGraphError as e:
            print(format_error_message(e), file=sys.stderr)
            return 1
        except Exception as e:
            print(f"[ERR_UNKNOWN] 发生意外错误: {e}", file=sys.stderr)
            return 1

    def _cmd_export(self, args, config=None) -> int:
        """执行导出命令"""
        try:
            # 加载数据
            adapter = OrderAdapter()
            if args.input.endswith('.json'):
                orders = adapter.load_orders_from_json(args.input)
            else:
                orders = adapter.load_orders_from_csv(args.input)

            # 加载图谱
            graph = DrugContraindicationGraph()
            graph.load_rules_from_json(args.rules)

            # 检测冲突
            detector = MutualExclusionDetector(graph)
            conflicts = detector.detect_all_conflicts(orders)

            # 导出
            if args.format == 'html':
                from .html_exporter import HTMLExporter
                exporter = HTMLExporter()
                exporter.export_conflict_report(detector, args.output)
            elif args.format == 'json':
                output = {
                    'summary': detector.get_conflict_summary(),
                    'conflicts': conflicts
                }
                with open(args.output, 'w', encoding='utf-8') as f:
                    json.dump(output, f, ensure_ascii=False, indent=2)
            elif args.format == 'csv':
                with open(args.output, 'w', encoding='utf-8', newline='') as f:
                    if conflicts:
                        writer = csv.DictWriter(f, fieldnames=conflicts[0].keys())
                        writer.writeheader()
                        writer.writerows(conflicts)

            print(f"报告已导出到: {args.output}")
            return 0

        except PharmacyGraphError as e:
            print(format_error_message(e), file=sys.stderr)
            return 1
        except Exception as e:
            print(f"[ERR_UNKNOWN] 发生意外错误: {e}", file=sys.stderr)
            return 1

    def _cmd_interactive(self, args, config=None) -> int:
        """执行交互式查询模式"""
        if not self.use_rich:
            print("交互式模式需要 Rich 库支持", file=sys.stderr)
            return 1

        try:
            from rich.prompt import Prompt, Confirm
            from rich.progress import Progress, SpinnerColumn, TextColumn

            self.console.print("\n[bold cyan]═══ 药房互斥知识图谱 - 交互式查询 ═══[/bold cyan]\n")
            self.console.print("[dim]输入 exit 或 quit 退出交互模式[/dim]\n")

            # 预加载图谱
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task_description}"),
                console=self.console
            ) as progress:
                task = progress.add_task("加载图谱...", total=None)
                graph = DrugContraindicationGraph()
                graph.load_rules_from_json(args.rules)
                detector = MutualExclusionDetector(graph)
                progress.update(task, completed=True)

            while True:
                try:
                    choice = Prompt.ask(
                        "\n[bold yellow]请选择操作[/bold yellow]",
                        choices=[
                            '1', '2', '3', '4', '5', 'exit', 'quit'
                        ],
                        default='1'
                    )

                    if choice in ('exit', 'quit'):
                        self.console.print("[green]再见![/green]")
                        break

                    if choice == '1':
                        # 查询药品冲突
                        drug_code = Prompt.ask("[cyan]请输入药品编码[/cyan]")
                        details = graph.get_contraindication_details(drug_code)
                        order_adapter = OrderAdapter()
                        if details['diagnosis_conflicts'] or details['drug_conflicts'] or details['test_conflicts']:
                            self.console.print(f"\n[bold]药品 {drug_code} 的禁忌信息:[/bold]")
                            if details['diagnosis_conflicts']:
                                self.console.print("\n[yellow]诊断禁忌:[/yellow]")
                                for c in details['diagnosis_conflicts']:
                                    self.console.print(f"  - {c['diagnosis_code']}: {c['description']}")
                            if details['drug_conflicts']:
                                self.console.print("\n[yellow]药品互斥:[/yellow]")
                                for c in details['drug_conflicts']:
                                    self.console.print(f"  - {c['conflicting_drug_code']}: {c['description']}")
                            if details['test_conflicts']:
                                self.console.print("\n[yellow]检验禁忌:[/yellow]")
                                for c in details['test_conflicts']:
                                    self.console.print(f"  - {c['test_code']}: {c['description']}")
                        else:
                            self.console.print(f"[green]未找到药品 {drug_code} 的禁忌信息[/green]")

                    elif choice == '2':
                        # 图谱统计
                        stats = graph.get_graph_stats()
                        stats_table = Table()
                        stats_table.add_column("指标", style="cyan")
                        stats_table.add_column("值", justify="right", style="magenta")
                        stats_table.add_row("药品节点数", str(stats['drug_nodes']))
                        stats_table.add_row("诊断节点数", str(stats['diagnosis_nodes']))
                        stats_table.add_row("总边数", str(stats['total_edges']))
                        self.console.print(stats_table)

                    elif choice == '3':
                        # 检测医嘱
                        order_id = Prompt.ask("[cyan]请输入医嘱编号[/cyan]")
                        orders = [o for o in adapter.load_orders_from_json(args.input) if o.get('order_id') == order_id]
                        if orders:
                            conflicts = detector.detect_order_conflicts(orders[0])
                            if conflicts:
                                self.console.print(f"[red]发现 {len(conflicts)} 个冲突:[/red]")
                                for c in conflicts:
                                    self.console.print(f"  - [{c['severity']}] {c['description']}")
                            else:
                                self.console.print("[green]未发现冲突[/green]")
                        else:
                            self.console.print(f"[yellow]未找到医嘱 {order_id}[/yellow]")

                    elif choice == '4':
                        # 列出高危药品
                        stats = graph.get_graph_stats()
                        self.console.print(f"\n[bold]图谱包含 {stats['drug_nodes']} 个药品节点[/bold]")
                        self.console.print("[dim]详细列表功能开发中...[/dim]")

                    elif choice == '5':
                        # 帮助
                        self.console.print("""
[bold cyan]操作菜单:[/bold cyan]
1. 查询药品禁忌信息
2. 图谱统计信息
3. 检测特定医嘱
4. 列出高危药品
5. 显示帮助
exit/quit 退出程序
""")

                except KeyboardInterrupt:
                    self.console.print("\n[green]再见![/green]")
                    break

            return 0

        except Exception as e:
            print(f"[ERR_UNKNOWN] 交互模式错误: {e}", file=sys.stderr)
            return 1

    def _cmd_graph(self, args, config=None) -> int:
        """执行图谱统计命令"""
        try:
            # 加载图谱
            graph = DrugContraindicationGraph()
            graph.load_rules_from_json(args.rules)
            stats = graph.get_graph_stats()

            if self.use_rich:
                self.console.print("\n[bold cyan]═══ 图谱统计 ═══[/bold cyan]\n")
                stats_table = Table()
                stats_table.add_column("指标", style="cyan")
                stats_table.add_column("值", justify="right", style="magenta")
                stats_table.add_row("药品节点数", str(stats['drug_nodes']))
                stats_table.add_row("诊断节点数", str(stats['diagnosis_nodes']))
                stats_table.add_row("检验节点数", str(stats['test_nodes']))
                stats_table.add_row("药品-诊断边数", str(stats['drug_diagnosis_edges']))
                stats_table.add_row("药品-药品边数", str(stats['drug_drug_edges']))
                stats_table.add_row("药品-检验边数", str(stats['drug_test_edges']))
                stats_table.add_row("总边数", str(stats['total_edges']))
                self.console.print(stats_table)

                if args.detail:
                    self.console.print("\n[bold]详细信息:[/bold]")
                    self.console.print(f"  图类型: 有向图 (DiGraph)")
                    self.console.print(f"  总节点数: {stats['drug_nodes'] + stats['diagnosis_nodes'] + stats['test_nodes']}")
            else:
                print("\n===== 图谱统计 =====\n")
                print(f"药品节点数: {stats['drug_nodes']}")
                print(f"诊断节点数: {stats['diagnosis_nodes']}")
                print(f"检验节点数: {stats['test_nodes']}")
                print(f"药品-诊断边数: {stats['drug_diagnosis_edges']}")
                print(f"药品-药品边数: {stats['drug_drug_edges']}")
                print(f"药品-检验边数: {stats['drug_test_edges']}")
                print(f"总边数: {stats['total_edges']}")

            return 0

        except PharmacyGraphError as e:
            print(format_error_message(e), file=sys.stderr)
            return 1
        except Exception as e:
            print(f"[ERR_UNKNOWN] 发生意外错误: {e}", file=sys.stderr)
            return 1


def main() -> int:
    """主入口"""
    reporter = ConflictReporter()
    return reporter.run()


if __name__ == '__main__':
    sys.exit(main())