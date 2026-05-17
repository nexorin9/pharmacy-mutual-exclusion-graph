"""知识图谱模块单元测试"""

import pytest
import sys
import os

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.knowledge_graph import DrugContraindicationGraph


class TestDrugContraindicationGraph:
    """测试药品禁忌知识图谱"""

    @pytest.fixture
    def graph(self):
        """创建空图谱 fixture"""
        return DrugContraindicationGraph()

    @pytest.fixture
    def graph_with_rules(self):
        """创建带规则的图谱 fixture"""
        graph = DrugContraindicationGraph()
        graph.add_drug_diagnosis_edge(
            drug_code='C01AA',
            drug_name='地高辛',
            diagnosis_code='I48',
            diagnosis_name='心房颤动',
            severity='high',
            description='需监测血药浓度'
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
        graph.add_drug_test_edge(
            drug_code='C01AA',
            drug_name='地高辛',
            test_code='R50.8',
            test_name='血钾异常',
            severity='high',
            description='低钾血症增加地高辛中毒风险'
        )
        return graph

    def test_init(self, graph):
        """测试图谱初始化"""
        assert graph.graph is not None
        assert len(graph._drug_nodes) == 0
        assert len(graph._diagnosis_nodes) == 0

    def test_add_drug_diagnosis_edge(self, graph):
        """测试添加药品-诊断边"""
        graph.add_drug_diagnosis_edge(
            drug_code='N05AH',
            drug_name='利培酮',
            diagnosis_code='G20',
            diagnosis_name='帕金森病',
            severity='high',
            description='多巴胺受体拮抗剂可能加重帕金森病症状'
        )

        assert 'drug:N05AH' in graph.graph.nodes()
        assert 'diagnosis:G20' in graph.graph.nodes()
        assert graph.graph.has_edge('drug:N05AH', 'diagnosis:G20')

        edge_data = graph.graph.get_edge_data('drug:N05AH', 'diagnosis:G20')
        assert edge_data['edge_type'] == 'drug_diagnosis'
        assert edge_data['severity'] == 'high'

    def test_add_drug_drug_edge(self, graph):
        """测试添加药品-药品边（双向）"""
        graph.add_drug_drug_edge(
            drug1_code='C01AA',
            drug1_name='地高辛',
            drug2_code='C03DA',
            drug2_name='螺内酯',
            severity='high',
            description='螺内酯升高地高辛血药浓度',
            interaction_type='药代动力学'
        )

        assert 'drug:C01AA' in graph.graph.nodes()
        assert 'drug:C03DA' in graph.graph.nodes()
        assert graph.graph.has_edge('drug:C01AA', 'drug:C03DA')
        assert graph.graph.has_edge('drug:C03DA', 'drug:C01AA')  # 双向

        edge_data = graph.graph.get_edge_data('drug:C01AA', 'drug:C03DA')
        assert edge_data['edge_type'] == 'drug_drug'
        assert edge_data['bidirectional'] == True
        assert edge_data['interaction_type'] == '药代动力学'

    def test_add_drug_test_edge(self, graph):
        """测试添加药品-检验边"""
        graph.add_drug_test_edge(
            drug_code='C01AA',
            drug_name='地高辛',
            test_code='R50.8',
            test_name='血钾异常',
            severity='high',
            description='低钾血症增加地高辛中毒风险'
        )

        assert 'drug:C01AA' in graph.graph.nodes()
        assert 'test:R50.8' in graph.graph.nodes()
        assert graph.graph.has_edge('drug:C01AA', 'test:R50.8')

        edge_data = graph.graph.get_edge_data('drug:C01AA', 'test:R50.8')
        assert edge_data['edge_type'] == 'drug_test'
        assert edge_data['severity'] == 'high'

    def test_check_drug_diagnosis_conflict_hit(self, graph_with_rules):
        """测试药品-诊断冲突检测 - 命中"""
        conflicts = graph_with_rules.check_drug_diagnosis_conflict('C01AA', ['I48'])
        assert len(conflicts) == 1
        assert conflicts[0]['type'] == 'drug_diagnosis'
        assert conflicts[0]['diagnosis_code'] == 'I48'
        assert conflicts[0]['severity'] == 'high'

    def test_check_drug_diagnosis_conflict_miss(self, graph_with_rules):
        """测试药品-诊断冲突检测 - 未命中"""
        conflicts = graph_with_rules.check_drug_diagnosis_conflict('C01AA', ['J44'])
        assert len(conflicts) == 0

    def test_check_drug_diagnosis_conflict_multiple(self, graph_with_rules):
        """测试药品-诊断冲突检测 - 多重诊断"""
        conflicts = graph_with_rules.check_drug_diagnosis_conflict('C01AA', ['I48', 'I50', 'J44'])
        assert len(conflicts) == 1  # 只匹配 I48

    def test_check_drug_diagnosis_conflict_empty(self, graph_with_rules):
        """测试药品-诊断冲突检测 - 空诊断列表"""
        conflicts = graph_with_rules.check_drug_diagnosis_conflict('C01AA', [])
        assert len(conflicts) == 0

    def test_check_drug_drug_conflict_hit(self, graph_with_rules):
        """测试药品-药品冲突检测 - 命中"""
        conflict = graph_with_rules.check_drug_drug_conflict('C01AA', 'C03DA')
        assert conflict is not None
        assert conflict['type'] == 'drug_drug'
        assert conflict['drug1_code'] == 'C01AA'
        assert conflict['drug2_code'] == 'C03DA'
        assert conflict['interaction_type'] == '药代动力学'

    def test_check_drug_drug_conflict_miss(self, graph_with_rules):
        """测试药品-药品冲突检测 - 未命中"""
        conflict = graph_with_rules.check_drug_drug_conflict('C01AA', 'N05AH')
        assert conflict is None

    def test_check_drug_drug_conflict_bidirectional(self, graph_with_rules):
        """测试药品-药品冲突检测 - 双向查询"""
        # A查B
        conflict1 = graph_with_rules.check_drug_drug_conflict('C01AA', 'C03DA')
        assert conflict1 is not None
        # B查A
        conflict2 = graph_with_rules.check_drug_drug_conflict('C03DA', 'C01AA')
        assert conflict2 is not None

    def test_check_drug_test_conflict_hit(self, graph_with_rules):
        """测试药品-检验冲突检测 - 命中"""
        conflicts = graph_with_rules.check_drug_test_conflict('C01AA', ['R50.8'])
        assert len(conflicts) == 1
        assert conflicts[0]['type'] == 'drug_test'
        assert conflicts[0]['test_code'] == 'R50.8'

    def test_check_drug_test_conflict_miss(self, graph_with_rules):
        """测试药品-检验冲突检测 - 未命中"""
        conflicts = graph_with_rules.check_drug_test_conflict('C01AA', ['K70.4'])
        assert len(conflicts) == 0

    def test_check_drug_test_conflict_multiple(self, graph_with_rules):
        """测试药品-检验冲突检测 - 多重检验"""
        conflicts = graph_with_rules.check_drug_test_conflict('C01AA', ['R50.8', 'K70.4'])
        assert len(conflicts) == 1  # 只匹配 R50.8

    def test_get_contraindication_details(self, graph_with_rules):
        """测试获取药品禁忌详情"""
        details = graph_with_rules.get_contraindication_details('C01AA')

        assert details['drug_code'] == 'C01AA'
        assert len(details['diagnosis_conflicts']) == 1
        assert len(details['drug_conflicts']) == 1
        assert len(details['test_conflicts']) == 1

        # 验证诊断冲突
        diag_conflict = details['diagnosis_conflicts'][0]
        assert diag_conflict['diagnosis_code'] == 'I48'
        assert diag_conflict['severity'] == 'high'

    def test_get_contraindication_details_nonexistent(self, graph_with_rules):
        """测试获取不存在药品的禁忌详情"""
        details = graph_with_rules.get_contraindication_details('XXXXX')

        assert details['drug_code'] == 'XXXXX'
        assert len(details['diagnosis_conflicts']) == 0
        assert len(details['drug_conflicts']) == 0
        assert len(details['test_conflicts']) == 0

    def test_get_graph_stats(self, graph_with_rules):
        """测试获取图谱统计"""
        stats = graph_with_rules.get_graph_stats()

        assert stats['drug_nodes'] == 2  # C01AA, C03DA
        assert stats['diagnosis_nodes'] == 1  # I48
        assert stats['test_nodes'] == 1  # R50.8
        assert stats['drug_diagnosis_edges'] == 1
        assert stats['drug_drug_edges'] == 1  # 双向算1条
        assert stats['drug_test_edges'] == 1

    def test_empty_graph(self, graph):
        """测试空图谱"""
        assert graph.graph.number_of_nodes() == 0
        assert graph.graph.number_of_edges() == 0

        # 所有查询返回空
        assert len(graph.check_drug_diagnosis_conflict('C01AA', ['I48'])) == 0
        assert graph.check_drug_drug_conflict('C01AA', 'C03DA') is None
        assert len(graph.check_drug_test_conflict('C01AA', ['R50.8'])) == 0

    def test_multiple_nodes_edges(self, graph):
        """测试多节点多边"""
        # 添加多个药品-诊断边
        for i in range(5):
            graph.add_drug_diagnosis_edge(
                drug_code=f'DRUG{i}',
                drug_name=f'药品{i}',
                diagnosis_code=f'DIAG{i}',
                diagnosis_name=f'诊断{i}',
                severity='medium'
            )

        assert graph.graph.number_of_nodes() == 10  # 5药品 + 5诊断
        assert graph.graph.number_of_edges() == 5

        stats = graph.get_graph_stats()
        assert stats['drug_nodes'] == 5
        assert stats['diagnosis_nodes'] == 5


class TestDrugContraindicationGraphWithJSON:
    """测试从JSON加载规则"""

    @pytest.fixture
    def graph(self):
        return DrugContraindicationGraph()

    def test_load_rules_from_json(self, graph):
        """测试从JSON文件加载规则"""
        import json
        import tempfile

        rules = {
            'drug_diagnosis_conflicts': [
                {
                    'drug_code': 'N05AH',
                    'drug_name': '利培酮',
                    'diagnosis_code': 'G20',
                    'diagnosis_name': '帕金森病',
                    'severity': 'high',
                    'description': '多巴胺受体拮抗剂可能加重帕金森病症状'
                }
            ],
            'drug_drug_conflicts': [
                {
                    'drug1_code': 'C01AA',
                    'drug1_name': '地高辛',
                    'drug2_code': 'C03DA',
                    'drug2_name': '螺内酯',
                    'severity': 'high',
                    'description': '螺内酯升高地高辛血药浓度',
                    'interaction_type': '药代动力学'
                }
            ],
            'drug_test_conflicts': [
                {
                    'drug_code': 'C01AA',
                    'drug_name': '地高辛',
                    'test_code': 'R50.8',
                    'test_name': '血钾异常',
                    'severity': 'high',
                    'description': '低钾血症增加地高辛中毒风险'
                }
            ]
        }

        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(rules, f)
            temp_path = f.name

        try:
            graph.load_rules_from_json(temp_path)

            # 验证加载的规则
            # 1条 drug_diagnosis (1 edge) + 1条 drug_drug (2 edges双向) + 1条 drug_test (1 edge) = 4 edges
            assert graph.graph.number_of_nodes() > 0
            assert graph.graph.number_of_edges() == 4

            # 测试查询
            conflicts = graph.check_drug_diagnosis_conflict('N05AH', ['G20'])
            assert len(conflicts) == 1

            drug_conflict = graph.check_drug_drug_conflict('C01AA', 'C03DA')
            assert drug_conflict is not None

            test_conflicts = graph.check_drug_test_conflict('C01AA', ['R50.8'])
            assert len(test_conflicts) == 1

        finally:
            os.unlink(temp_path)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])