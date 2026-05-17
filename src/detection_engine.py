"""互斥检测引擎 - 医嘱冲突检测核心逻辑"""

import logging
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Optional, Any, Tuple
from functools import partial
from .knowledge_graph import DrugContraindicationGraph
from .exceptions import DetectionError
from .whitelist_manager import WhitelistManager

logger = logging.getLogger(__name__)

# 全局变量用于子进程（避免 pickle 问题）
_graph_rules: Optional[Dict[str, Any]] = None


def _init_worker(rules_data: Dict[str, Any]) -> None:
    """子进程初始化函数"""
    global _graph_rules
    _graph_rules = rules_data


def _detect_order_in_process(order: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """在子进程中检测单条医嘱（用于并行处理）"""
    global _graph_rules
    order_id = order.get('order_id', 'UNKNOWN')

    try:
        # 重建图谱（子进程需要）
        graph = DrugContraindicationGraph()
        if _graph_rules:
            # 加载规则
            for rule in _graph_rules.get('drug_diagnosis_conflicts', []):
                graph.add_drug_diagnosis_edge(
                    drug_code=rule['drug_code'],
                    drug_name=rule['drug_name'],
                    diagnosis_code=rule['diagnosis_code'],
                    diagnosis_name=rule['diagnosis_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )
            for rule in _graph_rules.get('drug_drug_conflicts', []):
                graph.add_drug_drug_edge(
                    drug1_code=rule['drug1_code'],
                    drug1_name=rule['drug1_name'],
                    drug2_code=rule['drug2_code'],
                    drug2_name=rule['drug2_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', ''),
                    interaction_type=rule.get('interaction_type', '')
                )
            for rule in _graph_rules.get('drug_test_conflicts', []):
                graph.add_drug_test_edge(
                    drug_code=rule['drug_code'],
                    drug_name=rule['drug_name'],
                    test_code=rule['test_code'],
                    test_name=rule['test_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )

        conflicts = []
        drug_code = order.get('drug_code', '')
        diagnosis_codes = order.get('diagnosis_codes', [])
        test_codes = order.get('test_codes', [])
        other_drugs = order.get('other_drugs', [])

        # 1. 药品-诊断冲突检测
        drug_diag_conflicts = graph.check_drug_diagnosis_conflict(drug_code, diagnosis_codes)
        for conflict in drug_diag_conflicts:
            conflicts.append(_build_record(order, conflict))

        # 2. 药品-检验指标冲突检测
        drug_test_conflicts = graph.check_drug_test_conflict(drug_code, test_codes)
        for conflict in drug_test_conflicts:
            conflicts.append(_build_record(order, conflict))

        # 3. 药品-药品冲突检测
        for other_drug in other_drugs:
            if ':' in other_drug:
                other_drug_code = other_drug.split(':')[0].strip()
            else:
                other_drug_code = other_drug.strip()

            if other_drug_code:
                drug_drug_conflict = graph.check_drug_drug_conflict(drug_code, other_drug_code)
                if drug_drug_conflict:
                    conflicts.append(_build_record(order, drug_drug_conflict))

        return (order_id, conflicts)
    except Exception as e:
        logger.warning(f"检测医嘱 {order_id} 时发生错误: {e}")
        return (order_id, [])


def _build_record(order: Dict[str, Any], conflict: Dict[str, Any]) -> Dict[str, Any]:
    """构建冲突记录结构（独立函数用于子进程）"""
    conflict_type = conflict.get('type', 'unknown')
    severity_map = {'drug_diagnosis': 'high', 'drug_drug': 'critical', 'drug_test': 'medium'}
    severity = conflict.get('severity', severity_map.get(conflict_type, 'medium'))

    record = {
        'order_id': order.get('order_id', ''),
        'patient_id': order.get('patient_id', ''),
        'patient_name': order.get('patient_name', ''),
        'department': order.get('department', ''),
        'doctor': order.get('doctor', ''),
        'drug_code': order.get('drug_code', ''),
        'drug_name': order.get('drug_name', ''),
        'conflict_type': conflict_type,
        'severity': severity,
        'description': conflict.get('description', ''),
        'order_time': order.get('order_time', ''),
    }

    if conflict_type == 'drug_diagnosis':
        record['conflicting_code'] = conflict.get('diagnosis_code', '')
        record['conflicting_name'] = ''
    elif conflict_type == 'drug_drug':
        record['conflicting_code'] = conflict.get('drug2_code', '')
        record['conflicting_name'] = ''
        record['interaction_type'] = conflict.get('interaction_type', '')
    elif conflict_type == 'drug_test':
        record['conflicting_code'] = conflict.get('test_code', '')
        record['conflicting_name'] = ''

    return record


class MutualExclusionDetector:
    """医嘱冲突检测器"""

    def __init__(
        self,
        graph: DrugContraindicationGraph,
        whitelist_manager: Optional[WhitelistManager] = None
    ):
        self.graph = graph
        self.whitelist_manager = whitelist_manager
        self.conflicts: List[Dict[str, Any]] = []
        self._order_conflict_map: Dict[str, List[Dict[str, Any]]] = {}

    def detect_order_conflicts(
        self,
        order: Dict[str, Any],
        skip_whitelist: bool = False
    ) -> List[Dict[str, Any]]:
        """检测单条医嘱的所有冲突类型"""
        conflicts = []
        drug_code = order.get('drug_code', '')
        diagnosis_codes = order.get('diagnosis_codes', [])
        test_codes = order.get('test_codes', [])
        other_drugs = order.get('other_drugs', [])

        # 1. 药品-诊断冲突检测
        drug_diag_conflicts = self.graph.check_drug_diagnosis_conflict(drug_code, diagnosis_codes)
        for conflict in drug_diag_conflicts:
            conflicts.append(self._build_conflict_record(order, conflict))

        # 2. 药品-检验指标冲突检测
        drug_test_conflicts = self.graph.check_drug_test_conflict(drug_code, test_codes)
        for conflict in drug_test_conflicts:
            conflicts.append(self._build_conflict_record(order, conflict))

        # 3. 药品-药品冲突检测
        for other_drug in other_drugs:
            # other_drug 可能是 "CODE:名称" 格式或纯代码
            if ':' in other_drug:
                other_drug_code = other_drug.split(':')[0].strip()
            else:
                other_drug_code = other_drug.strip()

            if other_drug_code:
                drug_drug_conflict = self.graph.check_drug_drug_conflict(drug_code, other_drug_code)
                if drug_drug_conflict:
                    conflicts.append(self._build_conflict_record(order, drug_drug_conflict))

        # 4. 如果有白名单管理器，过滤白名单中的冲突
        if self.whitelist_manager and not skip_whitelist:
            conflicts = [
                c for c in conflicts
                if not self.whitelist_manager.check_whitelist(order, c)
            ]

        return conflicts

    def detect_all_conflicts(self, orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """遍历所有医嘱，检测冲突（自动选择串行或并行）"""
        if len(orders) >= 50:
            return self.detect_all_conflicts_parallel(orders)
        return self._detect_all_conflicts_sequential(orders)

    def _detect_all_conflicts_sequential(self, orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """串行检测所有医嘱"""
        self.conflicts = []
        self._order_conflict_map = {}

        for order in orders:
            order_id = order.get('order_id', 'UNKNOWN')
            try:
                order_conflicts = self.detect_order_conflicts(order)

                if order_conflicts:
                    self._order_conflict_map[order_id] = order_conflicts
                    self.conflicts.extend(order_conflicts)
            except Exception as e:
                logger.warning(
                    f"检测医嘱 {order_id} 时发生错误: {e}",
                    extra={'order_id': order_id, 'error': str(e)}
                )
                continue

        return self.conflicts

    def detect_all_conflicts_parallel(self, orders: List[Dict[str, Any]], max_workers: Optional[int] = None) -> List[Dict[str, Any]]:
        """并行检测所有医嘱（用于大规模数据）"""
        self.conflicts = []
        self._order_conflict_map = {}

        if max_workers is None:
            max_workers = min(multiprocessing.cpu_count(), 8)

        # 准备规则数据（用于子进程）
        rules_data = {
            'drug_diagnosis_conflicts': [],
            'drug_drug_conflicts': [],
            'drug_test_conflicts': []
        }
        # 从图的内部结构提取规则
        for _, _, edge_data in self.graph._drug_diagnosis_edges:
            rules_data['drug_diagnosis_conflicts'].append({
                'drug_code': edge_data.get('drug_code', ''),
                'drug_name': self.graph.graph.nodes.get(f"drug:{edge_data.get('drug_code', '')}", {}).get('label', ''),
                'diagnosis_code': edge_data.get('diagnosis_code', ''),
                'diagnosis_name': self.graph.graph.nodes.get(f"diagnosis:{edge_data.get('diagnosis_code', '')}", {}).get('label', ''),
                'severity': edge_data.get('severity', 'medium'),
                'description': edge_data.get('description', '')
            })
        for _, _, edge_data in self.graph._drug_drug_edges:
            if edge_data.get('drug1_code') < edge_data.get('drug2_code'):  # 只取一个方向
                rules_data['drug_drug_conflicts'].append({
                    'drug1_code': edge_data.get('drug1_code', ''),
                    'drug1_name': self.graph.graph.nodes.get(f"drug:{edge_data.get('drug1_code', '')}", {}).get('label', ''),
                    'drug2_code': edge_data.get('drug2_code', ''),
                    'drug2_name': self.graph.graph.nodes.get(f"drug:{edge_data.get('drug2_code', '')}", {}).get('label', ''),
                    'severity': edge_data.get('severity', 'medium'),
                    'description': edge_data.get('description', ''),
                    'interaction_type': edge_data.get('interaction_type', '')
                })
        for _, _, edge_data in self.graph._drug_test_edges:
            rules_data['drug_test_conflicts'].append({
                'drug_code': edge_data.get('drug_code', ''),
                'drug_name': self.graph.graph.nodes.get(f"drug:{edge_data.get('drug_code', '')}", {}).get('label', ''),
                'test_code': edge_data.get('test_code', ''),
                'test_name': self.graph.graph.nodes.get(f"test:{edge_data.get('test_code', '')}", {}).get('label', ''),
                'severity': edge_data.get('severity', 'medium'),
                'description': edge_data.get('description', '')
            })

        with ProcessPoolExecutor(max_workers=max_workers, initializer=_init_worker, initargs=(rules_data,)) as executor:
            futures = {executor.submit(_detect_order_in_process, order): order for order in orders}

            for future in as_completed(futures):
                try:
                    order_id, order_conflicts = future.result()
                    if order_conflicts:
                        self._order_conflict_map[order_id] = order_conflicts
                        self.conflicts.extend(order_conflicts)
                except Exception as e:
                    order = futures[future]
                    logger.warning(f"并行检测医嘱 {order.get('order_id', 'UNKNOWN')} 时发生错误: {e}")

        # 按 order_time 排序
        self.conflicts.sort(key=lambda x: x.get('order_time', ''))
        return self.conflicts

    def _classify_conflict_severity(self, conflict_type: str) -> str:
        """根据冲突类型分类严重程度"""
        severity_map = {
            'drug_diagnosis': 'high',
            'drug_drug': 'critical',
            'drug_test': 'medium',
        }
        return severity_map.get(conflict_type, 'medium')

    def _build_conflict_record(
        self,
        order: Dict[str, Any],
        conflict: Dict[str, Any]
    ) -> Dict[str, Any]:
        """构建冲突记录结构"""
        conflict_type = conflict.get('type', 'unknown')
        severity = conflict.get('severity', self._classify_conflict_severity(conflict_type))

        record = {
            'order_id': order.get('order_id', ''),
            'patient_id': order.get('patient_id', ''),
            'patient_name': order.get('patient_name', ''),
            'department': order.get('department', ''),
            'doctor': order.get('doctor', ''),
            'drug_code': order.get('drug_code', ''),
            'drug_name': order.get('drug_name', ''),
            'conflict_type': conflict_type,
            'severity': severity,
            'description': conflict.get('description', ''),
            'order_time': order.get('order_time', ''),
        }

        # 根据冲突类型添加特定字段
        if conflict_type == 'drug_diagnosis':
            record['conflicting_code'] = conflict.get('diagnosis_code', '')
            record['conflicting_name'] = ''
        elif conflict_type == 'drug_drug':
            record['conflicting_code'] = conflict.get('drug2_code', '')
            record['conflicting_name'] = ''
            record['interaction_type'] = conflict.get('interaction_type', '')
        elif conflict_type == 'drug_test':
            record['conflicting_code'] = conflict.get('test_code', '')
            record['conflicting_name'] = ''

        return record

    def get_conflict_summary(self) -> Dict[str, Any]:
        """返回冲突汇总统计"""
        if not self.conflicts:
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

        for conflict in self.conflicts:
            conflict_type = conflict.get('conflict_type', 'unknown')
            severity = conflict.get('severity', 'medium')
            department = conflict.get('department', '未知')
            drug_code = conflict.get('drug_code', '')

            by_type[conflict_type] = by_type.get(conflict_type, 0) + 1
            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_department[department] = by_department.get(department, 0) + 1
            by_drug[drug_code] = by_drug.get(drug_code, 0) + 1

        return {
            'total_conflicts': len(self.conflicts),
            'orders_with_conflicts': len(self._order_conflict_map),
            'by_type': by_type,
            'by_severity': by_severity,
            'by_department': by_department,
            'by_drug': by_drug,
        }