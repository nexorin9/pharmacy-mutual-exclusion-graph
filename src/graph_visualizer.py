"""图谱可视化模块 - 知识图谱的文本和DOT格式可视化输出"""

import os
import json
from typing import Dict, List, Optional, Any, Set, Tuple
from collections import defaultdict


class GraphVisualizer:
    """图谱可视化器"""

    def __init__(self, graph):
        self.graph = graph

    def render_text_graph(self, max_nodes: int = 50, show_edges: bool = True) -> str:
        """渲染文本形式的图结构"""
        lines = []
        lines.append("=" * 60)
        lines.append("  药品互斥知识图谱")
        lines.append("=" * 60)

        stats = self.graph.get_graph_stats()
        lines.append(f"\n节点统计:")
        lines.append(f"  药品节点: {stats['drug_nodes']}")
        lines.append(f"  诊断节点: {stats['diagnosis_nodes']}")
        lines.append(f"  检验节点: {stats['test_nodes']}")
        lines.append(f"\n边统计:")
        lines.append(f"  药品-诊断边: {stats['drug_diagnosis_edges']}")
        lines.append(f"  药品-药品边: {stats['drug_drug_edges']}")
        lines.append(f"  药品-检验边: {stats['drug_test_edges']}")
        lines.append(f"  总边数: {stats['total_edges']}")

        # 按类型分组显示节点
        lines.append("\n" + "-" * 60)
        lines.append("节点详情 (按类型):")
        lines.append("-" * 60)

        # 获取所有节点
        drug_nodes = set()
        diag_nodes = set()
        test_nodes = set()

        for node in self.graph.graph.nodes():
            if node.startswith('drug:'):
                drug_nodes.add(node)
            elif node.startswith('diagnosis:'):
                diag_nodes.add(node)
            elif node.startswith('test:'):
                test_nodes.add(node)

        lines.append("\n[药品节点]")
        for i, node in enumerate(sorted(drug_nodes)[:max_nodes]):
            label = self.graph.graph.nodes[node].get('label', node)
            lines.append(f"  {node} ({label})")

        lines.append("\n[诊断节点]")
        for i, node in enumerate(sorted(diag_nodes)[:max_nodes]):
            label = self.graph.graph.nodes[node].get('label', node)
            lines.append(f"  {node} ({label})")

        lines.append("\n[检验节点]")
        for i, node in enumerate(sorted(test_nodes)[:max_nodes]):
            label = self.graph.graph.nodes[node].get('label', node)
            lines.append(f"  {node} ({label})")

        if show_edges:
            lines.append("\n" + "-" * 60)
            lines.append("边详情 (部分):")
            lines.append("-" * 60)

            # 显示一些典型边
            edge_count = 0
            for u, v, data in self.graph.graph.edges(data=True):
                if edge_count >= 30:
                    lines.append(f"  ... (还有 {self.graph.graph.number_of_edges() - edge_count} 条边)")
                    break

                edge_type = data.get('edge_type', 'unknown')
                severity = data.get('severity', 'unknown')
                lines.append(f"  {u} --[{edge_type}/{severity}]--> {v}")
                edge_count += 1

        lines.append("\n" + "=" * 60)
        return "\n".join(lines)

    def export_dot(self, output_path: str, include_labels: bool = True) -> bool:
        """导出 Graphviz DOT 格式"""
        try:
            lines = []
            lines.append("digraph DrugContraindication {")
            lines.append("  rankdir=LR;")
            lines.append("  node [shape=box, style=rounded];")
            lines.append("  edge [fontname=Helvetica];")
            lines.append("")

            # 定义节点颜色
            lines.append('  # 节点颜色定义')
            lines.append('  drug [fillcolor="#FFCCCC", fontcolor="#660000"];')
            lines.append('  diagnosis [fillcolor="#CCFFCC", fontcolor="#006600"];')
            lines.append('  test [fillcolor="#CCCCFF", fontcolor="#000066"];')
            lines.append("")

            # 添加节点
            for node in self.graph.graph.nodes():
                node_type = node.split(':')[0]
                label = self.graph.graph.nodes[node].get('label', node)
                if include_labels:
                    lines.append(f'  "{node}" [label="{label}", fillcolor="#{self._node_color(node_type)}"];')
                else:
                    lines.append(f'  "{node}";')

            lines.append("")

            # 添加边
            for u, v, data in self.graph.graph.edges(data=True):
                edge_type = data.get('edge_type', 'unknown')
                severity = data.get('severity', 'medium')
                color = self._severity_color(severity)

                if include_labels:
                    desc = data.get('description', '')[:30]
                    label = f'{edge_type}\\n{desc}'
                    lines.append(f'  "{u}" -> "{v}" [color="{color}", label="{label}", fontname=Helvetica];')
                else:
                    lines.append(f'  "{u}" -> "{v}" [color="{color}"];')

            lines.append("}")

            with open(output_path, 'w', encoding='utf-8') as f:
                f.write("\n".join(lines))

            return True
        except Exception:
            return False

    def export_cypher(self, output_path: str) -> List[str]:
        """导出 Cypher 查询语言格式 (用于 Neo4j)"""
        cypher_statements = []

        # 创建节点
        for node in self.graph.graph.nodes():
            node_type = node.split(':')[0]
            label = self.graph.graph.nodes[node].get('label', node)
            code = node.split(':')[1] if ':' in node else node

            if node_type == 'drug':
                cypher_statements.append(
                    f'CREATE (d:Drug {{code: "{code}", name: "{label}"}})'
                )
            elif node_type == 'diagnosis':
                cypher_statements.append(
                    f'CREATE (d:Diagnosis {{code: "{code}", name: "{label}"}})'
                )
            elif node_type == 'test':
                cypher_statements.append(
                    f'CREATE (t:Test {{code: "{code}", name: "{label}"}})'
                )

        # 创建关系
        for u, v, data in self.graph.graph.edges(data=True):
            edge_type = data.get('edge_type', 'unknown')
            severity = data.get('severity', 'medium')

            u_type, u_code = u.split(':')
            v_type, v_code = v.split(':')

            # 使用 MERGE 避免重复创建
            if edge_type == 'drug_diagnosis':
                cypher_statements.append(
                    f'MATCH (d:Drug {{code: "{u_code}"}}), (diag:Diagnosis {{code: "{v_code}"}}) '
                    f'CREATE (d)-[r:CONTRAINDICATED_WITH {{severity: "{severity}", description: "{data.get("description", "")}"}}]->(diag)'
                )
            elif edge_type == 'drug_drug':
                cypher_statements.append(
                    f'MATCH (d1:Drug {{code: "{u_code}"}}), (d2:Drug {{code: "{v_code}"}}) '
                    f'CREATE (d1)-[r:INTERACTS_WITH {{severity: "{severity}", type: "{data.get("interaction_type", "")}"}}]->(d2)'
                )
            elif edge_type == 'drug_test':
                cypher_statements.append(
                    f'MATCH (d:Drug {{code: "{u_code}"}}), (t:Test {{code: "{v_code}"}}) '
                    f'CREATE (d)-[r:CONTRAINDICATED_WITH {{severity: "{severity}", description: "{data.get("description", "")}"}}]->(t)'
                )

        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write("\n".join(cypher_statements))
        except Exception:
            pass

        return cypher_statements

    def get_graph_stats(self) -> Dict[str, Any]:
        """获取图谱统计信息"""
        return self.graph.get_graph_stats()

    def find_connected_drugs(self, drug_code: str) -> Dict[str, List[Dict[str, Any]]]:
        """查询药品关联的禁忌节点"""
        drug_node = f"drug:{drug_code}"
        result = {
            'diagnosis_conflicts': [],
            'drug_conflicts': [],
            'test_conflicts': []
        }

        if drug_node not in self.graph.graph:
            return result

        # 获取直接连接的节点
        for successor in self.graph.graph.successors(drug_node):
            edge_data = self.graph.graph.get_edge_data(drug_node, successor)
            node_type = successor.split(':')[0]
            code = successor.split(':')[1] if ':' in successor else successor
            label = self.graph.graph.nodes[successor].get('label', code)

            edge_info = {
                'code': code,
                'name': label,
                'severity': edge_data.get('severity', 'medium'),
                'description': edge_data.get('description', '')
            }

            if node_type == 'diagnosis':
                result['diagnosis_conflicts'].append(edge_info)
            elif node_type == 'test':
                result['test_conflicts'].append(edge_info)

        # 获取药品-药品冲突（双向）
        for pred in self.graph.graph.predecessors(drug_node):
            if pred.startswith('drug:'):
                edge_data = self.graph.graph.get_edge_data(pred, drug_node)
                if edge_data and edge_data.get('edge_type') == 'drug_drug':
                    code = pred.split(':')[1] if ':' in pred else pred
                    label = self.graph.graph.nodes[pred].get('label', code)
                    result['drug_conflicts'].append({
                        'code': code,
                        'name': label,
                        'severity': edge_data.get('severity', 'medium'),
                        'description': edge_data.get('description', '')
                    })

        return result

    def find_shortest_path(self, drug1_code: str, drug2_code: str) -> Optional[List[str]]:
        """查找两个药品之间的最短路径"""
        drug1_node = f"drug:{drug1_code}"
        drug2_node = f"drug:{drug2_code}"

        if drug1_node not in self.graph.graph or drug2_node not in self.graph.graph:
            return None

        try:
            import networkx as nx
            path = nx.shortest_path(self.graph.graph, drug1_node, drug2_node)
            return path
        except (nx.NetworkXError, nx.NetworkXNoPath):
            return None

    def get_subgraph(self, center_drug_code: str, depth: int = 1) -> Dict[str, Any]:
        """获取以指定药品为中心的子图"""
        center_node = f"drug:{center_drug_code}"

        if center_node not in self.graph.graph:
            return {'nodes': [], 'edges': []}

        nodes = set([center_node])
        edges = []

        # BFS 扩展
        current_level = [center_node]
        for _ in range(depth):
            next_level = []
            for node in current_level:
                # 前驱
                for pred in self.graph.graph.predecessors(node):
                    nodes.add(pred)
                    next_level.append(pred)
                    edge_data = self.graph.graph.get_edge_data(pred, node)
                    if edge_data:
                        edges.append((pred, node, edge_data))
                # 后继
                for succ in self.graph.graph.successors(node):
                    nodes.add(succ)
                    next_level.append(succ)
                    edge_data = self.graph.graph.get_edge_data(node, succ)
                    if edge_data:
                        edges.append((node, succ, edge_data))
            current_level = list(set(next_level))

        return {
            'nodes': [{'id': n, **self.graph.graph.nodes[n]} for n in nodes],
            'edges': [{'from': e[0], 'to': e[1], **e[2]} for e in edges]
        }

    def _node_color(self, node_type: str) -> str:
        """获取节点类型的颜色"""
        colors = {
            'drug': 'FFCCCC',    # 浅红
            'diagnosis': 'CCFFCC',  # 浅绿
            'test': 'CCCCFF'     # 浅蓝
        }
        return colors.get(node_type, 'FFFFFF')

    def _severity_color(self, severity: str) -> str:
        """获取严重程度的颜色"""
        colors = {
            'critical': '#FF0000',
            'high': '#FF6600',
            'medium': '#FFCC00',
            'low': '#00CC00'
        }
        return colors.get(severity, '#666666')

    def export_json_for_d3(self, output_path: str) -> bool:
        """导出 D3.js 可视化所需的 JSON 格式"""
        try:
            nodes = []
            links = []
            node_ids = set()

            for node in self.graph.graph.nodes():
                node_type = node.split(':')[0]
                code = node.split(':')[1] if ':' in node else node
                label = self.graph.graph.nodes[node].get('label', code)

                node_info = {
                    'id': node,
                    'name': label,
                    'type': node_type,
                    'code': code
                }
                nodes.append(node_info)
                node_ids.add(node)

            for u, v, data in self.graph.graph.edges(data=True):
                edge_type = data.get('edge_type', 'unknown')
                links.append({
                    'source': u,
                    'target': v,
                    'type': edge_type,
                    'severity': data.get('severity', 'medium'),
                    'description': data.get('description', '')
                })

            output = {
                'nodes': nodes,
                'links': links
            }

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(output, f, ensure_ascii=False, indent=2)

            return True
        except Exception:
            return False