"""白名单管理模块 - 允许特定科室/医生/药品组合绕过互斥检测"""

import json
import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path

from .exceptions import ValidationError, ConfigError
from .audit_logger import AuditLogger

logger = logging.getLogger(__name__)


class WhitelistEntry:
    """白名单条目"""

    def __init__(
        self,
        drug_code: str,
        conflict_type: str,
        department: str = "*",
        doctor: str = "*",
        reason: str = "",
        approved_by: str = "system",
        entry_id: Optional[str] = None,
        created_at: Optional[str] = None,
        expires_at: Optional[str] = None,
        enabled: bool = True
    ):
        self.entry_id = entry_id or str(uuid.uuid4())[:8]
        self.drug_code = drug_code
        self.conflict_type = conflict_type
        self.department = department
        self.doctor = doctor
        self.reason = reason
        self.approved_by = approved_by
        self.created_at = created_at or datetime.now().isoformat()
        self.expires_at = expires_at
        self.enabled = enabled

    def is_expired(self) -> bool:
        """检查是否已过期"""
        if not self.expires_at:
            return False
        return datetime.now().isoformat() > self.expires_at

    def is_active(self) -> bool:
        """检查是否有效（未过期且启用）"""
        return self.enabled and not self.is_expired()

    def matches_order(self, order: Dict[str, Any]) -> bool:
        """检查订单是否匹配此白名单条目"""
        if not self.is_active():
            return False

        # 检查科室
        if self.department != "*":
            order_dept = order.get('department', '')
            if order_dept and order_dept != self.department:
                return False

        # 检查医生
        if self.doctor != "*":
            order_doctor = order.get('doctor', '')
            if order_doctor and order_doctor != self.doctor:
                return False

        # 检查药品编码
        if self.drug_code != "*" and order.get('drug_code', '') != self.drug_code:
            return False

        return True

    def matches_conflict(self, conflict: Dict[str, Any]) -> bool:
        """检查冲突是否匹配此白名单条目"""
        if not self.is_active():
            return False

        # 检查冲突类型
        if self.conflict_type != "*":
            conflict_type = conflict.get('conflict_type', '')
            if conflict_type != self.conflict_type:
                return False

        # 检查药品编码
        if self.drug_code != "*":
            drug_code = conflict.get('drug_code', '')
            if drug_code != self.drug_code:
                return False

        return True

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'entry_id': self.entry_id,
            'drug_code': self.drug_code,
            'conflict_type': self.conflict_type,
            'department': self.department,
            'doctor': self.doctor,
            'reason': self.reason,
            'approved_by': self.approved_by,
            'created_at': self.created_at,
            'expires_at': self.expires_at,
            'enabled': self.enabled
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'WhitelistEntry':
        """从字典创建"""
        return cls(
            entry_id=data.get('entry_id'),
            drug_code=data['drug_code'],
            conflict_type=data['conflict_type'],
            department=data.get('department', '*'),
            doctor=data.get('doctor', '*'),
            reason=data.get('reason', ''),
            approved_by=data.get('approved_by', 'system'),
            created_at=data.get('created_at'),
            expires_at=data.get('expires_at'),
            enabled=data.get('enabled', True)
        )


