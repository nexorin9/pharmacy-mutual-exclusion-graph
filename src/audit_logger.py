"""日志和审计模块 - 冲突检测的日志记录和审计追踪"""

import os
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from pathlib import Path
from collections import defaultdict
from logging.handlers import RotatingFileHandler


class AuditLogger:
    """审计日志记录器"""

    def __init__(
        self,
        log_file: str = "logs/audit.log",
        level: str = "INFO",
        max_bytes: int = 10485760,  # 10MB
        backup_count: int = 5
    ):
        self.log_file = log_file
        self.level = level
        self.max_bytes = max_bytes
        self.backup_count = backup_count

        # 确保日志目录存在
        log_dir = os.path.dirname(log_file)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

        # 配置日志
        self._setup_logger()

        # 内存中的审计记录
        self._audit_records: List[Dict[str, Any]] = []

    def _setup_logger(self) -> None:
        """设置日志记录器"""
        self.logger = logging.getLogger('AuditLogger')
        self.logger.setLevel(getattr(logging, self.level.upper(), logging.INFO))

        # 清除已有的处理器
        self.logger.handlers.clear()

        # 文件处理器（带轮转）
        handler = RotatingFileHandler(
            self.log_file,
            maxBytes=self.max_bytes,
            backupCount=self.backup_count,
            encoding='utf-8'
        )

        # 格式化
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)

        self.logger.addHandler(handler)

        # 同时输出到控制台
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

    def configure_logging(
        self,
        level: str = "INFO",
        log_file: Optional[str] = None,
        max_bytes: Optional[int] = None,
        backup_count: Optional[int] = None
    ) -> None:
        """重新配置日志参数"""
        if level:
            self.level = level
        if log_file:
            self.log_file = log_file
        if max_bytes:
            self.max_bytes = max_bytes
        if backup_count:
            self.backup_count = backup_count

        self._setup_logger()

    def log_detection(self, detection_record: Dict[str, Any]) -> None:
        """记录冲突检测"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'event_type': 'detection',
            'order_id': detection_record.get('order_id', ''),
            'patient_id': detection_record.get('patient_id', ''),
            'drug_code': detection_record.get('drug_code', ''),
            'conflict_type': detection_record.get('conflict_type', ''),
            'severity': detection_record.get('severity', ''),
            'description': detection_record.get('description', ''),
            'department': detection_record.get('department', ''),
            'doctor': detection_record.get('doctor', '')
        }

        self._audit_records.append(record)
        self.logger.info(f"Detection: {json.dumps(record, ensure_ascii=False)}")

    def log_conflict_resolution(
        self,
        conflict_id: str,
        resolution: Dict[str, Any]
    ) -> None:
        """记录冲突解决方案"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'event_type': 'resolution',
            'conflict_id': conflict_id,
            'resolution_type': resolution.get('type', ''),
            'resolved_by': resolution.get('resolved_by', ''),
            'notes': resolution.get('notes', ''),
            'outcome': resolution.get('outcome', '')
        }

        self._audit_records.append(record)
        self.logger.info(f"Resolution: {json.dumps(record, ensure_ascii=False)}")

    def log_config_change(
        self,
        change_type: str,
        old_value: Any,
        new_value: Any,
        changed_by: str = "system"
    ) -> None:
        """记录配置变更"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'event_type': 'config_change',
            'change_type': change_type,
            'old_value': str(old_value),
            'new_value': str(new_value),
            'changed_by': changed_by
        }

        self._audit_records.append(record)
        self.logger.info(f"Config Change: {json.dumps(record, ensure_ascii=False)}")

    def log_user_action(
        self,
        user: str,
        action: str,
        target: str = "",
        result: str = "success"
    ) -> None:
        """记录用户操作"""
        record = {
            'timestamp': datetime.now().isoformat(),
            'event_type': 'user_action',
            'user': user,
            'action': action,
            'target': target,
            'result': result
        }

        self._audit_records.append(record)
        self.logger.info(f"User Action: {json.dumps(record, ensure_ascii=False)}")

    def get_audit_trail(
        self,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        event_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """获取审计追踪记录"""
        records = self._audit_records

        # 按时间过滤
        if start_time:
            records = [r for r in records if r['timestamp'] >= start_time]
        if end_time:
            records = [r for r in records if r['timestamp'] <= end_time]

        # 按事件类型过滤
        if event_type:
            records = [r for r in records if r.get('event_type') == event_type]

        return records

    def get_audit_summary(self) -> Dict[str, Any]:
        """获取审计汇总统计"""
        total = len(self._audit_records)

        by_type: Dict[str, int] = defaultdict(int)
        by_severity: Dict[str, int] = defaultdict(int)

        for record in self._audit_records:
            event_type = record.get('event_type', 'unknown')
            by_type[event_type] += 1

            if 'severity' in record:
                severity = record.get('severity', 'unknown')
                by_severity[severity] += 1

        return {
            'total_records': total,
            'by_type': dict(by_type),
            'by_severity': dict(by_severity),
            'oldest_record': self._audit_records[0]['timestamp'] if self._audit_records else None,
            'newest_record': self._audit_records[-1]['timestamp'] if self._audit_records else None
        }

    def export_audit_report(self, output_path: str) -> bool:
        """导出审计报告到文件"""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'generated_at': datetime.now().isoformat(),
                    'summary': self.get_audit_summary(),
                    'records': self._audit_records
                }, f, ensure_ascii=False, indent=2)
            return True
        except Exception:
            return False

    def clear_old_records(self, days: int = 30) -> int:
        """清除超过指定天数的旧记录"""
        cutoff = (datetime.now() - timedelta(days=days)).isoformat()

        original_count = len(self._audit_records)
        self._audit_records = [
            r for r in self._audit_records if r['timestamp'] >= cutoff
        ]

        removed = original_count - len(self._audit_records)
        if removed > 0:
            self.logger.info(f"Cleared {removed} old audit records")

        return removed

    def get_conflicts_by_department(self) -> Dict[str, int]:
        """按科室统计冲突数量"""
        stats: Dict[str, int] = defaultdict(int)
        for record in self._audit_records:
            if record.get('event_type') == 'detection':
                dept = record.get('department', '未知')
                stats[dept] += 1
        return dict(stats)

    def get_conflicts_by_drug(self) -> Dict[str, int]:
        """按药品统计冲突数量"""
        stats: Dict[str, int] = defaultdict(int)
        for record in self._audit_records:
            if record.get('event_type') == 'detection':
                drug = record.get('drug_code', '未知')
                stats[drug] += 1
        return dict(stats)

    def get_conflicts_by_severity(self) -> Dict[str, int]:
        """按严重程度统计冲突数量"""
        stats: Dict[str, int] = defaultdict(int)
        for record in self._audit_records:
            if record.get('event_type') == 'detection':
                sev = record.get('severity', 'unknown')
                stats[sev] += 1
        return dict(stats)

    def search_records(self, keyword: str) -> List[Dict[str, Any]]:
        """搜索包含关键词的记录"""
        results = []
        keyword_lower = keyword.lower()
        for record in self._audit_records:
            record_str = json.dumps(record, ensure_ascii=False).lower()
            if keyword_lower in record_str:
                results.append(record)
        return results

    def get_daily_stats(self, days: int = 7) -> List[Dict[str, Any]]:
        """获取最近N天的每日统计"""
        daily_stats = []
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        for i in range(days):
            date = (today - timedelta(days=i)).date()
            date_str = date.isoformat()

            count = sum(
                1 for r in self._audit_records
                if r.get('timestamp', '').startswith(date_str) and r.get('event_type') == 'detection'
            )

            daily_stats.append({
                'date': date_str,
                'count': count
            })

        return daily_stats


class SimpleAuditLogger(AuditLogger):
    """简化版审计日志记录器（不依赖外部存储）"""

    def __init__(self, log_dir: str = "logs"):
        self.log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)

        super().__init__(
            log_file=os.path.join(log_dir, "audit.log"),
            level="INFO"
        )

    def log_detection(self, detection_record: Dict[str, Any]) -> None:
        """记录冲突检测到单独文件"""
        date_str = datetime.now().strftime('%Y-%m-%d')
        daily_file = os.path.join(self.log_dir, f"detection_{date_str}.json")

        record = {
            'timestamp': datetime.now().isoformat(),
            'order_id': detection_record.get('order_id', ''),
            'patient_id': detection_record.get('patient_id', ''),
            'drug_code': detection_record.get('drug_code', ''),
            'conflict_type': detection_record.get('conflict_type', ''),
            'severity': detection_record.get('severity', ''),
            'description': detection_record.get('description', ''),
            'department': detection_record.get('department', ''),
            'doctor': detection_record.get('doctor', '')
        }

        # 追加到每日文件
        try:
            with open(daily_file, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=False) + '\n')
        except Exception:
            pass

        super().log_detection(detection_record)