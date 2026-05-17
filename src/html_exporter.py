"""HTML可视化整改清单导出器"""

import logging
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from .exceptions import ExportError

logger = logging.getLogger(__name__)


class HTMLExporter:
    """HTML整改清单导出器"""

    def __init__(self, template_dir: str = 'templates'):
        self.template_dir = template_dir
        self.template_path = os.path.join(template_dir, 'conflict_report.html')

    def export_conflict_report(
        self,
        detector,  # MutualExclusionDetector
        output_path: str
    ) -> None:
        """导出冲突报告到HTML文件"""
        conflicts = detector.conflicts
        summary = detector.get_conflict_summary()

        try:
            html_content = self._generate_html(conflicts, summary)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            logger.info(f"HTML报告已导出到: {output_path}")
        except Exception as e:
            raise ExportError(
                message=f"导出HTML报告失败: {str(e)}",
                output_path=output_path,
                format='html'
            )

    def generate_printable_report(
        self,
        conflicts: List[Dict[str, Any]],
        output_path: str
    ) -> None:
        """生成可打印的HTML报告"""
        try:
            summary = self._compute_summary(conflicts)
            html_content = self._generate_html(conflicts, summary)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            logger.info(f"可打印报告已导出到: {output_path}")
        except ExportError:
            raise
        except Exception as e:
            raise ExportError(
                message=f"生成可打印报告失败: {str(e)}",
                output_path=output_path,
                format='html'
            )

    def _compute_summary(self, conflicts: List[Dict[str, Any]]) -> Dict[str, Any]:
        """计算冲突汇总统计"""
        if not conflicts:
            return {
                'total_conflicts': 0,
                'orders_with_conflicts': 0,
                'by_type': {},
                'by_severity': {},
                'by_department': {},
                'by_drug': {},
            }

        by_type: Dict[str, int] = {}
        by_severity: Dict[str, int] = {}
        by_department: Dict[str, int] = {}
        by_drug: Dict[str, int] = {}

        for conflict in conflicts:
            conflict_type = conflict.get('conflict_type', 'unknown')
            severity = conflict.get('severity', 'medium')
            department = conflict.get('department', '未知')
            drug_name = conflict.get('drug_name', conflict.get('drug_code', ''))

            by_type[conflict_type] = by_type.get(conflict_type, 0) + 1
            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_department[department] = by_department.get(department, 0) + 1
            by_drug[drug_name] = by_drug.get(drug_name, 0) + 1

        order_ids = set(c.get('order_id', '') for c in conflicts)
        return {
            'total_conflicts': len(conflicts),
            'orders_with_conflicts': len(order_ids),
            'by_type': by_type,
            'by_severity': by_severity,
            'by_department': by_department,
            'by_drug': by_drug,
        }

    def _generate_html(
        self,
        conflicts: List[Dict[str, Any]],
        summary: Dict[str, Any]
    ) -> str:
        """生成完整的HTML报告"""
        severity_colors = {
            'critical': '#d32f2f',
            'high': '#f57c00',
            'medium': '#1976d2',
            'low': '#388e3c',
        }

        severity_zh = {
            'critical': '严重',
            'high': '高危',
            'medium': '中危',
            'low': '低危',
        }

        conflict_type_zh = {
            'drug_diagnosis': '药品-诊断互斥',
            'drug_drug': '药品-药品互斥',
            'drug_test': '药品-检验互斥',
        }

        # 准备图表数据
        chart_data = self._generate_chart_data(conflicts, summary, conflict_type_zh)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>药房互斥检测报告 - {datetime.now().strftime('%Y-%m-%d %H:%M')}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: "Microsoft YaHei", "Segoe UI", Arial, sans-serif; padding: 20px; background: #f5f5f5; }}
        .container {{ max-width: 1400px; margin: 0 auto; }}
        h1 {{ color: #333; margin-bottom: 20px; padding-bottom: 10px; border-bottom: 3px solid #1976d2; }}
        .summary-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 30px; }}
        .summary-card {{ background: white; border-radius: 8px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        .summary-card h3 {{ color: #666; font-size: 14px; margin-bottom: 8px; }}
        .summary-card .value {{ font-size: 32px; font-weight: bold; color: #1976d2; }}
        .summary-card .value.alert {{ color: #d32f2f; }}
        h2 {{ color: #333; margin: 30px 0 15px; padding-bottom: 8px; border-bottom: 1px solid #ddd; }}
        .chart-container {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 20px; margin-bottom: 30px; }}
        .chart-card {{ background: white; border-radius: 8px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        .chart-card h3 {{ color: #333; margin-bottom: 15px; font-size: 16px; }}
        .chart-wrapper {{ position: relative; height: 300px; }}
        .drilldown-section {{ background: white; border-radius: 8px; padding: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); margin-bottom: 20px; }}
        .drilldown-tabs {{ display: flex; gap: 10px; margin-bottom: 15px; }}
        .drilldown-tab {{ padding: 8px 16px; background: #e0e0e0; border: none; border-radius: 4px; cursor: pointer; }}
        .drilldown-tab.active {{ background: #1976d2; color: white; }}
        .drilldown-content {{ display: none; }}
        .drilldown-content.active {{ display: block; }}
        table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
        th {{ background: #1976d2; color: white; padding: 12px 10px; text-align: left; font-weight: 500; }}
        td {{ padding: 12px 10px; border-bottom: 1px solid #eee; }}
        tr:hover {{ background: #f8f9fa; }}
        .severity-badge {{ display: inline-block; padding: 4px 8px; border-radius: 4px; color: white; font-size: 12px; font-weight: 500; }}
        .remediation-box {{ background: #fff3cd; border: 1px solid #ffc107; border-radius: 4px; padding: 10px; margin-top: 8px; font-size: 13px; }}
        .remediation-box strong {{ color: #856404; }}
        .footer {{ margin-top: 30px; text-align: center; color: #666; font-size: 12px; }}
        @media print {{ body {{ background: white; padding: 0; }} .summary-card {{ box-shadow: none; border: 1px solid #ddd; }} }}
    </style>
</head>
<body>
    <div class="container">
        <h1>药房处方互斥检测报告</h1>

        <div class="summary-grid">
            <div class="summary-card">
                <h3>总冲突数</h3>
                <div class="value {'alert' if summary['total_conflicts'] > 0 else ''}">{summary['total_conflicts']}</div>
            </div>
            <div class="summary-card">
                <h3>涉及医嘱数</h3>
                <div class="value">{summary['orders_with_conflicts']}</div>
            </div>
            <div class="summary-card">
                <h3>严重冲突</h3>
                <div class="value {'alert' if summary['by_severity'].get('critical', 0) > 0 else ''}">{summary['by_severity'].get('critical', 0)}</div>
            </div>
            <div class="summary-card">
                <h3>高危冲突</h3>
                <div class="value {'alert' if summary['by_severity'].get('high', 0) > 0 else ''}">{summary['by_severity'].get('high', 0)}</div>
            </div>
        </div>

        <h2>可视化分析</h2>
        <div class="chart-container">
            <div class="chart-card">
                <h3>冲突类型分布</h3>
                <div class="chart-wrapper">
                    <canvas id="typeChart"></canvas>
                </div>
            </div>
            <div class="chart-card">
                <h3>严重程度分布</h3>
                <div class="chart-wrapper">
                    <canvas id="severityChart"></canvas>
                </div>
            </div>
        </div>

        <div class="drilldown-section">
            <h2>维度钻取分析</h2>
            <div class="drilldown-tabs">
                <button class="drilldown-tab active" onclick="showDrilldown('department')">按科室</button>
                <button class="drilldown-tab" onclick="showDrilldown('drug')">按药品</button>
            </div>
            <div id="department-drilldown" class="drilldown-content active">
                <h3>科室维度冲突统计</h3>
                <div class="chart-wrapper" style="height: 250px;">
                    <canvas id="deptChart"></canvas>
                </div>
            </div>
            <div id="drug-drilldown" class="drilldown-content">
                <h3>药品维度冲突统计（前10）</h3>
                <div class="chart-wrapper" style="height: 250px;">
                    <canvas id="drugChart"></canvas>
                </div>
            </div>
        </div>

        <script>
            // 图表数据
            const chartData = {chart_data};

            // 初始化图表
            const typeCtx = document.getElementById('typeChart').getContext('2d');
            new Chart(typeCtx, {{
                type: 'bar',
                data: {{
                    labels: chartData.type_labels,
                    datasets: [{{
                        label: '冲突数量',
                        data: chartData.type_values,
                        backgroundColor: ['#1976d2', '#f57c00', '#388e3c'],
                        borderRadius: 4
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{ display: false }}
                    }},
                    scales: {{
                        y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }}
                    }}
                }}
            }});

            const severityCtx = document.getElementById('severityChart').getContext('2d');
            new Chart(severityCtx, {{
                type: 'pie',
                data: {{
                    labels: chartData.severity_labels,
                    datasets: [{{
                        data: chartData.severity_values,
                        backgroundColor: ['#d32f2f', '#f57c00', '#1976d2', '#388e3c']
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{
                        legend: {{ position: 'bottom' }}
                    }}
                }}
            }});

            const deptCtx = document.getElementById('deptChart').getContext('2d');
            new Chart(deptCtx, {{
                type: 'bar',
                data: {{
                    labels: chartData.dept_labels,
                    datasets: [{{
                        label: '冲突数量',
                        data: chartData.dept_values,
                        backgroundColor: '#1976d2',
                        borderRadius: 4
                    }}]
                }},
                options: {{
                    indexAxis: 'y',
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{ legend: {{ display: false }} }},
                    scales: {{ x: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }} }}
                }}
            }});

            const drugCtx = document.getElementById('drugChart').getContext('2d');
            new Chart(drugCtx, {{
                type: 'bar',
                data: {{
                    labels: chartData.drug_labels,
                    datasets: [{{
                        label: '冲突数量',
                        data: chartData.drug_values,
                        backgroundColor: '#f57c00',
                        borderRadius: 4
                    }}]
                }},
                options: {{
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {{ legend: {{ display: false }} }},
                    scales: {{ y: {{ beginAtZero: true, ticks: {{ stepSize: 1 }} }} }}
                }}
            }});

            // 钻取切换
            function showDrilldown(tab) {{
                document.querySelectorAll('.drilldown-tab').forEach(t => t.classList.remove('active'));
                document.querySelectorAll('.drilldown-content').forEach(c => c.classList.remove('active'));
                event.target.classList.add('active');
                document.getElementById(tab + '-drilldown').classList.add('active');
            }}
        </script>

        <h2>冲突类型分布（表格）</h2>
        <table>
            <thead>
                <tr>
                    <th>冲突类型</th>
                    <th>数量</th>
                </tr>
            </thead>
            <tbody>
                {"".join(f"<tr><td>{conflict_type_zh.get(ct, ct)}</td><td>{cnt}</td></tr>" for ct, cnt in summary['by_type'].items())}
            </tbody>
        </table>

        <h2>科室分布</h2>
        <table>
            <thead>
                <tr>
                    <th>科室</th>
                    <th>冲突数量</th>
                </tr>
            </thead>
            <tbody>
                {"".join(f"<tr><td>{dept}</td><td>{cnt}</td></tr>" for dept, cnt in sorted(summary['by_department'].items(), key=lambda x: -x[1]))}
            </tbody>
        </table>

        <h2>冲突明细</h2>
        <table>
            <thead>
                <tr>
                    <th>严重度</th>
                    <th>冲突类型</th>
                    <th>患者</th>
                    <th>药品</th>
                    <th>冲突对象</th>
                    <th>科室</th>
                    <th>时间</th>
                    <th>描述</th>
                </tr>
            </thead>
            <tbody>
                {"".join(self._render_conflict_row(c, severity_colors, severity_zh, conflict_type_zh) for c in conflicts)}
            </tbody>
        </table>

        <h2>整改建议</h2>
        {"".join(self._render_remediation_section(c, severity_zh, conflict_type_zh) for c in conflicts)}

        <div class="footer">
            <p>报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p>药房互斥知识图谱检测引擎 - 事前拦截而非事后拦截</p>
        </div>
    </div>
</body>
</html>"""
        return html

    def _generate_chart_data(
        self,
        conflicts: List[Dict[str, Any]],
        summary: Dict[str, Any],
        conflict_type_zh: Dict[str, str]
    ) -> Dict[str, Any]:
        """生成图表数据"""
        # 冲突类型数据
        type_labels = [conflict_type_zh.get(ct, ct) for ct in summary['by_type'].keys()]
        type_values = list(summary['by_type'].values())

        # 严重程度数据
        severity_zh = {'critical': '严重', 'high': '高危', 'medium': '中危', 'low': '低危'}
        severity_labels = [severity_zh.get(s, s) for s in summary['by_severity'].keys()]
        severity_values = list(summary['by_severity'].values())

        # 科室数据（排序取前10）
        dept_sorted = sorted(summary['by_department'].items(), key=lambda x: -x[1])[:10]
        dept_labels = [d[0] for d in dept_sorted]
        dept_values = [d[1] for d in dept_sorted]

        # 药品数据（排序取前10）
        drug_sorted = sorted(summary['by_drug'].items(), key=lambda x: -x[1])[:10]
        drug_labels = [d[0] for d in drug_sorted]
        drug_values = [d[1] for d in drug_sorted]

        return {
            'type_labels': type_labels,
            'type_values': type_values,
            'severity_labels': severity_labels,
            'severity_values': severity_values,
            'dept_labels': dept_labels,
            'dept_values': dept_values,
            'drug_labels': drug_labels,
            'drug_values': drug_values,
        }

    def _render_conflict_row(
        self,
        conflict: Dict[str, Any],
        severity_colors: Dict[str, str],
        severity_zh: Dict[str, str],
        conflict_type_zh: Dict[str, str]
    ) -> str:
        """渲染单条冲突行"""
        severity = conflict.get('severity', 'medium')
        color = severity_colors.get(severity, '#1976d2')
        severity_text = severity_zh.get(severity, severity)
        conflict_type_text = conflict_type_zh.get(conflict.get('conflict_type', ''), conflict.get('conflict_type', ''))

        return f"""<tr>
            <td><span class="severity-badge" style="background:{color}">{severity_text}</span></td>
            <td>{conflict_type_text}</td>
            <td>{conflict.get('patient_name', '')} ({conflict.get('patient_id', '')})</td>
            <td>{conflict.get('drug_name', '')} ({conflict.get('drug_code', '')})</td>
            <td>{conflict.get('conflicting_code', '')}</td>
            <td>{conflict.get('department', '')}</td>
            <td>{conflict.get('order_time', '')}</td>
            <td>{conflict.get('description', '')}</td>
        </tr>"""

    def _render_remediation_section(
        self,
        conflict: Dict[str, Any],
        severity_zh: Dict[str, str],
        conflict_type_zh: Dict[str, str]
    ) -> str:
        """渲染整改建议区块"""
        severity = conflict.get('severity', 'medium')
        severity_text = severity_zh.get(severity, severity)
        conflict_type_text = conflict_type_zh.get(conflict.get('conflict_type', ''), conflict.get('conflict_type', ''))

        # 生成整改建议
        suggestions = []
        conflict_type = conflict.get('conflict_type', '')

        if conflict_type == 'drug_diagnosis':
            suggestions.append(f"检查患者诊断 {conflict.get('conflicting_code', '')} 与药品 {conflict.get('drug_name', '')} 的合理性")
            suggestions.append("如确需使用，请联系临床药师评估替代方案")
        elif conflict_type == 'drug_drug':
            suggestions.append(f"核对药品联用方案：{conflict.get('drug_name', '')} 与 {conflict.get('conflicting_code', '')}")
            suggestions.append("检查给药时间间隔，或申请药师会诊")
        elif conflict_type == 'drug_test':
            suggestions.append(f"确认检验结果：{conflict.get('conflicting_code', '')}")
            suggestions.append("必要时复查检验后再开医嘱")

        suggestions_text = "</li><li>".join(suggestions) if suggestions else "请评估用药必要性"

        return f"""<div class="remediation-box">
            <strong>[{conflict.get('order_id', '')}] {conflict.get('patient_name', '')} - {severity_text} - {conflict_type_text}</strong>
            <ul style="margin: 8px 0 0 20px; color: #856404;">
                <li>{suggestions_text}</li>
            </ul>
        </div>"""

    def _render_conflict_table(self, conflicts: List[Dict[str, Any]]) -> str:
        """渲染冲突表格（兼容旧接口）"""
        severity_colors = {'critical': '#d32f2f', 'high': '#f57c00', 'medium': '#1976d2', 'low': '#388e3c'}
        severity_zh = {'critical': '严重', 'high': '高危', 'medium': '中危', 'low': '低危'}
        conflict_type_zh = {'drug_diagnosis': '药品-诊断互斥', 'drug_drug': '药品-药品互斥', 'drug_test': '药品-检验互斥'}

        rows = "".join(self._render_conflict_row(c, severity_colors, severity_zh, conflict_type_zh) for c in conflicts)
        return f"""<table>
            <thead>
                <tr>
                    <th>严重度</th><th>冲突类型</th><th>患者</th><th>药品</th>
                    <th>冲突对象</th><th>科室</th><th>时间</th><th>描述</th>
                </tr>
            </thead>
            <tbody>{rows}</tbody>
        </table>"""

    def _render_severity_badge(self, severity: str) -> str:
        """渲染严重程度徽章（兼容旧接口）"""
        colors = {'critical': '#d32f2f', 'high': '#f57c00', 'medium': '#1976d2', 'low': '#388e3c'}
        zh = {'critical': '严重', 'high': '高危', 'medium': '中危', 'low': '低危'}
        color = colors.get(severity, '#1976d2')
        text = zh.get(severity, severity)
        return f'<span class="severity-badge" style="background:{color}">{text}</span>'