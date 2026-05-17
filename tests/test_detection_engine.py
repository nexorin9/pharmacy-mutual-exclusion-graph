"""检测引擎模块单元测试"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.knowledge_graph import DrugContraindicationGraph
from src.detection_engine import MutualExclusionDetector


class TestMutualExclusionDetector:
    """测试互斥检测引擎"""

    @pytest.fixture
    def graph_with_conflicts(self):
        """创建带冲突规则的图谱"""
        graph = DrugContraindicationGraph()

        # 添加药品-诊断冲突
        graph.add_drug_diagnosis_edge(
            drug_code='N05AH',
            drug_name='利培酮',
            diagnosis_code='G20',
            diagnosis_name='帕金森病',
            severity='high',
            description='多巴胺受体拮抗剂可能加重帕金森病症状'
        )
        graph.add_drug_diagnosis_edge(
            drug_code='H02AB',
            drug_name='地塞米松',
            diagnosis_code='E11',
            diagnosis_name='糖尿病',
            severity='high',
            description='糖皮质激素升高血糖'
        )

        # 添加药品-药品冲突
        graph.add_drug_drug_edge(
            drug1_code='C01AA',
            drug1_name='地高辛',
            drug2_code='C03DA',
            drug2_name='螺内酯',
            severity='high',
            description='螺内酯升高地高辛血药浓度',
            interaction_type='药代动力学'
        )

        # 添加药品-检验冲突
        graph.add_drug_test_edge(
            drug_code='C01AA',
            drug_name='地高辛',
            test_code='R50.8',
            test_name='血钾异常',
            severity='high',
            description='低钾血症增加地高辛中毒风险'
        )

        return graph

    @pytest.fixture
    def detector(self, graph_with_conflicts):
        """创建检测器"""
        return MutualExclusionDetector(graph_with_conflicts)

    def test_init(self, detector, graph_with_conflicts):
        """测试检测器初始化"""
        assert detector.graph is graph_with_conflicts
        assert detector.conflicts == []

    def test_detect_order_conflicts_drug_diagnosis(self, detector):
        """测试检测药品-诊断冲突"""
        order = {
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
        }

        conflicts = detector.detect_order_conflicts(order)

        assert len(conflicts) == 1
        assert conflicts[0]['conflict_type'] == 'drug_diagnosis'
        assert conflicts[0]['severity'] == 'high'
        assert conflicts[0]['order_id'] == 'ORD001'

    def test_detect_order_conflicts_drug_drug(self, detector):
        """测试检测药品-药品冲突"""
        order = {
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

        conflicts = detector.detect_order_conflicts(order)

        assert len(conflicts) == 1
        assert conflicts[0]['conflict_type'] == 'drug_drug'
        assert conflicts[0]['severity'] == 'high'
        assert conflicts[0]['conflicting_code'] == 'C03DA'

    def test_detect_order_conflicts_drug_test(self, detector):
        """测试检测药品-检验冲突"""
        order = {
            'order_id': 'ORD003',
            'patient_id': 'P003',
            'patient_name': '王五',
            'department': 'ICU',
            'doctor': '赵医生',
            'drug_code': 'C01AA',
            'drug_name': '地高辛',
            'diagnosis_codes': [],
            'diagnosis_names': [],
            'test_codes': ['R50.8'],
            'test_names': ['血钾异常'],
            'other_drugs': [],
            'order_time': '2026-05-18 12:00:00'
        }

        conflicts = detector.detect_order_conflicts(order)

        assert len(conflicts) == 1
        assert conflicts[0]['conflict_type'] == 'drug_test'
        assert conflicts[0]['severity'] == 'high'
        assert conflicts[0]['conflicting_code'] == 'R50.8'

    def test_detect_order_conflicts_multiple(self, detector):
        """测试检测多条冲突"""
        order = {
            'order_id': 'ORD004',
            'patient_id': 'P004',
            'patient_name': '赵六',
            'department': '心内科',
            'doctor': '陈医生',
            'drug_code': 'C01AA',
            'drug_name': '地高辛',
            'diagnosis_codes': ['I48'],
            'diagnosis_names': ['心房颤动'],
            'test_codes': ['R50.8'],
            'test_names': ['血钾异常'],
            'other_drugs': ['C03DA:螺内酯'],
            'order_time': '2026-05-18 13:00:00'
        }

        conflicts = detector.detect_order_conflicts(order)

        # 应该同时检测到：药品-诊断(I48)、药品-药品(C03DA)、药品-检验(R50.8)
        # 但根据图谱规则，C01AA只和R50.8有检验冲突，和I48没有诊断冲突
        assert len(conflicts) == 2  # 药品-药品 + 药品-检验
        conflict_types = [c['conflict_type'] for c in conflicts]
        assert 'drug_drug' in conflict_types
        assert 'drug_test' in conflict_types

    def test_detect_order_conflicts_no_conflict(self, detector):
        """测试无冲突医嘱"""
        order = {
            'order_id': 'ORD005',
            'patient_id': 'P005',
            'patient_name': '孙七',
            'department': '内分泌科',
            'doctor': '周医生',
            'drug_code': 'A10BD',
            'drug_name': '二甲双胍',
            'diagnosis_codes': ['E11.2'],
            'diagnosis_names': ['糖尿病肾病'],
            'test_codes': [],
            'test_names': [],
            'other_drugs': [],
            'order_time': '2026-05-18 14:00:00'
        }

        conflicts = detector.detect_order_conflicts(order)

        assert len(conflicts) == 0

    def test_detect_all_conflicts(self, detector):
        """测试批量检测"""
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
            },
            {
                'order_id': 'ORD003',
                'patient_id': 'P003',
                'patient_name': '王五',
                'department': '内分泌科',
                'doctor': '赵医生',
                'drug_code': 'A10BD',
                'drug_name': '二甲双胍',
                'diagnosis_codes': [],
                'diagnosis_names': [],
                'test_codes': [],
                'test_names': [],
                'other_drugs': [],
                'order_time': '2026-05-18 12:00:00'
            }
        ]

        conflicts = detector.detect_all_conflicts(orders)

        assert len(conflicts) == 2  # ORD001 和 ORD002 有冲突
        assert len(detector._order_conflict_map) == 2

    def test_detect_all_conflicts_empty(self, detector):
        """测试空医嘱列表"""
        conflicts = detector.detect_all_conflicts([])
        assert len(conflicts) == 0

    def test_classify_conflict_severity(self, detector):
        """测试严重程度分类"""
        assert detector._classify_conflict_severity('drug_diagnosis') == 'high'
        assert detector._classify_conflict_severity('drug_drug') == 'critical'
        assert detector._classify_conflict_severity('drug_test') == 'medium'
        assert detector._classify_conflict_severity('unknown') == 'medium'

    def test_build_conflict_record(self, detector):
        """测试冲突记录构建"""
        order = {
            'order_id': 'ORD001',
            'patient_id': 'P001',
            'patient_name': '张三',
            'department': '心内科',
            'doctor': '李医生',
            'drug_code': 'C01AA',
            'drug_name': '地高辛',
            'order_time': '2026-05-18 10:00:00'
        }

        conflict = {
            'type': 'drug_drug',
            'drug1_code': 'C01AA',
            'drug2_code': 'C03DA',
            'severity': 'high',
            'description': '测试描述',
            'interaction_type': '药代动力学'
        }

        record = detector._build_conflict_record(order, conflict)

        assert record['order_id'] == 'ORD001'
        assert record['patient_id'] == 'P001'
        assert record['patient_name'] == '张三'
        assert record['department'] == '心内科'
        assert record['drug_code'] == 'C01AA'
        assert record['conflict_type'] == 'drug_drug'
        assert record['severity'] == 'high'
        assert record['conflicting_code'] == 'C03DA'
        assert record['interaction_type'] == '药代动力学'

    def test_get_conflict_summary(self, detector):
        """测试冲突汇总"""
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
        summary = detector.get_conflict_summary()

        assert summary['total_conflicts'] == 2
        assert summary['orders_with_conflicts'] == 2
        assert 'drug_diagnosis' in summary['by_type']
        assert 'drug_drug' in summary['by_type']
        assert 'high' in summary['by_severity']
        assert '神经内科' in summary['by_department']
        assert '心内科' in summary['by_department']

    def test_get_conflict_summary_empty(self, detector):
        """测试空汇总"""
        summary = detector.get_conflict_summary()

        assert summary['total_conflicts'] == 0
        assert summary['orders_with_conflicts'] == 0
        assert summary['by_type'] == {}
        assert summary['by_severity'] == {}
        assert summary['by_department'] == {}
        assert summary['by_drug'] == {}

    def test_other_drugs_without_colon(self, detector):
        """测试其他药品格式（无冒号）"""
        order = {
            'order_id': 'ORD001',
            'patient_id': 'P001',
            'patient_name': '张三',
            'department': '心内科',
            'doctor': '李医生',
            'drug_code': 'C01AA',
            'drug_name': '地高辛',
            'diagnosis_codes': [],
            'diagnosis_names': [],
            'test_codes': [],
            'test_names': [],
            'other_drugs': ['C03DA'],  # 无冒号格式
            'order_time': '2026-05-18 10:00:00'
        }

        conflicts = detector.detect_order_conflicts(order)

        assert len(conflicts) == 1
        assert conflicts[0]['conflicting_code'] == 'C03DA'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])