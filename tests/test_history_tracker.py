"""测试历史追踪和趋势分析模块"""

import pytest
import os
import tempfile
import sys
from pathlib import Path
from datetime import datetime, timedelta

# 添加项目根目录到 Python 路径
project_root = str(Path(__file__).parent.parent)
sys.path.insert(0, project_root)

from src.history_tracker import HistoryTracker, create_sample_history
from src.exceptions import ConfigError


class TestHistoryTracker:
    """HistoryTracker 测试类"""

    @pytest.fixture
    def temp_db(self):
        """创建临时数据库"""
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        yield db_path
        # 忽略删除失败（Windows 可能有文件锁）
        try:
            if os.path.exists(db_path):
                os.unlink(db_path)
        except PermissionError:
            pass

    @pytest.fixture
    def tracker(self, temp_db):
        """创建历史追踪器"""
        tracker = HistoryTracker(temp_db)
        yield tracker
        tracker.close()

    def test_init_database(self, temp_db):
        """测试数据库初始化"""
        tracker = HistoryTracker(temp_db)
        assert os.path.exists(temp_db)
        tracker.close()

    def test_record_detection(self, tracker):
        """测试记录检测结果"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'order_id': 'ORD-001',
            'patient_id': 'P12345',
            'department': '心内科',
            'doctor': '张医生',
            'drug_code': 'N05AH03',
            'drug_name': '奥氮平',
            'conflict_type': 'drug_diagnosis',
            'severity': 'high',
            'description': '奥氮平与糖尿病冲突',
            'rule_id': 'dd_001'
        }
        record_id = tracker.record_detection(record)
        assert record_id > 0

    def test_record_multiple_detections(self, tracker):
        """测试记录多条检测结果"""
        for i in range(5):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': f'ORD-{i:03d}',
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

    def test_resolve_conflict(self, tracker):
        """测试标记冲突为已解决"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'order_id': 'ORD-RESOLVE',
            'department': '心内科',
            'drug_code': 'N05AH03',
            'drug_name': '奥氮平',
            'conflict_type': 'drug_diagnosis',
            'severity': 'high'
        }
        record_id = tracker.record_detection(record)
        result = tracker.resolve_conflict(record_id, resolved_by="测试用户")
        assert result is True

    def test_get_trend_report(self, tracker):
        """测试获取趋势报告"""
        # 记录一些测试数据
        for i in range(10):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': f'ORD-TREND-{i:03d}',
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

        report = tracker.get_trend_report()
        assert 'total_conflicts' in report
        assert 'daily_stats' in report

    def test_get_department_stats(self, tracker):
        """测试获取科室维度统计"""
        # 记录一些测试数据
        departments = ['心内科', '神经内科', '内分泌科']
        for dept in departments:
            for i in range(3):
                record = {
                    'timestamp': datetime.now().isoformat(),
                    'order_id': f'ORD-{dept}-{i:03d}',
                    'department': dept,
                    'drug_code': 'N05AH03',
                    'drug_name': '奥氮平',
                    'conflict_type': 'drug_diagnosis',
                    'severity': 'high'
                }
                tracker.record_detection(record)

        stats = tracker.get_department_stats()
        assert len(stats) >= 3
        # 验证统计数据完整性（不依赖顺序）
        dept_totals = {s['department']: s['total'] for s in stats}
        assert dept_totals.get('心内科', 0) == 3
        assert dept_totals.get('神经内科', 0) == 3
        assert dept_totals.get('内分泌科', 0) == 3

    def test_get_drug_stats(self, tracker):
        """测试获取药品维度统计"""
        drugs = [('N05AH03', '奥氮平'), ('C10AA01', '辛伐他汀')]
        for drug_code, drug_name in drugs:
            for i in range(3):
                record = {
                    'timestamp': datetime.now().isoformat(),
                    'order_id': f'ORD-{drug_code}-{i:03d}',
                    'department': '心内科',
                    'drug_code': drug_code,
                    'drug_name': drug_name,
                    'conflict_type': 'drug_diagnosis',
                    'severity': 'high'
                }
                tracker.record_detection(record)

        stats = tracker.get_drug_stats()
        assert len(stats) >= 2

    def test_get_conflict_timeline(self, tracker):
        """测试获取特定医嘱的冲突时间线"""
        order_id = 'ORD-TIMELINE-001'
        for i in range(3):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': order_id,
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

        timeline = tracker.get_conflict_timeline(order_id)
        assert len(timeline) == 3

    def test_get_unresolved_conflicts(self, tracker):
        """测试获取未解决的冲突列表"""
        # 记录一些未解决的冲突
        for i in range(5):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': f'ORD-UNRESOLVED-{i:03d}',
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

        conflicts = tracker.get_unresolved_conflicts(limit=10)
        assert len(conflicts) == 5

    def test_get_conflict_hotspots(self, tracker):
        """测试获取冲突热点"""
        # 创建样本历史数据
        create_sample_history(tracker.db_path)

        hotspots = tracker.get_conflict_hotspots(days=7)
        assert 'peak_hours' in hotspots
        assert 'peak_departments' in hotspots
        assert 'peak_drugs' in hotspots

    def test_export_trend_csv(self, tracker):
        """测试导出趋势数据到CSV"""
        # 记录一些测试数据
        for i in range(5):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': f'ORD-EXPORT-{i:03d}',
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            csv_path = f.name

        try:
            tracker.export_trend_csv(csv_path)
            assert os.path.exists(csv_path)
            # 验证文件有内容
            with open(csv_path, 'r', encoding='utf-8-sig') as f:
                content = f.read()
                assert '日期' in content or 'date' in content.lower()
        finally:
            os.unlink(csv_path)

    def test_close(self, tracker):
        """测试关闭数据库连接"""
        tracker.close()
        # 应该没有异常

    def test_create_sample_history(self, temp_db):
        """测试创建样本历史数据"""
        create_sample_history(temp_db)
        tracker = HistoryTracker(temp_db)
        stats = tracker.get_department_stats()
        assert len(stats) > 0
        tracker.close()


class TestHistoryTrackerDateRange:
    """历史追踪器日期范围测试"""

    @pytest.fixture
    def temp_db(self):
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        yield db_path
        if os.path.exists(db_path):
            os.unlink(db_path)

    def test_get_trend_report_with_date_range(self, temp_db):
        """测试带日期范围的趋势报告"""
        tracker = HistoryTracker(temp_db)

        # 创建测试数据
        for i in range(10):
            record = {
                'timestamp': datetime.now().isoformat(),
                'order_id': f'ORD-DATE-{i:03d}',
                'department': '心内科',
                'drug_code': 'N05AH03',
                'drug_name': '奥氮平',
                'conflict_type': 'drug_diagnosis',
                'severity': 'high'
            }
            tracker.record_detection(record)

        start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        end_date = datetime.now().strftime('%Y-%m-%d')

        report = tracker.get_trend_report(start_date, end_date)
        assert report is not None
        tracker.close()


if __name__ == '__main__':
    pytest.main([__file__, '-v'])