"""知识图谱构建模块 - 药品禁忌关系图"""

import json
import logging
from functools import lru_cache
from typing import Dict, List, Optional, Set, Tuple, Any
import networkx as nx
from .exceptions import GraphBuildError, DataLoadError

logger = logging.getLogger(__name__)


def _make_hashable(obj: Any) -> Any:
    """将列表或集合转换为可哈希的元组，以便用于 LRU 缓存"""
    if isinstance(obj, list):
        return tuple(_make_hashable(item) for item in obj)
    elif isinstance(obj, set):
        return frozenset(_make_hashable(item) for item in obj)
    return obj


class DrugContraindicationGraph:
    """药品禁忌知识图谱"""

    def __init__(self):
        self.graph = nx.DiGraph()
        self._drug_nodes: Set[str] = set()
        self._diagnosis_nodes: Set[str] = set()
        self._drug_drug_edges: List[Tuple[str, str, Dict]] = []
        self._drug_diagnosis_edges: List[Tuple[str, str, Dict]] = []
        self._drug_test_edges: List[Tuple[str, str, Dict]] = []
        # 节点属性索引：drug_code -> node_id
        self._drug_code_to_node: Dict[str, str] = {}
        # 边索引：用于 O(1) 查询
        self._drug_diagnosis_index: Dict[str, Set[str]] = {}  # drug_code -> set of diagnosis_codes
        self._drug_drug_index: Dict[str, Set[str]] = {}  # drug_code -> set of other drug_codes
        self._drug_test_index: Dict[str, Set[str]] = {}  # drug_code -> set of test_codes
        # LRU 缓存（每个方法独立缓存，maxsize=512）
        self._check_cache: Dict[str, Any] = {}
        self._cache_maxsize = 512

    def _invalidate_cache(self) -> None:
        """清除所有缓存（在添加边之后调用）"""
        self._check_cache.clear()

    def _get_drug_node(self, drug_code: str) -> Optional[str]:
        """根据药品代码获取节点 ID"""
        return self._drug_code_to_node.get(drug_code)

    def load_rules_from_json(self, filepath: str) -> None:
        """从JSON文件加载互斥规则"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                rules = json.load(f)
        except FileNotFoundError as e:
            raise DataLoadError(
                message=f"规则文件不存在: {filepath}",
                filepath=filepath,
                cause=e
            )
        except json.JSONDecodeError as e:
            raise DataLoadError(
                message=f"规则文件JSON格式错误: {filepath}",
                filepath=filepath,
                cause=e
            )
        except Exception as e:
            raise DataLoadError(
                message=f"加载规则文件失败: {filepath}",
                filepath=filepath,
                cause=e
            )

        try:
            for rule in rules.get('drug_diagnosis_conflicts', []):
                self.add_drug_diagnosis_edge(
                    drug_code=rule['drug_code'],
                    drug_name=rule['drug_name'],
                    diagnosis_code=rule['diagnosis_code'],
                    diagnosis_name=rule['diagnosis_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )

            for rule in rules.get('drug_drug_conflicts', []):
                self.add_drug_drug_edge(
                    drug1_code=rule['drug1_code'],
                    drug1_name=rule['drug1_name'],
                    drug2_code=rule['drug2_code'],
                    drug2_name=rule['drug2_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', ''),
                    interaction_type=rule.get('interaction_type', '')
                )

            for rule in rules.get('drug_test_conflicts', []):
                self.add_drug_test_edge(
                    drug_code=rule['drug_code'],
                    drug_name=rule['drug_name'],
                    test_code=rule['test_code'],
                    test_name=rule['test_name'],
                    severity=rule.get('severity', 'medium'),
                    description=rule.get('description', '')
                )
        except Exception as e:
            raise GraphBuildError(
                message=f"构建图谱时发生错误: {str(e)}",
                cause=e
            )

    def add_drug_diagnosis_edge(
        self,
        drug_code: str,
        drug_name: str,
        diagnosis_code: str,
        diagnosis_name: str,
        severity: str = 'medium',
        description: str = ''
    ) -> None:
        """添加药品-诊断互斥边"""
        drug_node = f"drug:{drug_code}"
        diagnosis_node = f"diagnosis:{diagnosis_code}"

        self.graph.add_node(drug_node, label=drug_name, node_type='drug')
        self.graph.add_node(diagnosis_node, label=diagnosis_name, node_type='diagnosis')
        self.graph.add_edge(
            drug_node, diagnosis_node,
            edge_type='drug_diagnosis',
            severity=severity,
            description=description
        )

        self._drug_nodes.add(drug_node)
        self._diagnosis_nodes.add(diagnosis_node)
        self._drug_code_to_node[drug_code] = drug_node
        self._drug_diagnosis_edges.append((drug_node, diagnosis_node, {
            'drug_code': drug_code,
            'diagnosis_code': diagnosis_code,
            'severity': severity,
            'description': description
        }))
        # 更新索引
        if drug_code not in self._drug_diagnosis_index:
            self._drug_diagnosis_index[drug_code] = set()
        self._drug_diagnosis_index[drug_code].add(diagnosis_code)
        # 清除缓存
        self._invalidate_cache()

    def add_drug_drug_edge(
        self,
        drug1_code: str,
        drug1_name: str,
        drug2_code: str,
        drug2_name: str,
        severity: str = 'medium',
        description: str = '',
        interaction_type: str = ''
    ) -> None:
        """添加药品-药品互斥边（双向）"""
        drug1_node = f"drug:{drug1_code}"
        drug2_node = f"drug:{drug2_code}"

        self.graph.add_node(drug1_node, label=drug1_name, node_type='drug')
        self.graph.add_node(drug2_node, label=drug2_name, node_type='drug')

        self.graph.add_edge(
            drug1_node, drug2_node,
            edge_type='drug_drug',
            severity=severity,
            description=description,
            interaction_type=interaction_type,
            bidirectional=True
        )
        self.graph.add_edge(
            drug2_node, drug1_node,
            edge_type='drug_drug',
            severity=severity,
            description=description,
            interaction_type=interaction_type,
            bidirectional=True
        )

        self._drug_nodes.add(drug1_node)
        self._drug_nodes.add(drug2_node)
        self._drug_code_to_node[drug1_code] = drug1_node
        self._drug_code_to_node[drug2_code] = drug2_node
        self._drug_drug_edges.append((drug1_node, drug2_node, {
            'drug1_code': drug1_code,
            'drug2_code': drug2_code,
            'severity': severity,
            'description': description,
            'interaction_type': interaction_type
        }))
        # 更新索引
        if drug1_code not in self._drug_drug_index:
            self._drug_drug_index[drug1_code] = set()
        self._drug_drug_index[drug1_code].add(drug2_code)
        if drug2_code not in self._drug_drug_index:
            self._drug_drug_index[drug2_code] = set()
        self._drug_drug_index[drug2_code].add(drug1_code)
        # 清除缓存
        self._invalidate_cache()

    def add_drug_test_edge(
        self,
        drug_code: str,
        drug_name: str,
        test_code: str,
        test_name: str,
        severity: str = 'medium',
        description: str = ''
    ) -> None:
        """添加药品-检验指标互斥边"""
        drug_node = f"drug:{drug_code}"
        test_node = f"test:{test_code}"

        self.graph.add_node(drug_node, label=drug_name, node_type='drug')
        self.graph.add_node(test_node, label=test_name, node_type='test')

        self.graph.add_edge(
            drug_node, test_node,
            edge_type='drug_test',
            severity=severity,
            description=description
        )

        self._drug_nodes.add(drug_node)
        self._drug_code_to_node[drug_code] = drug_node
        self._drug_test_edges.append((drug_node, test_node, {
            'drug_code': drug_code,
            'test_code': test_code,
            'severity': severity,
            'description': description
        }))
        # 更新索引
        if drug_code not in self._drug_test_index:
            self._drug_test_index[drug_code] = set()
        self._drug_test_index[drug_code].add(test_code)
        # 清除缓存
        self._invalidate_cache()

    def check_drug_diagnosis_conflict(
        self,
        drug_code: str,
        diagnosis_codes: List[str]
    ) -> List[Dict[str, Any]]:
        """检查药品与诊断的冲突（使用索引优化）"""
        # 使用索引快速判断
        diag_set = self._drug_diagnosis_index.get(drug_code, set())
        if not diag_set:
            return []

        conflicts = []
        for diag_code in diagnosis_codes:
            if diag_code in diag_set:
                # 从边列表中找到详细信息
                for d_node, diag_node, edge_data in self._drug_diagnosis_edges:
                    if edge_data.get('drug_code') == drug_code and edge_data.get('diagnosis_code') == diag_code:
                        conflicts.append({
                            'type': 'drug_diagnosis',
                            'drug_code': drug_code,
                            'diagnosis_code': diag_code,
                            'severity': edge_data.get('severity', 'medium'),
                            'description': edge_data.get('description', '')
                        })
                        break
        return conflicts

    def check_drug_drug_conflict(
        self,
        drug1_code: str,
        drug2_code: str
    ) -> Optional[Dict[str, Any]]:
        """检查两种药品之间的冲突（使用索引优化）"""
        # 使用索引快速判断
        conflict_drugs = self._drug_drug_index.get(drug1_code, set())
        if drug2_code not in conflict_drugs:
            return None

        # 从边列表中找到详细信息（双向匹配）
        for d1_node, d2_node, edge_data in self._drug_drug_edges:
            drugs_match = (edge_data.get('drug1_code') == drug1_code and edge_data.get('drug2_code') == drug2_code)
            reverse_match = (edge_data.get('drug1_code') == drug2_code and edge_data.get('drug2_code') == drug1_code)
            if drugs_match or reverse_match:
                severity = edge_data.get('severity', 'medium')
                description = edge_data.get('description', '')
                interaction_type = edge_data.get('interaction_type', '')
                if reverse_match:
                    # 反向匹配时，drug1_code 和 drug2_code 要互换
                    return {
                        'type': 'drug_drug',
                        'drug1_code': drug2_code,
                        'drug2_code': drug1_code,
                        'severity': severity,
                        'description': description,
                        'interaction_type': interaction_type
                    }
                return {
                    'type': 'drug_drug',
                    'drug1_code': drug1_code,
                    'drug2_code': drug2_code,
                    'severity': severity,
                    'description': description,
                    'interaction_type': interaction_type
                }
        return None

    def check_drug_test_conflict(
        self,
        drug_code: str,
        test_codes: List[str]
    ) -> List[Dict[str, Any]]:
        """检查药品与检验指标的冲突（使用索引优化）"""
        # 使用索引快速判断
        test_set = self._drug_test_index.get(drug_code, set())
        if not test_set:
            return []

        conflicts = []
        for test_code in test_codes:
            if test_code in test_set:
                # 从边列表中找到详细信息
                for d_node, t_node, edge_data in self._drug_test_edges:
                    if edge_data.get('drug_code') == drug_code and edge_data.get('test_code') == test_code:
                        conflicts.append({
                            'type': 'drug_test',
                            'drug_code': drug_code,
                            'test_code': test_code,
                            'severity': edge_data.get('severity', 'medium'),
                            'description': edge_data.get('description', '')
                        })
                        break
        return conflicts

    def get_contraindication_details(self, drug_code: str) -> Dict[str, Any]:
        """获取药品的所有禁忌详情"""
        drug_node = f"drug:{drug_code}"
        details = {
            'drug_code': drug_code,
            'diagnosis_conflicts': [],
            'drug_conflicts': [],
            'test_conflicts': []
        }

        if drug_node not in self.graph:
            return details

        for _, diag_node, edge_data in self._drug_diagnosis_edges:
            if edge_data.get('drug_code') == drug_code:
                details['diagnosis_conflicts'].append({
                    'diagnosis_code': edge_data.get('diagnosis_code'),
                    'severity': edge_data.get('severity'),
                    'description': edge_data.get('description', '')
                })

        for d1_node, d2_node, edge_data in self._drug_drug_edges:
            if edge_data.get('drug1_code') == drug_code:
                other_drug_code = edge_data.get('drug2_code')
                details['drug_conflicts'].append({
                    'conflicting_drug_code': other_drug_code,
                    'severity': edge_data.get('severity'),
                    'description': edge_data.get('description', ''),
                    'interaction_type': edge_data.get('interaction_type', '')
                })
            elif edge_data.get('drug2_code') == drug_code:
                other_drug_code = edge_data.get('drug1_code')
                details['drug_conflicts'].append({
                    'conflicting_drug_code': other_drug_code,
                    'severity': edge_data.get('severity'),
                    'description': edge_data.get('description', ''),
                    'interaction_type': edge_data.get('interaction_type', '')
                })

        for _, test_node, edge_data in self._drug_test_edges:
            if edge_data.get('drug_code') == drug_code:
                details['test_conflicts'].append({
                    'test_code': edge_data.get('test_code'),
                    'severity': edge_data.get('severity'),
                    'description': edge_data.get('description', '')
                })

        return details

    def get_graph_stats(self) -> Dict[str, int]:
        """获取图谱统计信息"""
        return {
            'drug_nodes': len(self._drug_nodes),
            'diagnosis_nodes': len(self._diagnosis_nodes),
            'test_nodes': len([n for n in self.graph.nodes if n.startswith('test:')]),
            'drug_diagnosis_edges': len(self._drug_diagnosis_edges),
            'drug_drug_edges': len(self._drug_drug_edges),
            'drug_test_edges': len(self._drug_test_edges),
            'total_edges': self.graph.number_of_edges()
        }