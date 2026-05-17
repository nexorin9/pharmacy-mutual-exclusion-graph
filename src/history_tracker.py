"""历史追踪和趋势分析模块 - 冲突检测历史数据的存储和趋势分析"""

import json
import logging
import os
import sqlite3
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from collections import defaultdict
from .exceptions import ConfigError, DataLoadError

logger = logging.getLogger(__name__)


class HistoryTracker:
    """历史追踪器 - 存储和管理冲突检测历史数据"""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or "data/history.db"
        self._conn: Optional[sqlite3.Connection] = None
        self._init_database()

    def _init_database(self) -> None:
        """初始化数据库和表结构"""
        os.makedirs(os.path.dirname(self.db_path) if os.path.dirname(self.db_path) else '.', exist_ok=True)

        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

        # 创建检测记录表
        cursor = self._conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS detection_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                order_id TEXT NOT NULL,
                patient_id TEXT,
                department TEXT,
                doctor TEXT,
                drug_code TEXT,
                drug_name TEXT,
                conflict_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                description TEXT,
                rule_id TEXT,
                resolved INTEGER DEFAULT 0,
                resolved_at TEXT,
                resolved_by TEXT
            )
        """)

        # 创建科室统计表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS department_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                department TEXT NOT NULL,
                total_orders INTEGER DEFAULT 0,
                total_conflicts INTEGER DEFAULT 0,
                critical_count INTEGER DEFAULT 0,
                high_count INTEGER DEFAULT 0,
                medium_count INTEGER DEFAULT 0,
                low_count INTEGER DEFAULT 0
            )
        """)

        # 创建药品统计表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS drug_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                drug_code TEXT NOT NULL,
                drug_name TEXT,
                total_orders INTEGER DEFAULT 0,
                total_conflicts INTEGER DEFAULT 0,
                conflict_rate REAL DEFAULT 0.0
            )
        """)

        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON detection_records(timestamp)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_order_id ON detection_records(order_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_department ON detection_records(department)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_drug_code ON detection_records(drug_code)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_severity ON detection_records(severity)")

        self._conn.commit()
        logger.info(f"历史数据库初始化完成: {self.db_path}")

    def record_detection(self, detection_record: Dict[str, Any], db_path: Optional[str] = None) -> int:
        """记录一条检测结果"""
        conn = self._get_connection(db_path)
        cursor = conn.cursor()

        timestamp = detection_record.get('timestamp', datetime.now().isoformat())
        order_id = detection_record.get('order_id', '')
        patient_id = detection_record.get('patient_id', '')
        department = detection_record.get('department', '')
        doctor = detection_record.get('doctor', '')
        drug_code = detection_record.get('drug_code', '')
        drug_name = detection_record.get('drug_name', '')
        conflict_type = detection_record.get('conflict_type', '')
        severity = detection_record.get('severity', 'medium')
        description = detection_record.get('description', '')
        rule_id = detection_record.get('rule_id', '')

        cursor.execute("""
            INSERT INTO detection_records
            (timestamp, order_id, patient_id, department, doctor, drug_code, drug_name,
             conflict_type, severity, description, rule_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (timestamp, order_id, patient_id, department, doctor, drug_code, drug_name,
              conflict_type, severity, description, rule_id))

        conn.commit()
        record_id = cursor.lastrowid
        logger.debug(f"记录检测结果: order_id={order_id}, conflict_type={conflict_type}")
        return record_id

    def resolve_conflict(self, record_id: int, resolved_by: str = "system") -> bool:
        """标记冲突为已解决"""
        if not self._conn:
            return False

        cursor = self._conn.cursor()
        cursor.execute("""
            UPDATE detection_records
            SET resolved = 1, resolved_at = ?, resolved_by = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), resolved_by, record_id))
        self._conn.commit()
        return cursor.rowcount > 0

    def get_trend_report(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        department: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取趋势报告"""
        if not self._conn:
            return {}

        cursor = self._conn.cursor()

        # 默认时间范围：最近30天
        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if not start_date:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

        # 构建查询条件
        conditions = ["timestamp >= ?", "timestamp <= ?"]
        params = [start_date, end_date + " 23:59:59"]

        if department:
            conditions.append("department = ?")
            params.append(department)

        where_clause = " AND ".join(conditions)

        # 按日期统计冲突
        cursor.execute(f"""
            SELECT DATE(timestamp) as date,
                   COUNT(*) as total,
                   SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical,
                   SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) as high,
                   SUM(CASE WHEN severity = 'medium' THEN 1 ELSE 0 END) as medium,
                   SUM(CASE WHEN severity = 'low' THEN 1 ELSE 0 END) as low
            FROM detection_records
            WHERE {where_clause}
            GROUP BY DATE(timestamp)
            ORDER BY date
        """, params)

        daily_stats = []
        for row in cursor.fetchall():
            daily_stats.append({
                'date': row['date'],
                'total': row['total'],
                'critical': row['critical'],
                'high': row['high'],
                'medium': row['medium'],
                'low': row['low']
            })

        # 按冲突类型统计
        cursor.execute(f"""
            SELECT conflict_type,
                   COUNT(*) as count,
                   AVG(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical_rate
            FROM detection_records
            WHERE {where_clause}
            GROUP BY conflict_type
        """, params)

        conflict_type_stats = []
        for row in cursor.fetchall():
            conflict_type_stats.append({
                'type': row['conflict_type'],
                'count': row['count'],
                'critical_rate': row['critical_rate']
            })

        # 计算总体趋势
        cursor.execute(f"""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN resolved = 1 THEN 1 ELSE 0 END) as resolved
            FROM detection_records
            WHERE {where_clause}
        """, params)

        overall = cursor.fetchone()

        return {
            'start_date': start_date,
            'end_date': end_date,
            'department': department,
            'daily_stats': daily_stats,
            'conflict_type_stats': conflict_type_stats,
            'total_conflicts': overall['total'],
            'resolved_count': overall['resolved'],
            'resolution_rate': overall['resolved'] / overall['total'] if overall['total'] > 0 else 0
        }

    def get_department_stats(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取科室维度统计"""
        if not self._conn:
            return []

        cursor = self._conn.cursor()

        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if not start_date:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

        # 使用 DATE() 函数处理 ISO 格式时间戳 (格式: 2026-05-18T10:30:45.123456)
        cursor.execute("""
            SELECT department,
                   COUNT(*) as total,
                   SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) as critical,
                   SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) as high,
                   SUM(CASE WHEN severity = 'medium' THEN 1 ELSE 0 END) as medium,
                   SUM(CASE WHEN severity = 'low' THEN 1 ELSE 0 END) as low,
                   SUM(CASE WHEN resolved = 1 THEN 1 ELSE 0 END) as resolved
            FROM detection_records
            WHERE DATE(timestamp) >= ? AND DATE(timestamp) <= ?
            GROUP BY department
            ORDER BY total DESC
        """, (start_date, end_date))

        stats = []
        for row in cursor.fetchall():
            stats.append({
                'department': row['department'] or '未知科室',
                'total': row['total'],
                'critical': row['critical'],
                'high': row['high'],
                'medium': row['medium'],
                'low': row['low'],
                'resolved': row['resolved'],
                'resolution_rate': row['resolved'] / row['total'] if row['total'] > 0 else 0
            })

        return stats

    def get_drug_stats(self, start_date: Optional[str] = None, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取药品维度统计"""
        if not self._conn:
            return []

        cursor = self._conn.cursor()

        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if not start_date:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

        cursor.execute("""
            SELECT drug_code,
                   drug_name,
                   COUNT(*) as total,
                   SUM(CASE WHEN severity IN ('critical', 'high') THEN 1 ELSE 0 END) as serious_conflicts,
                   SUM(CASE WHEN resolved = 1 THEN 1 ELSE 0 END) as resolved
            FROM detection_records
            WHERE DATE(timestamp) >= ? AND DATE(timestamp) <= ?
            GROUP BY drug_code, drug_name
            ORDER BY total DESC
            LIMIT 50
        """, (start_date, end_date + " 23:59:59"))

        stats = []
        for row in cursor.fetchall():
            stats.append({
                'drug_code': row['drug_code'],
                'drug_name': row['drug_name'] or row['drug_code'],
                'total': row['total'],
                'serious_conflicts': row['serious_conflicts'],
                'resolved': row['resolved'],
                'resolution_rate': row['resolved'] / row['total'] if row['total'] > 0 else 0
            })

        return stats

    def export_trend_csv(self, output_path: str, start_date: Optional[str] = None, end_date: Optional[str] = None) -> None:
        """导出趋势数据到CSV"""
        if not self._conn:
            return

        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if not start_date:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

        trend_report = self.get_trend_report(start_date, end_date)

        import csv
        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)

            # 写入每日统计
            writer.writerow(['日期', '总冲突数', '严重', '高', '中', '低'])
            for day in trend_report.get('daily_stats', []):
                writer.writerow([
                    day['date'],
                    day['total'],
                    day['critical'],
                    day['high'],
                    day['medium'],
                    day['low']
                ])

            writer.writerow([])

            # 写入冲突类型统计
            writer.writerow(['冲突类型', '数量', '严重率'])
            for ct in trend_report.get('conflict_type_stats', []):
                writer.writerow([
                    ct['type'],
                    ct['count'],
                    f"{ct['critical_rate']:.2%}"
                ])

        logger.info(f"趋势数据已导出到 {output_path}")

    def get_conflict_timeline(self, order_id: str) -> List[Dict[str, Any]]:
        """获取特定医嘱的冲突时间线"""
        if not self._conn:
            return []

        cursor = self._conn.cursor()
        cursor.execute("""
            SELECT * FROM detection_records
            WHERE order_id = ?
            ORDER BY timestamp
        """, (order_id,))

        timeline = []
        for row in cursor.fetchall():
            timeline.append(dict(row))

        return timeline

    def get_unresolved_conflicts(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取未解决的冲突列表"""
        if not self._conn:
            return []

        cursor = self._conn.cursor()
        cursor.execute("""
            SELECT * FROM detection_records
            WHERE resolved = 0
            ORDER BY timestamp DESC
            LIMIT ?
        """, (limit,))

        conflicts = []
        for row in cursor.fetchall():
            conflicts.append(dict(row))

        return conflicts

    def get_conflict_hotspots(self, days: int = 7) -> Dict[str, Any]:
        """获取冲突热点（高发时段/科室/药品）"""
        if not self._conn:
            return {}

        cursor = self._conn.cursor()
        start_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

        # 高发时段
        cursor.execute("""
            SELECT strftime('%H', timestamp) as hour,
                   COUNT(*) as count
            FROM detection_records
            WHERE timestamp >= ?
            GROUP BY hour
            ORDER BY count DESC
            LIMIT 5
        """, (start_date,))

        peak_hours = [{'hour': row['hour'], 'count': row['count']} for row in cursor.fetchall()]

        # 高发科室
        cursor.execute("""
            SELECT department, COUNT(*) as count
            FROM detection_records
            WHERE timestamp >= ?
            GROUP BY department
            ORDER BY count DESC
            LIMIT 5
        """, (start_date,))

        peak_departments = [{'department': row['department'] or '未知', 'count': row['count']} for row in cursor.fetchall()]

        # 高发药品
        cursor.execute("""
            SELECT drug_code, drug_name, COUNT(*) as count
            FROM detection_records
            WHERE timestamp >= ?
            GROUP BY drug_code
            ORDER BY count DESC
            LIMIT 5
        """, (start_date,))

        peak_drugs = [{'drug_code': row['drug_code'], 'drug_name': row['drug_name'] or row['drug_code'], 'count': row['count']} for row in cursor.fetchall()]

        return {
            'period_days': days,
            'peak_hours': peak_hours,
            'peak_departments': peak_departments,
            'peak_drugs': peak_drugs
        }

    def _get_connection(self, db_path: Optional[str] = None) -> sqlite3.Connection:
        """获取数据库连接"""
        if db_path and db_path != self.db_path:
            conn = sqlite3.connect(db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            return conn
        return self._conn

    def close(self) -> None:
        """关闭数据库连接"""
        if self._conn:
            self._conn.close()
            self._conn = None

    def __del__(self):
        self.close()


def create_sample_history(db_path: str = "data/history.db") -> None:
    """创建样例历史数据用于测试"""
    tracker = HistoryTracker(db_path)

    # 生成最近30天的样本数据
    departments = ['心内科', '神经内科', '内分泌科', '消化内科', '呼吸内科']
    drugs = [
        ('N05AH03', '奥氮平'),
        ('C10AA01', '辛伐他汀'),
        ('A10BH01', '西格列汀'),
        ('H02AB06', '氢化可的松'),
        ('M01AH01', '塞来昔布')
    ]
    conflict_types = ['drug_diagnosis', 'drug_drug', 'drug_test']
    severities = ['critical', 'high', 'medium', 'low']

    import random
    random.seed(42)

    for day_offset in range(30):
        date = datetime.now() - timedelta(days=day_offset)
        # 每天生成5-15条记录
        for _ in range(random.randint(5, 15)):
            hour = random.randint(8, 18)
            minute = random.randint(0, 59)
            timestamp = date.replace(hour=hour, minute=minute).strftime('%Y-%m-%d %H:%M:%S')

            drug_code, drug_name = random.choice(drugs)
            conflict_type = random.choice(conflict_types)
            severity = random.choice(severities)

            record = {
                'timestamp': timestamp,
                'order_id': f'ORD-{date.strftime("%Y%m%d")}-{random.randint(1000, 9999)}',
                'patient_id': f'P{random.randint(10000, 99999)}',
                'department': random.choice(departments),
                'doctor': f'医生{random.randint(1, 20)}',
                'drug_code': drug_code,
                'drug_name': drug_name,
                'conflict_type': conflict_type,
                'severity': severity,
                'description': f'{drug_name}相关的{conflict_type}冲突',
                'rule_id': f'rule_{random.randint(1, 20)}'
            }

            tracker.record_detection(record)

    tracker.close()
    logger.info(f"样例历史数据已创建: {db_path}")