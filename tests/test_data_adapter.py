"""数据适配层模块单元测试"""

import pytest
import sys
import os
import json
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.data_adapter import OrderAdapter


class TestOrderAdapter:
    """测试医嘱数据适配器"""

    @pytest.fixture
    def adapter(self):
        """创建适配器 fixture"""
        return OrderAdapter()

    def test_normalize_order(self, adapter):
        """测试医嘱字段标准化"""
        order = {
            'order_id': 'ORD001',
            'patient_id': 'P001',
            'patient_name': '张三',
            'department': '心内科',
            'doctor': '李医生',
            'drug_code': 'C01AA',
            'drug_name': '地高辛',
            'diagnosis_codes': ['I48', 'I50'],
            'diagnosis_names': ['心房颤动', '心力衰竭'],
            'test_codes': ['R50.8'],
            'test_names': ['血钾异常'],
            'other_drugs': ['C03DA:螺内酯'],
            'order_time': '2026-05-18 10:00:00'
        }

        normalized = adapter.normalize_order(order)

        assert normalized['order_id'] == 'ORD001'
        assert normalized['patient_id'] == 'P001'
        assert normalized['patient_name'] == '张三'
        assert normalized['department'] == '心内科'
        assert normalized['drug_code'] == 'C01AA'
        assert normalized['diagnosis_codes'] == ['I48', 'I50']
        assert normalized['test_codes'] == ['R50.8']
        assert normalized['other_drugs'] == ['C03DA:螺内酯']

    def test_normalize_order_alternate_field_names(self, adapter):
        """测试替代字段名标准化"""
        order = {
            'orderId': 'ORD001',
            'patientId': 'P001',
            'patientName': '张三',
            '科室': '心内科',
            '医生': '李医生',
            'drugCode': 'C01AA',
            'drugName': '地高辛',
            '诊断代码': ['I48'],
            '诊断名称': ['心房颤动'],
            '检验代码': [],
            '检验名称': [],
            '其他药品': [],
            'orderTime': '2026-05-18 10:00:00'
        }

        normalized = adapter.normalize_order(order)

        assert normalized['order_id'] == 'ORD001'
        assert normalized['patient_id'] == 'P001'
        assert normalized['department'] == '心内科'

    def test_normalize_order_string_lists(self, adapter):
        """测试字符串列表转换"""
        order = {
            'order_id': 'ORD001',
            'diagnosis_codes': 'I48;I50;I25',
            'test_codes': 'R50.8',
            'other_drugs': 'C03DA:螺内酯;B01AC:华法林',
            'order_time': '2026-05-18 10:00:00'
        }

        normalized = adapter.normalize_order(order)

        assert normalized['diagnosis_codes'] == ['I48', 'I50', 'I25']
        assert normalized['test_codes'] == ['R50.8']
        assert normalized['other_drugs'] == ['C03DA:螺内酯', 'B01AC:华法林']

    def test_normalize_order_missing_fields(self, adapter):
        """测试缺失字段处理"""
        order = {
            'order_id': 'ORD001',
            'order_time': '2026-05-18 10:00:00'
        }

        normalized = adapter.normalize_order(order)

        assert normalized['order_id'] == 'ORD001'
        assert normalized['patient_name'] == '未知'
        assert normalized['department'] == '未知'
        assert normalized['diagnosis_codes'] == []
        assert normalized['test_codes'] == []
        assert normalized['other_drugs'] == []

    def test_load_orders_from_json(self, adapter):
        """测试从JSON文件加载医嘱"""
        data = {
            'orders': [
                {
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
                    'other_drugs': [],
                    'order_time': '2026-05-18 10:00:00'
                },
                {
                    'order_id': 'ORD002',
                    'patient_id': 'P002',
                    'patient_name': '李四',
                    'department': '神经内科',
                    'doctor': '王医生',
                    'drug_code': 'N05AH',
                    'drug_name': '利培酮',
                    'diagnosis_codes': ['G20'],
                    'diagnosis_names': ['帕金森病'],
                    'test_codes': [],
                    'test_names': [],
                    'other_drugs': [],
                    'order_time': '2026-05-18 11:00:00'
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            orders = adapter.load_orders_from_json(temp_path)
            assert len(orders) == 2
            assert orders[0]['order_id'] == 'ORD001'
            assert orders[1]['order_id'] == 'ORD002'
        finally:
            os.unlink(temp_path)

    def test_load_orders_from_json_array_format(self, adapter):
        """测试从JSON数组格式加载"""
        data = [
            {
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
                'other_drugs': [],
                'order_time': '2026-05-18 10:00:00'
            }
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            orders = adapter.load_orders_from_json(temp_path)
            assert len(orders) == 1
        finally:
            os.unlink(temp_path)

    def test_load_orders_from_csv(self, adapter):
        """测试从CSV文件加载医嘱"""
        csv_content = """order_id,patient_id,patient_name,department,doctor,drug_code,drug_name,diagnosis_codes,test_codes,other_drugs,order_time
ORD001,P001,张三,心内科,李医生,C01AA,地高辛,I48,R50.8,C03DA:螺内酯,2026-05-18 10:00:00
ORD002,P002,李四,神经内科,王医生,N05AH,利培酮,G20,,,2026-05-18 11:00:00"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            orders = adapter.load_orders_from_csv(temp_path)
            assert len(orders) == 2
            assert orders[0]['order_id'] == 'ORD001'
            assert orders[0]['diagnosis_codes'] == ['I48']
            assert orders[0]['test_codes'] == ['R50.8']
            assert orders[0]['other_drugs'] == ['C03DA:螺内酯']
        finally:
            os.unlink(temp_path)

    def test_generate_sample_orders(self, adapter):
        """测试生成模拟医嘱"""
        orders = adapter.generate_sample_orders(count=20)

        assert len(orders) == 20

        # 验证字段完整性
        for order in orders:
            assert 'order_id' in order
            assert 'patient_id' in order
            assert 'patient_name' in order
            assert 'department' in order
            assert 'doctor' in order
            assert 'drug_code' in order
            assert 'drug_name' in order
            assert 'order_time' in order

        # 验证order_id唯一性
        order_ids = [o['order_id'] for o in orders]
        assert len(order_ids) == len(set(order_ids))

    def test_generate_sample_orders_default_count(self, adapter):
        """测试默认生成数量"""
        orders = adapter.generate_sample_orders()
        assert len(orders) == 50

    def test_nonexistent_file_raises_error(self, adapter):
        """测试不存在的文件抛出异常"""
        from src.exceptions import DataLoadError
        with pytest.raises(DataLoadError):
            adapter.load_orders_from_json('nonexistent.json')


class TestOrderAdapterHelpers:
    """测试便捷函数"""

    def test_load_orders_from_json_helper(self):
        """测试便捷函数"""
        from src.data_adapter import load_orders_from_json

        data = {'orders': [{'order_id': 'ORD001'}]}

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(data, f)
            temp_path = f.name

        try:
            orders = load_orders_from_json(temp_path)
            assert len(orders) == 1
        finally:
            os.unlink(temp_path)

    def test_generate_sample_orders_helper(self):
        """测试生成便捷函数"""
        from src.data_adapter import generate_sample_orders

        orders = generate_sample_orders(count=10)
        assert len(orders) == 10


if __name__ == '__main__':
    pytest.main([__file__, '-v'])