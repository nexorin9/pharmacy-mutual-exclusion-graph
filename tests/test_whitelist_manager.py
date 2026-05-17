"""白名单管理器测试"""

import pytest
import json
import tempfile
import os
from pathlib import Path
from datetime import datetime, timedelta

from src.whitelist_manager import WhitelistManager, WhitelistEntry
from src.audit_logger import SimpleAuditLogger


class TestWhitelistEntry:
    """白名单条目测试"""

    def test_create_entry(self):
        """测试创建白名单条目"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            doctor="张三",
            reason="临床需要"
        )
        assert entry.drug_code == "D001"
        assert entry.conflict_type == "drug_diagnosis"
        assert entry.department == "内科"
        assert entry.doctor == "张三"
        assert entry.reason == "临床需要"
        assert entry.enabled is True

    def test_entry_expiry(self):
        """测试条目过期"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis"
        )
        # 无过期时间
        assert not entry.is_expired()

        # 未来过期时间
        entry.expires_at = (datetime.now() + timedelta(days=1)).isoformat()
        assert not entry.is_expired()

        # 过去过期时间
        entry.expires_at = (datetime.now() - timedelta(days=1)).isoformat()
        assert entry.is_expired()

    def test_entry_active(self):
        """测试条目激活状态"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            enabled=True
        )
        entry.expires_at = (datetime.now() - timedelta(days=1)).isoformat()
        assert not entry.is_active()

        entry.expires_at = None
        entry.enabled = False
        assert not entry.is_active()

        entry.enabled = True
        assert entry.is_active()

    def test_matches_order(self):
        """测试订单匹配"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            doctor="张三"
        )

        order = {
            'order_id': 'O001',
            'department': '内科',
            'doctor': '张三',
            'drug_code': 'D001'
        }
        assert entry.matches_order(order)

        # 科室不匹配
        order['department'] = '外科'
        assert not entry.matches_order(order)

        # 通配符匹配
        entry.department = "*"
        entry.doctor = "*"
        assert entry.matches_order(order)

    def test_matches_conflict(self):
        """测试冲突匹配"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis"
        )

        conflict = {
            'conflict_type': 'drug_diagnosis',
            'drug_code': 'D001'
        }
        assert entry.matches_conflict(conflict)

        conflict['conflict_type'] = 'drug_drug'
        assert not entry.matches_conflict(conflict)

    def test_to_dict_from_dict(self):
        """测试字典转换"""
        entry = WhitelistEntry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            reason="临床需要"
        )
        data = entry.to_dict()
        assert data['drug_code'] == "D001"

        entry2 = WhitelistEntry.from_dict(data)
        assert entry2.drug_code == entry.drug_code
        assert entry2.conflict_type == entry.conflict_type


class TestWhitelistManager:
    """白名单管理器测试"""

    def test_create_manager(self):
        """测试创建管理器"""
        manager = WhitelistManager()
        assert len(manager._entries) == 0

    def test_add_entry(self):
        """测试添加白名单条目"""
        manager = WhitelistManager()
        entry = manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            reason="临床需要"
        )
        assert entry.drug_code == "D001"
        assert len(manager._entries) == 1

    def test_add_invalid_conflict_type(self):
        """测试添加无效冲突类型"""
        from src.exceptions import ValidationError

        manager = WhitelistManager()
        with pytest.raises(ValidationError):
            manager.add_whitelist_entry(
                drug_code="D001",
                conflict_type="invalid_type"
            )

    def test_check_whitelist(self):
        """测试检查白名单"""
        manager = WhitelistManager()
        manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            require_approval=False
        )

        order = {
            'order_id': 'O001',
            'department': '内科',
            'doctor': '张三',
            'drug_code': 'D001'
        }
        conflict = {
            'conflict_type': 'drug_diagnosis',
            'drug_code': 'D001'
        }
        assert manager.check_whitelist(order, conflict)

        # 不匹配的订单
        order['department'] = '外科'
        assert not manager.check_whitelist(order, conflict)

    def test_remove_entry(self):
        """测试移除白名单条目"""
        manager = WhitelistManager()
        entry = manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            require_approval=False
        )
        assert len(manager._entries) == 1

        result = manager.remove_whitelist_entry(entry.entry_id)
        assert result is True
        assert len(manager._entries) == 0

    def test_get_entries(self):
        """测试获取白名单条目列表"""
        manager = WhitelistManager()
        manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            require_approval=False
        )
        manager.add_whitelist_entry(
            drug_code="D002",
            conflict_type="drug_drug",
            department="外科",
            require_approval=False
        )

        entries = manager.get_whitelist_entries()
        assert len(entries) == 2

        entries = manager.get_whitelist_entries(enabled_only=True)
        assert len(entries) == 2

    def test_enable_disable_entry(self):
        """测试启用/禁用条目"""
        manager = WhitelistManager()
        entry = manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            require_approval=False
        )
        assert entry.enabled is True

        manager.enable_entry(entry.entry_id, False)
        assert manager._entries[entry.entry_id].enabled is False

        manager.enable_entry(entry.entry_id, True)
        assert manager._entries[entry.entry_id].enabled is True

    def test_expired_entry_not_active(self):
        """测试过期条目不激活"""
        manager = WhitelistManager()
        entry = manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            expires_at=(datetime.now() - timedelta(days=1)).isoformat(),
            require_approval=False
        )
        assert not entry.is_active()

    def test_stats(self):
        """测试统计信息"""
        manager = WhitelistManager()
        manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            require_approval=False
        )
        manager.add_whitelist_entry(
            drug_code="D002",
            conflict_type="drug_drug",
            department="外科",
            require_approval=False
        )

        stats = manager.get_stats()
        assert stats['total_entries'] == 2
        assert stats['active_entries'] == 2
        assert 'drug_diagnosis' in stats['by_conflict_type']

    def test_import_export(self):
        """测试导入导出"""
        manager = WhitelistManager()
        manager.add_whitelist_entry(
            drug_code="D001",
            conflict_type="drug_diagnosis",
            department="内科",
            require_approval=False
        )

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            export_path = f.name

        try:
            # 导出
            result = manager.export_to_json(export_path)
            assert result is True

            # 导入到新管理器
            manager2 = WhitelistManager()
            imported = manager2.import_from_json(export_path)
            assert imported == 1
            assert len(manager2._entries) == 1
        finally:
            os.unlink(export_path)

    def test_whitelist_with_audit_logger(self):
        """测试带审计日志的白名单"""
        import tempfile
        tmpdir = tempfile.mkdtemp()
        try:
            log_dir = os.path.join(tmpdir, 'logs')
            audit_logger = SimpleAuditLogger(log_dir=log_dir)

            manager = WhitelistManager(audit_logger=audit_logger)
            manager.add_whitelist_entry(
                drug_code="D001",
                conflict_type="drug_diagnosis",
                department="内科",
                approved_by="admin",
                require_approval=False
            )

            # 验证审计日志被调用
            assert len(audit_logger._audit_records) > 0
        finally:
            import shutil
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_wildcard_matching(self):
        """测试通配符匹配"""
        manager = WhitelistManager()
        manager.add_whitelist_entry(
            drug_code="*",
            conflict_type="drug_diagnosis",
            department="内科",
            require_approval=False
        )

        order = {
            'order_id': 'O001',
            'department': '内科',
            'doctor': '任意医生',
            'drug_code': 'D001'
        }
        conflict = {
            'conflict_type': 'drug_diagnosis',
            'drug_code': 'D001'
        }
        assert manager.check_whitelist(order, conflict)