class WhitelistManager:
    """白名单管理器"""

    def __init__(
        self,
        storage_path: Optional[str] = None,
        audit_logger: Optional[AuditLogger] = None
    ):
        self.storage_path = storage_path
        self.audit_logger = audit_logger
        self._entries: Dict[str, WhitelistEntry] = {}
        self._approval_required = True  # 白名单变更需审批

        if storage_path:
            self._load_entries()

    def _load_entries(self) -> None:
        """从文件加载白名单条目"""
        if not self.storage_path:
            return

        path = Path(self.storage_path)
        if not path.exists():
            return

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for entry_data in data.get('entries', []):
                    entry = WhitelistEntry.from_dict(entry_data)
                    self._entries[entry.entry_id] = entry
            logger.info(f"Loaded {len(self._entries)} whitelist entries from {self.storage_path}")
        except Exception as e:
            logger.warning(f"Failed to load whitelist entries: {e}")

    def _save_entries(self) -> None:
        """保存白名单条目到文件"""
        if not self.storage_path:
            return

        try:
            path = Path(self.storage_path)
            path.parent.mkdir(parents=True, exist_ok=True)

            with open(path, 'w', encoding='utf-8') as f:
                json.dump({
                    'updated_at': datetime.now().isoformat(),
                    'entries': [entry.to_dict() for entry in self._entries.values()]
                }, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved {len(self._entries)} whitelist entries to {self.storage_path}")
        except Exception as e:
            logger.error(f"Failed to save whitelist entries: {e}")

    def add_whitelist_entry(
        self,
        drug_code: str,
        conflict_type: str,
        department: str = "*",
        doctor: str = "*",
        reason: str = "",
        approved_by: str = "system",
        expires_at: Optional[str] = None,
        require_approval: bool = True
    ) -> WhitelistEntry:
        """添加白名单条目"""
        # 验证冲突类型
        valid_types = ['drug_diagnosis', 'drug_drug', 'drug_test', '*']
        if conflict_type not in valid_types:
            raise ValidationError(
                message=f"无效的冲突类型: {conflict_type}",
                field='conflict_type',
                value=conflict_type
            )

        # 创建条目
        entry = WhitelistEntry(
            drug_code=drug_code,
            conflict_type=conflict_type,
            department=department,
            doctor=doctor,
            reason=reason,
            approved_by=approved_by,
            expires_at=expires_at
        )

        # 如果需要审批，标记为未启用
        if require_approval and self._approval_required:
            entry.enabled = False
            logger.info(f"Whitelist entry {entry.entry_id} created but requires approval")

        self._entries[entry.entry_id] = entry
        self._save_entries()

        # 记录审计日志
        if self.audit_logger:
            self.audit_logger.log_user_action(
                user=approved_by,
                action='add_whitelist',
                target=f"entry:{entry.entry_id}",
                result='success' if entry.enabled else 'pending_approval'
            )

        logger.info(f"Added whitelist entry: {entry.entry_id} for drug {drug_code}")
        return entry

    def check_whitelist(
        self,
        order: Dict[str, Any],
        conflict: Dict[str, Any]
    ) -> bool:
        """检查订单和冲突是否匹配白名单"""
        for entry in self._entries.values():
            if entry.matches_order(order) and entry.matches_conflict(conflict):
                logger.info(
                    f"Order {order.get('order_id')} conflict matched whitelist entry {entry.entry_id}"
                )
                return True
        return False

    def remove_whitelist_entry(self, entry_id: str, removed_by: str = "system") -> bool:
        """移除白名单条目"""
        if entry_id not in self._entries:
            return False

        entry = self._entries[entry_id]
        del self._entries[entry_id]
        self._save_entries()

        # 记录审计日志
        if self.audit_logger:
            self.audit_logger.log_user_action(
                user=removed_by,
                action='remove_whitelist',
                target=f"entry:{entry_id}",
                result='success'
            )

        logger.info(f"Removed whitelist entry: {entry_id}")
        return True

    def get_whitelist_entries(
        self,
        enabled_only: bool = False,
        include_expired: bool = False
    ) -> List[Dict[str, Any]]:
        """获取白名单条目列表"""
        entries = []
        for entry in self._entries.values():
            if enabled_only and not entry.is_active():
                continue
            if not include_expired and entry.is_expired():
                continue
            entries.append(entry.to_dict())
        return entries

    def approve_entry(self, entry_id: str, approved_by: str) -> bool:
        """审批通过白名单条目"""
        if entry_id not in self._entries:
            return False

        entry = self._entries[entry_id]
        entry.enabled = True
        self._save_entries()

        # 记录审计日志
        if self.audit_logger:
            self.audit_logger.log_config_change(
                change_type='whitelist_approval',
                old_value='disabled',
                new_value='enabled',
                changed_by=approved_by
            )

        logger.info(f"Approved whitelist entry: {entry_id} by {approved_by}")
        return True

    def reject_entry(self, entry_id: str, rejected_by: str) -> bool:
        """拒绝白名单条目"""
        return self.remove_whitelist_entry(entry_id, rejected_by)

    def enable_entry(self, entry_id: str, enabled: bool = True) -> bool:
        """启用/禁用白名单条目"""
        if entry_id not in self._entries:
            return False

        entry = self._entries[entry_id]
        entry.enabled = enabled
        self._save_entries()

        logger.info(f"{'Enabled' if enabled else 'Disabled'} whitelist entry: {entry_id}")
        return True

    def get_entry(self, entry_id: str) -> Optional[Dict[str, Any]]:
        """获取指定白名单条目"""
        entry = self._entries.get(entry_id)
        return entry.to_dict() if entry else None

    def get_stats(self) -> Dict[str, Any]:
        """获取白名单统计信息"""
        total = len(self._entries)
        active = sum(1 for e in self._entries.values() if e.is_active())
        pending = sum(1 for e in self._entries.values() if not e.enabled)
        expired = sum(1 for e in self._entries.values() if e.is_expired())

        by_type: Dict[str, int] = {}
        for entry in self._entries.values():
            ct = entry.conflict_type
            by_type[ct] = by_type.get(ct, 0) + 1

        return {
            'total_entries': total,
            'active_entries': active,
            'pending_approval': pending,
            'expired_entries': expired,
            'by_conflict_type': by_type
        }

    def export_to_json(self, output_path: str) -> bool:
        """导出白名单到JSON文件"""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'exported_at': datetime.now().isoformat(),
                    'entries': [entry.to_dict() for entry in self._entries.values()]
                }, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"Failed to export whitelist: {e}")
            return False

    def import_from_json(self, input_path: str, merge: bool = True) -> int:
        """从JSON文件导入白名单"""
        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            imported = 0
            if not merge:
                self._entries.clear()

            for entry_data in data.get('entries', []):
                entry = WhitelistEntry.from_dict(entry_data)
                self._entries[entry.entry_id] = entry
                imported += 1

            self._save_entries()
            logger.info(f"Imported {imported} whitelist entries from {input_path}")
            return imported
        except Exception as e:
            logger.error(f"Failed to import whitelist: {e}")
            return 0

    def clear_all(self, cleared_by: str = "system") -> int:
        """清除所有白名单条目"""
        count = len(self._entries)
        self._entries.clear()
        self._save_entries()

        # 记录审计日志
        if self.audit_logger:
            self.audit_logger.log_user_action(
                user=cleared_by,
                action='clear_whitelist',
                target='all_entries',
                result='success'
            )

        logger.info(f"Cleared {count} whitelist entries")
        return count