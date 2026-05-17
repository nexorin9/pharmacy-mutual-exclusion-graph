"""性能基准测试 - 验证图查询和批量检测优化效果"""
import json
import time
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.knowledge_graph import DrugContraindicationGraph
from src.detection_engine import MutualExclusionDetector
from src.data_adapter import OrderAdapter

def load_rules():
    """加载规则"""
    graph = DrugContraindicationGraph()
    # 获取项目根目录
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    rules_path = os.path.join(project_root, 'data', 'drug_contraindication_rules.json')
    graph.load_rules_from_json(rules_path)
    return graph

def generate_large_dataset(n):
    """生成大规模医嘱数据"""
    adapter = OrderAdapter()
    return adapter.generate_sample_orders(n)

def benchmark_graph_queries(graph, n_queries=1000):
    """基准测试：图查询性能"""
    test_drugs = ['C01AA', 'C03DA', 'J01EE', 'A11CC', 'N02AA']
    test_diags = ['I10.x', 'E11.x', 'J18.x', 'K70.4', 'R50.8']
    test_tests = ['R50.8', 'E11.1', 'K70.4', 'A11.1', 'N02AA1']

    start = time.time()
    for i in range(n_queries):
        drug = test_drugs[i % len(test_drugs)]
        diags = test_diags[:3]
        graph.check_drug_diagnosis_conflict(drug, diags)
        graph.check_drug_drug_conflict(drug, test_drugs[(i+1) % len(test_drugs)])
        graph.check_drug_test_conflict(drug, test_tests[:2])
    elapsed = time.time() - start
    print(f"图查询基准: {n_queries} 次迭代, 耗时 {elapsed:.4f}s, 平均 {elapsed/n_queries*1000:.3f}ms/次")

def benchmark_detection(orders, graph, label=""):
    """基准测试：批量检测性能"""
    detector = MutualExclusionDetector(graph)
    start = time.time()
    conflicts = detector.detect_all_conflicts(orders)
    elapsed = time.time() - start
    print(f"{label}检测基准: {len(orders)} 条医嘱, 耗时 {elapsed:.4f}s")
    if elapsed > 0:
        print(f"  -> 吞吐: {len(orders)/elapsed:.1f} 条/秒, 检测到 {len(conflicts)} 个冲突")
    return elapsed

if __name__ == '__main__':
    print("=" * 60)
    print("药房互斥知识图谱性能基准测试")
    print("=" * 60)

    # 加载规则
    print("\n[1] 加载规则...")
    graph = load_rules()
    stats = graph.get_graph_stats()
    print(f"  图谱统计: {stats['drug_nodes']} 药品节点, {stats['diagnosis_nodes']} 诊断节点, {stats['total_edges']} 条边")

    # 图查询基准
    print("\n[2] 图查询性能测试...")
    benchmark_graph_queries(graph, 1000)

    # 小规模数据集
    print("\n[3] 小规模数据集 (50 条)...")
    orders_50 = generate_large_dataset(50)
    benchmark_detection(orders_50, graph, "50条")

    # 中等规模数据集
    print("\n[4] 中等规模数据集 (100 条)...")
    orders_100 = generate_large_dataset(100)
    benchmark_detection(orders_100, graph, "100条")

    # 大规模数据集
    print("\n[5] 大规模数据集 (500 条)...")
    orders_500 = generate_large_dataset(500)
    benchmark_detection(orders_500, graph, "500条")

    # 更大规模（触发并行）
    print("\n[6] 超大规模数据集 (1000 条，触发并行检测)...")
    orders_1000 = generate_large_dataset(1000)
    benchmark_detection(orders_1000, graph, "1000条")

    print("\n" + "=" * 60)
    print("性能测试完成")
    print("=" * 60)