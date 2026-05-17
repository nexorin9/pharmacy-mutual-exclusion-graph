"""医嘱数据适配层 - HIS医嘱数据读取与标准化"""

import csv
import json
import logging
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from .exceptions import DataLoadError, ValidationError

logger = logging.getLogger(__name__)


class OrderAdapter:
    """医嘱数据适配器"""

    def __init__(self):
        self.orders: List[Dict[str, Any]] = []

    def load_orders_from_json(self, filepath: str) -> List[Dict[str, Any]]:
        """从JSON文件加载医嘱数据"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError as e:
            raise DataLoadError(
                message=f"医嘱数据文件不存在: {filepath}",
                filepath=filepath,
                cause=e
            )
        except json.JSONDecodeError as e:
            raise DataLoadError(
                message=f"医嘱数据JSON格式错误: {filepath}",
                filepath=filepath,
                cause=e
            )
        except Exception as e:
            raise DataLoadError(
                message=f"加载医嘱数据失败: {filepath}",
                filepath=filepath,
                cause=e
            )

        try:
            if isinstance(data, list):
                self.orders = [self.normalize_order(order) for order in data]
            elif isinstance(data, dict) and 'orders' in data:
                self.orders = [self.normalize_order(order) for order in data['orders']]
            else:
                raise ValidationError(
                    message=f"无效的JSON格式: 必须为列表或包含'orders'键的字典",
                    field='root',
                    value=type(data).__name__
                )
        except ValidationError:
            raise
        except Exception as e:
            raise DataLoadError(
                message=f"处理医嘱数据时发生错误",
                filepath=filepath,
                cause=e
            )

        return self.orders

    def load_orders_from_csv(self, filepath: str) -> List[Dict[str, Any]]:
        """从CSV文件加载医嘱数据"""
        orders = []
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        # 尝试解析JSON字段
                        if 'diagnosis_codes' in row and row['diagnosis_codes']:
                            try:
                                row['diagnosis_codes'] = json.loads(row['diagnosis_codes'])
                            except json.JSONDecodeError:
                                row['diagnosis_codes'] = [c.strip() for c in row['diagnosis_codes'].split(';')]
                        if 'test_codes' in row and row['test_codes']:
                            try:
                                row['test_codes'] = json.loads(row['test_codes'])
                            except json.JSONDecodeError:
                                row['test_codes'] = [c.strip() for c in row['test_codes'].split(';')]
                        if 'other_drugs' in row and row['other_drugs']:
                            try:
                                row['other_drugs'] = json.loads(row['other_drugs'])
                            except json.JSONDecodeError:
                                row['other_drugs'] = [c.strip() for c in row['other_drugs'].split(';')]

                        # 转换数值字段
                        if 'order_time' in row and row['order_time']:
                            row['order_timestamp'] = datetime.fromisoformat(row['order_time'])
                        else:
                            row['order_timestamp'] = datetime.now()

                        orders.append(self.normalize_order(row))
                    except Exception as e:
                        logger.warning(f"处理CSV行时发生错误: {e}, 行数据: {row}")
                        continue
        except FileNotFoundError as e:
            raise DataLoadError(
                message=f"医嘱数据CSV文件不存在: {filepath}",
                filepath=filepath,
                cause=e
            )
        except Exception as e:
            raise DataLoadError(
                message=f"加载CSV文件失败: {filepath}",
                filepath=filepath,
                cause=e
            )

        self.orders = orders
        return self.orders

    def normalize_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        """标准化医嘱字段"""
        normalized = {
            'order_id': order.get('order_id') or order.get('orderId') or order.get('医嘱编号', ''),
            'patient_id': order.get('patient_id') or order.get('patientId') or order.get('患者ID', ''),
            'patient_name': order.get('patient_name') or order.get('patientName') or order.get('患者姓名', '未知'),
            'department': order.get('department') or order.get('科室', '未知'),
            'doctor': order.get('doctor') or order.get('医生', '未知'),
            'drug_code': order.get('drug_code') or order.get('drugCode') or order.get('药品编码', ''),
            'drug_name': order.get('drug_name') or order.get('drugName') or order.get('药品名称', ''),
            'diagnosis_codes': [],
            'diagnosis_names': [],
            'test_codes': [],
            'test_names': [],
            'other_drugs': [],
            'order_time': order.get('order_time') or order.get('orderTime') or order.get('医嘱时间', ''),
        }

        # 处理诊断代码
        diag_codes = order.get('diagnosis_codes') or order.get('diagnosisCodes') or order.get('诊断代码', [])
        if isinstance(diag_codes, str):
            diag_codes = [d.strip() for d in diag_codes.split(';') if d.strip()]
        normalized['diagnosis_codes'] = diag_codes

        # 处理诊断名称
        diag_names = order.get('diagnosis_names') or order.get('diagnosisNames') or order.get('诊断名称', [])
        if isinstance(diag_names, str):
            diag_names = [d.strip() for d in diag_names.split(';') if d.strip()]
        normalized['diagnosis_names'] = diag_names

        # 处理检验代码
        test_codes = order.get('test_codes') or order.get('testCodes') or order.get('检验代码', [])
        if isinstance(test_codes, str):
            test_codes = [t.strip() for t in test_codes.split(';') if t.strip()]
        normalized['test_codes'] = test_codes

        # 处理检验名称
        test_names = order.get('test_names') or order.get('testNames') or order.get('检验名称', [])
        if isinstance(test_names, str):
            test_names = [t.strip() for t in test_names.split(';') if t.strip()]
        normalized['test_names'] = test_names

        # 处理其他药品
        other_drugs = order.get('other_drugs') or order.get('otherDrugs') or order.get('其他药品', [])
        if isinstance(other_drugs, str):
            other_drugs = [d.strip() for d in other_drugs.split(';') if d.strip()]
        normalized['other_drugs'] = other_drugs

        return normalized

    def generate_sample_orders(self, count: int = 50) -> List[Dict[str, Any]]:
        """生成模拟医嘱数据（含正常和冲突样本）"""
        random.seed(42)

        # 药品定义
        drugs = [
            {'code': 'N05AH', 'name': '利培酮'},
            {'code': 'A10BD', 'name': '二甲双胍'},
            {'code': 'C01AA', 'name': '地高辛'},
            {'code': 'N02AA', 'name': '吗啡'},
            {'code': 'M01AE', 'name': '布洛芬'},
            {'code': 'C09AA', 'name': '卡托普利'},
            {'code': 'H02AB', 'name': '地塞米松'},
            {'code': 'J01CF', 'name': '万古霉素'},
            {'code': 'C03DA', 'name': '螺内酯'},
            {'code': 'N05AX', 'name': '奥氮平'},
            {'code': 'B01AC', 'name': '华法林'},
            {'code': 'A10BH', 'name': '西格列汀'},
            {'code': 'C09CA', 'name': '氯沙坦'},
            {'code': 'C07AB', 'name': '美托洛尔'},
            {'code': 'C01BC', 'name': '胺碘酮'},
        ]

        # 诊断定义
        diagnoses = [
            {'code': 'G20', 'name': '帕金森病'},
            {'code': 'E11.2', 'name': '糖尿病肾病'},
            {'code': 'I48', 'name': '心房颤动'},
            {'code': 'J44', 'name': '慢性阻塞性肺疾病'},
            {'code': 'I25', 'name': '冠心病'},
            {'code': 'K76.6', 'name': '肝硬化腹水'},
            {'code': 'E11', 'name': '糖尿病'},
            {'code': 'N18', 'name': '慢性肾脏病'},
        ]

        # 检验指标定义
        tests = [
            {'code': 'K70.4', 'name': '肝功能异常(ALT/AST)'},
            {'code': 'R50.8', 'name': '血钾异常'},
            {'code': 'N18', 'name': '血肌酐升高'},
            {'code': 'E11.9', 'name': '血糖升高'},
            {'code': 'I80', 'name': '消化道出血风险'},
            {'code': 'R00.1', 'name': '心动过缓'},
            {'code': 'J96.9', 'name': '呼吸功能异常'},
        ]

        # 科室定义
        departments = ['心内科', '内分泌科', '神经内科', '呼吸科', '肾内科', '消化内科', '老年科', 'ICU']
        doctors = ['张医生', '李医生', '王医生', '刘医生', '陈医生', '赵医生', '周医生', '吴医生']

        base_time = datetime.now() - timedelta(days=7)
        orders = []

        # 生成冲突样本（占40%）
        conflict_count = int(count * 0.4)

        # 冲突场景定义
        conflict_scenarios = [
            # 药品-诊断冲突
            {'drug': 'N05AH', 'diag': 'G20', 'type': 'drug_diagnosis'},
            {'drug': 'H02AB', 'diag': 'E11', 'type': 'drug_diagnosis'},
            {'drug': 'J01CF', 'diag': 'N18', 'type': 'drug_diagnosis'},
            # 药品-药品冲突
            {'drug': 'C01AA', 'drug2': 'C03DA', 'type': 'drug_drug'},
            {'drug': 'M01AE', 'drug2': 'B01AC', 'type': 'drug_drug'},
            {'drug': 'C07AB', 'drug2': 'C01BC', 'type': 'drug_drug'},
            # 药品-检验冲突
            {'drug': 'C01AA', 'test': 'R50.8', 'type': 'drug_test'},
            {'drug': 'C09AA', 'test': 'N18', 'type': 'drug_test'},
            {'drug': 'N02AA', 'test': 'J96.9', 'type': 'drug_test'},
        ]

        for i in range(count):
            if i < conflict_count:
                # 生成冲突医嘱
                scenario = random.choice(conflict_scenarios)
                drug = next(d for d in drugs if d['code'] == scenario['drug'])
                order = {
                    'order_id': f'ORD{20240100 + i:05d}',
                    'patient_id': f'P{10000 + i:05d}',
                    'patient_name': f'患者{i+1:03d}',
                    'department': random.choice(departments),
                    'doctor': random.choice(doctors),
                    'drug_code': drug['code'],
                    'drug_name': drug['name'],
                    'diagnosis_codes': [],
                    'diagnosis_names': [],
                    'test_codes': [],
                    'test_names': [],
                    'other_drugs': [],
                    'order_time': (base_time + timedelta(hours=i)).strftime('%Y-%m-%d %H:%M:%S'),
                }

                if scenario['type'] == 'drug_diagnosis':
                    diag = next(d for d in diagnoses if d['code'] == scenario['diag'])
                    order['diagnosis_codes'] = [scenario['diag']]
                    order['diagnosis_names'] = [diag['name']]
                elif scenario['type'] == 'drug_drug':
                    drug2 = next(d for d in drugs if d['code'] == scenario['drug2'])
                    order['other_drugs'] = [f"{drug2['code']}:{drug2['name']}"]
                elif scenario['type'] == 'drug_test':
                    test = next(t for t in tests if t['code'] == scenario['test'])
                    order['test_codes'] = [scenario['test']]
                    order['test_names'] = [test['name']]
            else:
                # 生成正常医嘱
                drug = random.choice(drugs)
                order = {
                    'order_id': f'ORD{20240100 + i:05d}',
                    'patient_id': f'P{10000 + i:05d}',
                    'patient_name': f'患者{i+1:03d}',
                    'department': random.choice(departments),
                    'doctor': random.choice(doctors),
                    'drug_code': drug['code'],
                    'drug_name': drug['name'],
                    'diagnosis_codes': [],
                    'diagnosis_names': [],
                    'test_codes': [],
                    'test_names': [],
                    'other_drugs': [],
                    'order_time': (base_time + timedelta(hours=i)).strftime('%Y-%m-%d %H:%M:%S'),
                }

                # 随机添加一些无关的诊断/检验/其他药品（不构成冲突）
                if random.random() < 0.3:
                    safe_diags = [d for d in diagnoses if d['code'] not in ['G20', 'E11', 'N18']]
                    diag = random.choice(safe_diags)
                    order['diagnosis_codes'] = [diag['code']]
                    order['diagnosis_names'] = [diag['name']]

                if random.random() < 0.2:
                    safe_tests = [t for t in tests if t['code'] not in ['R50.8', 'N18', 'J96.9']]
                    if safe_tests:
                        test = random.choice(safe_tests)
                        order['test_codes'] = [test['code']]
                        order['test_names'] = [test['name']]

            orders.append(self.normalize_order(order))

        self.orders = orders
        return self.orders


def load_orders_from_json(filepath: str) -> List[Dict[str, Any]]:
    """便捷函数：从JSON加载医嘱"""
    adapter = OrderAdapter()
    return adapter.load_orders_from_json(filepath)


def load_orders_from_csv(filepath: str) -> List[Dict[str, Any]]:
    """便捷函数：从CSV加载医嘱"""
    adapter = OrderAdapter()
    return adapter.load_orders_from_csv(filepath)


def generate_sample_orders(count: int = 50) -> List[Dict[str, Any]]:
    """便捷函数：生成模拟医嘱"""
    adapter = OrderAdapter()
    return adapter.generate_sample_orders(count)