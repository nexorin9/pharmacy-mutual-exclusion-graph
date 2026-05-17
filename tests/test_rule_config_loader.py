"""测试规则配置加载器"""

import pytest
import json
import os
import tempfile
from pathlib import Path
import sys

# 添加项目根目录到 Python 路径（而不是 src/），以便使用 src.rule_config_loader 导入
project_root = str(Path(__file__).parent.parent)
sys.path.insert(0, project_root)

from src.rule_config_loader import RuleConfigLoader, create_default_rules_config
from src.exceptions import ConfigError, ValidationError


class TestRuleConfigLoader:
    """RuleConfigLoader 测试类"""

    @pytest.fixture
    def temp_config_file(self):
        """创建临时配置文件"""
        config = {
            "rules": [
                {
                    "id": "dd_001",
                    "type": "drug_diagnosis",
                    "enabled": True,
                    "priority": 2,
                    "drug_code": "N05AH03",
                    "drug_name": "奥氮平",
                    "diagnosis_code": "E11",
                    "diagnosis_name": "2型糖尿病",
                    "severity": "high",
                    "description": "奥氮平可能导致血糖升高"
                },
                {
                    "id": "dd_002",
                    "type": "drug_diagnosis",
                    "enabled": True,
                    "priority": 2,
                    "drug_code": "H02AB06",
                    "drug_name": "氢化可的松",
                    "diagnosis_code": "I80",
                    "diagnosis_name": "下肢静脉栓塞",
                    "severity": "high",
                    "description": "糖皮质激素可能加重血栓风险"
                },
                {
                    "id": "dt_001",
                    "type": "drug_test",
                    "enabled": True,
                    "priority": 2,
                    "drug_code": "C10AA01",
                    "drug_name": "辛伐他汀",
                    "test_code": "ALT",
                    "test_name": "谷丙转氨酶",
                    "severity": "high",
                    "description": "他汀类药物需监测肝功能"
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            temp_path = f.name
        yield temp_path
        os.unlink(temp_path)

    @pytest.fixture
    def invalid_config_file(self):
        """创建无效配置文件"""
        config = {
            "rules": [
                {
                    "id": "invalid_rule",
                    "type": "unknown_type",
                    "enabled": True
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            temp_path = f.name
        yield temp_path
        os.unlink(temp_path)

    def test_load_rules_from_config(self, temp_config_file):
        """测试从配置文件加载规则"""
        loader = RuleConfigLoader(temp_config_file)
        rules = loader.load_rules_from_config()
        assert len(rules) == 3
        assert rules[0]['id'] == 'dd_001'
        assert rules[0]['type'] == 'drug_diagnosis'

    def test_load_rules_file_not_found(self):
        """测试加载不存在的配置文件"""
        loader = RuleConfigLoader('/nonexistent/path/rules.json')
        with pytest.raises(ConfigError):
            loader.load_rules_from_config()

    def test_validate_rule_syntax_missing_fields(self):
        """测试规则验证 - 缺少必需字段"""
        loader = RuleConfigLoader()
        rule = {
            "id": "test_rule",
            "type": "drug_diagnosis"
            # 缺少 enabled 字段
        }
        with pytest.raises(ValidationError):
            loader.validate_rule_syntax(rule)

    def test_validate_rule_syntax_unknown_type(self):
        """测试规则验证 - 未知类型"""
        loader = RuleConfigLoader()
        rule = {
            "id": "test_rule",
            "type": "unknown_type",
            "enabled": True
        }
        with pytest.raises(ValidationError):
            loader.validate_rule_syntax(rule)

    def test_validate_drug_diagnosis_rule(self):
        """测试药品-诊断规则验证"""
        loader = RuleConfigLoader()
        rule = {
            "id": "dd_test",
            "type": "drug_diagnosis",
            "enabled": True,
            "drug_code": "N05AH03",
            "diagnosis_code": "E11"
        }
        assert loader.validate_rule_syntax(rule) is True

    def test_validate_drug_drug_rule(self):
        """测试药品-药品规则验证"""
        loader = RuleConfigLoader()
        rule = {
            "id": "dr_test",
            "type": "drug_drug",
            "enabled": True,
            "drug1_code": "N05AH03",
            "drug2_code": "A10BH01"
        }
        assert loader.validate_rule_syntax(rule) is True

    def test_validate_drug_drug_same_drug(self):
        """测试药品-药品规则验证 - 同药品"""
        loader = RuleConfigLoader()
        rule = {
            "id": "dr_test",
            "type": "drug_drug",
            "enabled": True,
            "drug1_code": "N05AH03",
            "drug2_code": "N05AH03"  # 同一种药品
        }
        with pytest.raises(ValidationError):
            loader.validate_rule_syntax(rule)

    def test_validate_drug_test_rule(self):
        """测试药品-检验指标规则验证"""
        loader = RuleConfigLoader()
        rule = {
            "id": "dt_test",
            "type": "drug_test",
            "enabled": True,
            "drug_code": "C10AA01",
            "test_code": "ALT"
        }
        assert loader.validate_rule_syntax(rule) is True

    def test_get_rule_by_id(self, temp_config_file):
        """测试根据ID获取规则"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()
        rule = loader.get_rule_by_id('dd_001')
        assert rule is not None
        assert rule['drug_code'] == 'N05AH03'

    def test_get_all_rules(self, temp_config_file):
        """测试获取所有规则"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()
        rules = loader.get_all_rules()
        assert len(rules) == 3

    def test_get_rules_by_type(self, temp_config_file):
        """测试按类型获取规则"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()
        diagnosis_rules = loader.get_rules_by_type('drug_diagnosis')
        assert len(diagnosis_rules) == 2

    def test_get_rule_count(self, temp_config_file):
        """测试规则统计"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()
        count = loader.get_rule_count()
        assert count['total'] == 3
        assert count['drug_diagnosis'] == 2
        assert count['drug_test'] == 1

    def test_export_rules_to_json(self, temp_config_file):
        """测试导出规则到JSON"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            export_path = f.name

        try:
            loader.export_rules_to_json(export_path)
            with open(export_path, 'r', encoding='utf-8') as f:
                exported = json.load(f)
            assert 'rules' in exported
            assert len(exported['rules']) == 3
        finally:
            os.unlink(export_path)

    def test_import_rules_from_json(self, temp_config_file):
        """测试从JSON导入规则"""
        loader = RuleConfigLoader(temp_config_file)
        loader.load_rules_from_config()

        # 创建一个新的导入文件
        new_rules = {
            "rules": [
                {
                    "id": "import_001",
                    "type": "drug_diagnosis",
                    "enabled": True,
                    "priority": 2,
                    "drug_code": "N06AX16",
                    "drug_name": "文拉法辛",
                    "diagnosis_code": "F32",
                    "diagnosis_name": "抑郁症",
                    "severity": "medium"
                }
            ]
        }
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(new_rules, f)
            import_path = f.name

        try:
            count = loader.import_rules_from_json(import_path)
            assert count == 1
            assert loader.get_rule_by_id('import_001') is not None
        finally:
            os.unlink(import_path)

    def test_create_default_rules_config(self):
        """测试创建默认规则配置"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            config_path = f.name

        try:
            create_default_rules_config(config_path)
            assert os.path.exists(config_path)

            loader = RuleConfigLoader(config_path)
            rules = loader.load_rules_from_config()
            assert len(rules) > 0
        finally:
            os.unlink(config_path)


class TestRuleTimeValidation:
    """规则时间有效性测试"""

    def test_rule_disabled_returns_false(self):
        """测试禁用的规则返回False"""
        loader = RuleConfigLoader()
        rule = {
            "id": "disabled_rule",
            "type": "drug_diagnosis",
            "enabled": False,
            "drug_code": "N05AH03",
            "diagnosis_code": "E11"
        }
        # _is_rule_active 会返回 False 因为 enabled=False
        assert loader._is_rule_active(rule) is False

    def test_rule_without_time_window(self):
        """测试没有时间窗口的规则"""
        loader = RuleConfigLoader()
        rule = {
            "id": "no_time_rule",
            "type": "drug_diagnosis",
            "enabled": True,
            "drug_code": "N05AH03",
            "diagnosis_code": "E11"
            # 没有 valid_period
        }
        assert loader._is_rule_active(rule) is True


class TestRulePriority:
    """规则优先级测试"""

    def test_default_priority_is_set(self):
        """测试默认优先级设置"""
        loader = RuleConfigLoader()
        rule = {
            "id": "priority_test",
            "type": "drug_diagnosis",
            "enabled": True,
            "drug_code": "N05AH03",
            "diagnosis_code": "E11"
            # 没有 priority 字段
        }
        # 不传入valid config，直接测试_parse_and_validate_rule
        config = {"rules": [rule]}
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(config, f)
            temp_path = f.name

        try:
            rules = loader.load_rules_from_config(temp_path)
            assert rules[0].get('priority') == 3  # 默认 MEDIUM
        finally:
            os.unlink(temp_path)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])