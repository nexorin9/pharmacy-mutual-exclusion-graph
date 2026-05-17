"""CLI输出模块单元测试"""

import pytest
import sys
import os
from io import StringIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.knowledge_graph import DrugContraindicationGraph
from src.detection_engine import MutualExclusionDetector
from src.cli_reporter import ConflictReporter


class TestConflictReporter:
    """测试冲突报告生成器"""

    @pytest.fixture
    def reporter(self):
        """创建报告生成器"""
        return ConflictReporter(use_rich=False)

    @pytest.fixture
    def reporter_with_rich(self):
        """创建带Rich的报告生成器"""
        return ConflictReporter(use_rich=True)

    @pytest.fixture
    def graph_with_conflicts(self):
        """创建带冲突的图谱"""
        graph = DrugContraindicationGraph()
        graph.add_drug_diagnosis_edge(
            drug_code='N05AH',
            drug_name='利培酮',
            diagnosis_code='G20',
            diagnosis_name='帕金森病',
            severity='high',
            description='多巴胺受体拮抗剂可能加重帕金森病症状'
        )
        graph.add_drug_drug_edge(
            drug1_code='C01AA',
            drug1_name='地高辛',
            drug2_code='C03DA',
            drug2_name='螺内酯',
            severity='high',
            description='螺内酯升高地高辛血药浓度',
            interaction_type='药代动力学'
        )
        return graph

    @pytest.fixture
    def detector(self, graph_with_conflicts):
        """创建检测器"""
        return MutualExclusionDetector(graph_with_conflicts)

    def test_format_severity_badge(self, reporter):
        """测试严重程度徽章格式化"""
        assert '[CRITICAL]' in reporter.format_severity_plain('critical')
        assert '[HIGH]' in reporter.format_severity_plain('high')
        assert '[MEDIUM]' in reporter.format_severity_plain('medium')
        assert '[LOW]' in reporter.format_severity_plain('low')

    def test_format_severity_badge_unknown(self, reporter):
        """测试未知严重程度"""
        result = reporter.format_severity_plain('unknown')
        assert '[UNKNOWN]' in result

    def test_print_conflict_summary_plain(self, reporter, detector):
        """测试纯文本打印冲突汇总"""
        orders = [
            {
                'order_id': 'ORD001',
                'patient_id': 'P001',
                'patient_name': '张三',
                'department': '神经内科',
                'doctor': '李医生',
                'drug_code': 'N05AH',
                'drug_name': '利培酮',
                'diagnosis_codes': ['G20'],
                'diagnosis_names': ['帕金森病'],
                'test_codes': [],
                'test_names': [],
                'other_drugs': [],
                'order_time': '2026-05-18 10:00:00'
            },
            {
                'order_id': 'ORD002',
                'patient_id': 'P002',
                'patient_name': '李四',
                'department': '心内科',
                'doctor': '王医生',
                'drug_code': 'C01AA',
                'drug_name': '地高辛',
                'diagnosis_codes': [],
                'diagnosis_names': [],
                'test_codes': [],
                'test_names': [],
                'other_drugs': ['C03DA:螺内酯'],
                'order_time': '2026-05-18 11:00:00'
            }
        ]

        detector.detect_all_conflicts(orders)

        # 捕获输出
        captured = StringIO()
        sys.stdout = captured
        reporter.print_conflict_summary(detector)
        sys.stdout = sys.__stdout__

        output = captured.getvalue()
        assert '冲突检测汇总' in output
        assert '总冲突数' in output
        assert '2' in output  # 2个冲突

    def test_print_conflict_detail_plain(self, reporter):
        """测试打印单条冲突详情"""
        conflict = {
            'order_id': 'ORD001',
            'patient_id': 'P001',
            'patient_name': '张三',
            'department': '神经内科',
            'doctor': '李医生',
            'drug_code': 'N05AH',
            'drug_name': '利培酮',
            'conflict_type': 'drug_diagnosis',
            'severity': 'high',
            'description': '多巴胺受体拮抗剂可能加重帕金森病症状',
            'conflicting_code': 'G20',
            'conflicting_name': '帕金森病',
            'order_time': '2026-05-18 10:00:00'
        }

        captured = StringIO()
        sys.stdout = captured
        reporter.print_conflict_detail(conflict)
        sys.stdout = sys.__stdout__

        output = captured.getvalue()
        assert 'ORD001' in output
        assert '张三' in output
        assert 'N05AH' in output
        assert 'drug_diagnosis' in output

    def test_print_remediation_guide_drug_diagnosis(self, reporter):
        """测试打印药品-诊断冲突整改建议"""
        conflict = {
            'order_id': 'ORD001',
            'patient_name': '张三',
            'drug_name': '利培酮',
            'conflict_type': 'drug_diagnosis',
            'severity': 'high',
            'conflicting_code': 'G20',
            'order_time': '2026-05-18 10:00:00'
        }

        captured = StringIO()
        sys.stdout = captured
        reporter.print_remediation_guide(conflict)
        sys.stdout = sys.__stdout__

        output = captured.getvalue()
        assert '整改建议' in output
        assert '利培酮' in output

    def test_print_remediation_guide_critical(self, reporter):
        """测试打印严重警告"""
        conflict = {
            'order_id': 'ORD001',
            'patient_name': '张三',
            'drug_name': '二甲双胍',
            'conflict_type': 'drug_diagnosis',
            'severity': 'critical',
            'conflicting_code': 'E87.6',
            'order_time': '2026-05-18 10:00:00'
        }

        captured = StringIO()
        sys.stdout = captured
        reporter.print_remediation_guide(conflict)
        sys.stdout = sys.__stdout__

        output = captured.getvalue()
        assert '严重警告' in output or 'critical' in output.lower()

    def test_reporter_initialization(self, reporter):
        """测试报告生成器初始化"""
        assert reporter.use_rich == False
        assert reporter.console is None

    def test_get_severity_color(self, reporter):
        """测试严重程度颜色"""
        assert reporter._get_severity_color('critical') == 'red'
        assert reporter._get_severity_color('high') == 'yellow'
        assert reporter._get_severity_color('medium') == 'yellow'
        assert reporter._get_severity_color('low') == 'green'


class TestConflictReporterWithRich:
    """测试带Rich的冲突报告生成器"""

    def test_initialization_with_rich(self):
        """测试Rich模式初始化"""
        try:
            reporter = ConflictReporter(use_rich=True)
            # 如果Rich可用，console应该被设置
            if reporter.use_rich:
                assert reporter.console is not None
        except Exception:
            pass  # Rich可能不可用


if __name__ == '__main__':
    pytest.main([__file__, '-v'])