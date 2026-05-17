"""对抗样本测试 - 验证检测准确性"""

import pytest
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.knowledge_graph import DrugContraindicationGraph
from src.detection_engine import MutualExclusionDetector
from src.data_adapter import OrderAdapter


class TestAdversarialDetection:
    """对抗样本检测测试"""

    @pytest.fixture
    def graph_with_rules(self):
        """从规则文件加载图谱"""
        graph = DrugContraindicationGraph()
        rules_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data', 'drug_contraindication_rules.json'
        )
        with open(rules_path, 'r', encoding='utf-8') as f:
            rules_data = json.load(f)

        for rule in rules_data.get('drug_diagnosis_conflicts', []):
            graph.add_drug_diagnosis_edge(
                drug_code=rule['drug_code'],
                drug_name=rule['drug_name'],
                diagnosis_code=rule['diagnosis_code'],
                diagnosis_name=rule['diagnosis_name'],
                severity=rule.get('severity', 'medium'),
                description=rule.get('description', '')
            )

        for rule in rules_data.get('drug_drug_conflicts', []):
            graph.add_drug_drug_edge(
                drug1_code=rule['drug1_code'],
                drug1_name=rule['drug1_name'],
                drug2_code=rule['drug2_code'],
                drug2_name=rule['drug2_name'],
                severity=rule.get('severity', 'medium'),
                description=rule.get('description', ''),
                interaction_type=rule.get('interaction_type', '')
            )

        for rule in rules_data.get('drug_test_conflicts', []):
            graph.add_drug_test_edge(
                drug_code=rule['drug_code'],
                drug_name=rule['drug_name'],
                test_code=rule['test_code'],
                test_name=rule['test_name'],
                severity=rule.get('severity', 'medium'),
                description=rule.get('description', '')
            )

        return graph

    @pytest.fixture
    def detector(self, graph_with_rules):
        """创建检测器"""
        return MutualExclusionDetector(graph_with_rules)

    @pytest.fixture
    def adversarial_orders_with_metadata(self):
        """加载对抗样本数据和元数据（不经过normalize_order以保留额外字段）"""
        orders_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data', 'adversarial_orders.json'
        )
        with open(orders_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 直接返回原始数据，不经过normalize_order（保留expected_conflict等字段）
        if isinstance(data, list):
            return data
        elif isinstance(data, dict) and 'orders' in data:
            return data['orders']
        return []

    @pytest.fixture
    def adversarial_orders(self, adversarial_orders_with_metadata):
        """加载标准化后的对抗样本数据（用于检测）"""
        adapter = OrderAdapter()
        # 手动构造标准化医嘱列表（不经过normalize_order保留元数据）
        orders = []
        for order in adversarial_orders_with_metadata:
            normalized = adapter.normalize_order(order)
            orders.append(normalized)
        return orders

    def test_adversarial_detection(self, detector, adversarial_orders_with_metadata):
        """测试所有对抗样本"""
        # 提取期望值和标准化医嘱
        expected_map = {}
        normalized_orders = []
        adapter = OrderAdapter()

        for raw_order in adversarial_orders_with_metadata:
            expected_map[raw_order['order_id']] = raw_order.get('expected_conflict', False)
            normalized_orders.append(adapter.normalize_order(raw_order))

        # 执行检测
        conflicts = detector.detect_all_conflicts(normalized_orders)

        correct = 0
        total = len(normalized_orders)

        for order in normalized_orders:
            order_id = order['order_id']
            expected = expected_map.get(order_id, False)
            order_conflicts = [c for c in conflicts if c['order_id'] == order_id]
            actual = len(order_conflicts) > 0

            if actual == expected:
                correct += 1
            else:
                print(f"\n[FAIL] Order {order_id}: expected={expected}, actual={actual}")
                print(f"  Drug: {order['drug_name']} ({order['drug_code']})")
                print(f"  Diagnosis: {order['diagnosis_codes']}")
                print(f"  Test: {order['test_codes']}")
                print(f"  Other drugs: {order['other_drugs']}")
                if order_conflicts:
                    for c in order_conflicts:
                        print(f"  -> Detected: {c['conflict_type']} with {c.get('conflicting_code', '')}")

        accuracy = correct / total * 100
        print(f"\n[Adversarial Test] Accuracy: {correct}/{total} ({accuracy:.1f}%)")

        assert accuracy >= 95, f"对抗样本检测准确率 {accuracy:.1f}% 低于 95%"

    def test_drug_diagnosis_conflicts(self, detector, adversarial_orders_with_metadata):
        """测试药品-诊断冲突检测"""
        # 获取原始数据中的drug_diagnosis冲突类别
        adapter = OrderAdapter()
        drug_diagnosis_raw = [
            o for o in adversarial_orders_with_metadata
            if o.get('adversarial_category') == 'drug_diagnosis_conflict'
        ]
        # 标准化这些医嘱用于检测
        drug_diagnosis_orders = [adapter.normalize_order(o) for o in drug_diagnosis_raw]

        detected_count = 0
        for order in drug_diagnosis_orders:
            conflicts = detector.detect_order_conflicts(order)
            if any(c['conflict_type'] == 'drug_diagnosis' for c in conflicts):
                detected_count += 1

        print(f"\n[Drug-Diagnosis] Detected {detected_count}/{len(drug_diagnosis_orders)}")

        # 所有 drug_diagnosis_conflict 对抗样本都应该被检测到
        assert detected_count == len(drug_diagnosis_orders), \
            f"Drug-diagnosis 检测失败: {detected_count}/{len(drug_diagnosis_orders)}"

    def test_drug_drug_conflicts(self, detector, adversarial_orders_with_metadata):
        """测试药品-药品冲突检测"""
        adapter = OrderAdapter()
        drug_drug_raw = [
            o for o in adversarial_orders_with_metadata
            if o.get('adversarial_category') == 'drug_drug_conflict'
        ]
        drug_drug_orders = [adapter.normalize_order(o) for o in drug_drug_raw]

        detected_count = 0
        for order in drug_drug_orders:
            conflicts = detector.detect_order_conflicts(order)
            if any(c['conflict_type'] == 'drug_drug' for c in conflicts):
                detected_count += 1

        print(f"\n[Drug-Drug] Detected {detected_count}/{len(drug_drug_orders)}")

        assert detected_count == len(drug_drug_orders), \
            f"Drug-drug 检测失败: {detected_count}/{len(drug_drug_orders)}"

    def test_drug_test_conflicts(self, detector, adversarial_orders_with_metadata):
        """测试药品-检验冲突检测"""
        adapter = OrderAdapter()
        drug_test_raw = [
            o for o in adversarial_orders_with_metadata
            if o.get('adversarial_category') == 'drug_test_conflict'
        ]
        drug_test_orders = [adapter.normalize_order(o) for o in drug_test_raw]

        detected_count = 0
        for order in drug_test_orders:
            conflicts = detector.detect_order_conflicts(order)
            if any(c['conflict_type'] == 'drug_test' for c in conflicts):
                detected_count += 1

        print(f"\n[Drug-Test] Detected {detected_count}/{len(drug_test_orders)}")

        assert detected_count == len(drug_test_orders), \
            f"Drug-test 检测失败: {detected_count}/{len(drug_test_orders)}"

    def test_no_conflict_orders(self, detector, adversarial_orders_with_metadata):
        """测试无冲突场景不被误报"""
        adapter = OrderAdapter()
        no_conflict_raw = [
            o for o in adversarial_orders_with_metadata
            if o.get('adversarial_category') == 'no_conflict'
        ]
        no_conflict_orders = [adapter.normalize_order(o) for o in no_conflict_raw]

        false_positives = 0
        for order in no_conflict_orders:
            conflicts = detector.detect_order_conflicts(order)
            if len(conflicts) > 0:
                false_positives += 1
                print(f"\n[FALSE POSITIVE] Order {order['order_id']}: {conflicts}")

        print(f"\n[No-Conflict] False positives: {false_positives}/{len(no_conflict_orders)}")

        assert false_positives == 0, f"无冲突场景误报: {false_positives} 次"

    def test_multi_conflict_detection(self, detector):
        """测试多冲突场景（同一医嘱多个冲突）"""
        order = {
            'order_id': 'ADV_MULTI',
            'patient_id': 'ADV_P_M',
            'patient_name': '多冲突测试',
            'department': 'ICU',
            'doctor': '测试医生',
            'drug_code': 'C01AA',  # 地高辛
            'drug_name': '地高辛',
            'diagnosis_codes': ['I48'],  # 心房颤动
            'diagnosis_names': ['心房颤动'],
            'test_codes': ['R50.8'],  # 血钾异常
            'test_names': ['血钾异常'],
            'other_drugs': ['C03DA:螺内酯'],  # 螺内酯
            'order_time': '2026-05-15 08:00:00'
        }

        conflicts = detector.detect_order_conflicts(order)

        print(f"\n[Multi-Conflict] Detected {len(conflicts)} conflicts")
        for c in conflicts:
            print(f"  - {c['conflict_type']}: {c.get('conflicting_code', '')}")

        # 应该检测到多个冲突：药品-药品(C03DA)、药品-检验(R50.8)
        assert len(conflicts) >= 2, f"多冲突检测失败: 预期>=2, 实际{len(conflicts)}"

    def test_complex_drug_parsing(self, detector):
        """测试复杂药品格式解析"""
        orders = [
            {
                'order_id': 'ADV_FMT1',
                'patient_id': 'ADV_P_F1',
                'patient_name': '格式测试1',
                'department': '心内科',
                'doctor': '测试医生',
                'drug_code': 'C01AA',
                'drug_name': '地高辛',
                'diagnosis_codes': [],
                'diagnosis_names': [],
                'test_codes': [],
                'test_names': [],
                'other_drugs': ['C03DA:螺内酯', 'C07AB:美托洛尔'],
                'order_time': '2026-05-15 08:00:00'
            },
            {
                'order_id': 'ADV_FMT2',
                'patient_id': 'ADV_P_F2',
                'patient_name': '格式测试2',
                'department': '心内科',
                'doctor': '测试医生',
                'drug_code': 'C01AA',
                'drug_name': '地高辛',
                'diagnosis_codes': [],
                'diagnosis_names': [],
                'test_codes': [],
                'test_names': [],
                'other_drugs': ['C03DA'],
                'order_time': '2026-05-15 08:00:00'
            }
        ]

        conflicts = detector.detect_all_conflicts(orders)

        fmt1_conflicts = [c for c in conflicts if c['order_id'] == 'ADV_FMT1']
        fmt2_conflicts = [c for c in conflicts if c['order_id'] == 'ADV_FMT2']

        print(f"\n[Format Test] FMT1: {len(fmt1_conflicts)}, FMT2: {len(fmt2_conflicts)}")

        assert len(fmt1_conflicts) >= 1, "格式1检测失败"
        assert len(fmt2_conflicts) >= 1, "格式2检测失败"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])