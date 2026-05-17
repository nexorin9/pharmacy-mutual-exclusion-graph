"""配置化规则加载模块 - 支持通过配置文件管理互斥规则"""

import json
import logging
import os
from datetime import datetime, time
from typing import Dict, List, Optional, Any, Callable
from pathlib import Path
from .exceptions import ConfigError, ValidationError

logger = logging.getLogger(__name__)


class RuleConfigLoader:
    """规则配置加载器"""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self._rules: Dict[str, Any] = {}
        self._last_modified: Optional[float] = None
        self._rule_validators = self._init_rule_validators()

    def _init_rule_validators(self) -> Dict[str, Callable]:
        """初始化规则验证器"""
        return {
            'drug_diagnosis': self._validate_drug_diagnosis_rule,
            'drug_drug': self._validate_drug_drug_rule,
            'drug_test': self._validate_drug_test_rule,
        }

    def load_rules_from_config(self, config_path: Optional[str] = None) -> List[Dict[str, Any]]:
        """从配置文件加载规则"""
        path = config_path or self.config_path
        if not path:
            raise ConfigError(message="未指定配置文件路径", config_key="config_path")

        if not os.path.exists(path):
            raise ConfigError(message=f"配置文件不存在: {path}", config_key=path)

        try:
            with open(path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            rules = config.get('rules', [])
            if not rules:
                logger.warning(f"配置文件 {path} 中未找到规则")
                return []

            # 验证并解析每条规则
            loaded_rules = []
            for rule in rules:
                validated_rule = self._parse_and_validate_rule(rule)
                if validated_rule:
                    loaded_rules.append(validated_rule)
                    self._rules[validated_rule['id']] = validated_rule

            self._last_modified = os.path.getmtime(path)
            logger.info(f"成功加载 {len(loaded_rules)} 条规则")
            return loaded_rules

        except json.JSONDecodeError as e:
            raise ValidationError(
                    message=f"规则配置文件JSON格式错误: {path}",
                    field="json",
                    value=str(e)
                )
        except Exception as e:
            raise ConfigError(message=f"加载规则配置失败: {path}", cause=e)

    def reload_rules(self) -> List[Dict[str, Any]]:
        """热重载规则（检查文件变更）"""
        if not self.config_path:
            raise ConfigError(message="未设置配置文件路径，无法热重载")

        current_mtime = os.path.getmtime(self.config_path)
        if self._last_modified and current_mtime <= self._last_modified:
            logger.debug("配置文件未变更，跳过热重载")
            return list(self._rules.values())

        logger.info("检测到配置文件变更，执行热重载")
        self._rules.clear()
        return self.load_rules_from_config(self.config_path)

    def validate_rule_syntax(self, rule_json: Dict[str, Any]) -> bool:
        """验证规则语法是否正确"""
        required_fields = ['id', 'type', 'enabled']
        for field in required_fields:
            if field not in rule_json:
                raise ValidationError(
                    message=f"规则缺少必需字段: {field}",
                    field=field,
                    value=str(rule_json)
                )

        rule_type = rule_json.get('type')
        if rule_type not in self._rule_validators:
            raise ValidationError(
                message=f"未知的规则类型: {rule_type}",
                field='type',
                value=rule_type
            )

        validator = self._rule_validators[rule_type]
        return validator(rule_json)

    def _parse_and_validate_rule(self, rule: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """解析并验证单条规则"""
        try:
            # 基础验证
            if not self.validate_rule_syntax(rule):
                return None

            rule_type = rule.get('type')

            # 检查时间有效性
            if not self._is_rule_active(rule):
                logger.debug(f"规则 {rule.get('id')} 当前不在有效时间段内")
                return None

            # 类型特定验证和字段补充
            parsed_rule = rule.copy()

            # 设置默认优先级
            if 'priority' not in parsed_rule:
                parsed_rule['priority'] = 3  # MEDIUM

            # 添加元数据
            parsed_rule['_loaded_at'] = datetime.now().isoformat()
            parsed_rule['_source'] = self.config_path

            return parsed_rule

        except ValidationError:
            raise
        except Exception as e:
            logger.warning(f"解析规则失败: {rule.get('id', 'unknown')}, 错误: {e}")
            return None

    def _is_rule_active(self, rule: Dict[str, Any]) -> bool:
        """检查规则是否在有效时间窗口内"""
        if not rule.get('enabled', True):
            return False

        # 检查有效时间窗口
        valid_period = rule.get('valid_period')
        if not valid_period:
            return True

        now = datetime.now()
        current_time = now.time()

        # 解析开始时间
        start_time_str = valid_period.get('start_time')
        if start_time_str:
            start_time = datetime.strptime(start_time_str, "%H:%M").time()
            if current_time < start_time:
                return False

        # 解析结束时间
        end_time_str = valid_period.get('end_time')
        if end_time_str:
            end_time = datetime.strptime(end_time_str, "%H:%M").time()
            if current_time > end_time:
                return False

        # 检查日期限制
        valid_days = valid_period.get('valid_days')
        if valid_days:
            weekday = now.weekday()  # 0=Monday, 6=Sunday
            if weekday not in valid_days:
                return False

        return True

    def _validate_drug_diagnosis_rule(self, rule: Dict[str, Any]) -> bool:
        """验证药品-诊断规则"""
        required = ['drug_code', 'diagnosis_code']
        for field in required:
            if field not in rule:
                raise ValidationError(
                    message=f"药品-诊断规则缺少必需字段: {field}",
                    field=field,
                    value=str(rule)
                )
        return True

    def _validate_drug_drug_rule(self, rule: Dict[str, Any]) -> bool:
        """验证药品-药品规则"""
        required = ['drug1_code', 'drug2_code']
        for field in required:
            if field not in rule:
                raise ValidationError(
                    message=f"药品-药品规则缺少必需字段: {field}",
                    field=field,
                    value=str(rule)
                )
        # 确保不是同一种药品
        if rule.get('drug1_code') == rule.get('drug2_code'):
            raise ValidationError(
                message="药品-药品规则不能指向同一药品",
                field="drug1_code/drug2_code",
                value=str(rule)
            )
        return True

    def _validate_drug_test_rule(self, rule: Dict[str, Any]) -> bool:
        """验证药品-检验指标规则"""
        required = ['drug_code', 'test_code']
        for field in required:
            if field not in rule:
                raise ValidationError(
                    message=f"药品-检验指标规则缺少必需字段: {field}",
                    field=field,
                    value=str(rule)
                )
        return True

    def get_rule_by_id(self, rule_id: str) -> Optional[Dict[str, Any]]:
        """根据ID获取规则"""
        return self._rules.get(rule_id)

    def get_all_rules(self) -> List[Dict[str, Any]]:
        """获取所有已加载的规则"""
        return list(self._rules.values())

    def get_rules_by_type(self, rule_type: str) -> List[Dict[str, Any]]:
        """获取指定类型的所有规则"""
        return [r for r in self._rules.values() if r.get('type') == rule_type]

    def get_active_rules(self) -> List[Dict[str, Any]]:
        """获取当前时间窗口内有效的所有规则"""
        active_rules = []
        for rule in self._rules.values():
            if self._is_rule_active(rule):
                active_rules.append(rule)
        return active_rules

    def get_rule_count(self) -> Dict[str, int]:
        """获取规则统计"""
        rules = list(self._rules.values())
        return {
            'total': len(rules),
            'drug_diagnosis': len([r for r in rules if r.get('type') == 'drug_diagnosis']),
            'drug_drug': len([r for r in rules if r.get('type') == 'drug_drug']),
            'drug_test': len([r for r in rules if r.get('type') == 'drug_test']),
            'active': len(self.get_active_rules()),
            'disabled': len([r for r in rules if not r.get('enabled', True)])
        }

    def export_rules_to_json(self, output_path: str) -> None:
        """导出规则到JSON文件"""
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({
                'rules': list(self._rules.values()),
                'exported_at': datetime.now().isoformat()
            }, f, ensure_ascii=False, indent=2)
        logger.info(f"规则已导出到 {output_path}")

    def import_rules_from_json(self, import_path: str, merge: bool = True) -> int:
        """从JSON文件导入规则"""
        with open(import_path, 'r', encoding='utf-8') as f:
            imported = json.load(f)

        rules = imported.get('rules', [])
        if not merge:
            self._rules.clear()

        count = 0
        for rule in rules:
            validated = self._parse_and_validate_rule(rule)
            if validated:
                self._rules[validated['id']] = validated
                count += 1

        logger.info(f"成功导入 {count} 条规则")
        return count


def create_default_rules_config(output_path: str) -> None:
    """创建默认规则配置文件"""
    default_rules = {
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
                "description": "奥氮平可能导致血糖升高，糖尿病患者慎用",
                "valid_period": {
                    "start_time": "00:00",
                    "end_time": "23:59",
                    "valid_days": [0, 1, 2, 3, 4, 5, 6]
                }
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
                "id": "dd_003",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "A10BH01",
                "drug_name": "西格列汀",
                "diagnosis_code": "E11",
                "diagnosis_name": "2型糖尿病",
                "severity": "medium",
                "description": "DPP-4抑制剂用于2型糖尿病"
            },
            {
                "id": "dd_004",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "M01AH01",
                "drug_name": "塞来昔布",
                "diagnosis_code": "I25",
                "diagnosis_name": "冠心病",
                "severity": "high",
                "description": "COX-2抑制剂可能增加心血管风险"
            },
            {
                "id": "dd_005",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "N06AX16",
                "drug_name": "文拉法辛",
                "diagnosis_code": "F32",
                "diagnosis_name": "抑郁症",
                "severity": "medium",
                "description": "SNRI类抗抑郁药"
            },
            {
                "id": "dd_006",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "C10AA01",
                "drug_name": "辛伐他汀",
                "diagnosis_code": "K70",
                "diagnosis_name": "酒精性肝病",
                "severity": "high",
                "description": "他汀类药物在肝功能异常时需调整剂量"
            },
            {
                "id": "dd_007",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "C09CA01",
                "drug_name": "氯沙坦",
                "diagnosis_code": "N18",
                "diagnosis_name": "慢性肾病",
                "severity": "medium",
                "description": "ARB类药物在肾功能不全时需监测"
            },
            {
                "id": "dd_008",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "A02BC01",
                "drug_name": "奥美拉唑",
                "diagnosis_code": "M81",
                "diagnosis_name": "骨质疏松",
                "severity": "high",
                "description": "PPI长期使用可能影响钙吸收"
            },
            {
                "id": "dd_009",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "R03DC03",
                "drug_name": "孟鲁斯特",
                "diagnosis_code": "J45",
                "diagnosis_name": "哮喘",
                "severity": "medium",
                "description": "白三烯受体拮抗剂用于哮喘"
            },
            {
                "id": "dd_010",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "N05CM18",
                "drug_name": "右佐匹克隆",
                "diagnosis_code": "F41",
                "diagnosis_name": "焦虑障碍",
                "severity": "high",
                "description": "镇静催眠药与焦虑障碍可能存在相互作用"
            },
            {
                "id": "dd_011",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "B01AC06",
                "drug_name": "氯吡格雷",
                "diagnosis_code": "K29",
                "diagnosis_name": "胃溃疡",
                "severity": "critical",
                "description": "抗血小板药物可能加重消化道出血"
            },
            {
                "id": "dd_012",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "C03CA01",
                "drug_name": "呋塞米",
                "diagnosis_code": "E87",
                "diagnosis_name": "低钾血症",
                "severity": "high",
                "description": "利尿剂可能进一步降低血钾"
            },
            {
                "id": "dd_013",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "N03AX12",
                "drug_name": "加巴喷丁",
                "diagnosis_code": "R25",
                "diagnosis_name": "抽搐",
                "severity": "medium",
                "description": "抗癫痫药用于神经性疼痛"
            },
            {
                "id": "dd_014",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "R06AE07",
                "drug_name": "西替利嗪",
                "diagnosis_code": "J30",
                "diagnosis_name": "过敏性鼻炎",
                "severity": "low",
                "description": "第二代抗组胺药"
            },
            {
                "id": "dd_015",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "C07AB02",
                "drug_name": "美托洛尔",
                "diagnosis_code": "I48",
                "diagnosis_name": "心房颤动",
                "severity": "medium",
                "description": "β受体阻滞剂用于心律失常"
            },
            {
                "id": "dd_016",
                "type": "drug_diagnosis",
                "enabled": False,
                "priority": 3,
                "drug_code": "C09AA05",
                "drug_name": "雷米普利",
                "diagnosis_code": "K70",
                "diagnosis_name": "酒精性肝病",
                "severity": "high",
                "description": "ACE抑制剂需监测肝功能"
            },
            {
                "id": "dd_017",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "A10AC01",
                "drug_name": "胰岛素(动物)",
                "diagnosis_code": "E11",
                "diagnosis_name": "2型糖尿病",
                "severity": "medium",
                "description": "胰岛素用于糖尿病治疗"
            },
            {
                "id": "dd_018",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "N02AX02",
                "drug_name": "曲马多",
                "diagnosis_code": "F11",
                "diagnosis_name": "阿片依赖",
                "severity": "critical",
                "description": "阿片类镇痛药有成瘾风险"
            },
            {
                "id": "dd_019",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 2,
                "drug_code": "C08CA01",
                "drug_name": "氨氯地平",
                "diagnosis_code": "N18",
                "diagnosis_name": "慢性肾病",
                "severity": "medium",
                "description": "钙通道阻滞剂在肾功能不全时可用"
            },
            {
                "id": "dd_020",
                "type": "drug_diagnosis",
                "enabled": True,
                "priority": 3,
                "drug_code": "M04AC01",
                "drug_name": "秋水仙碱",
                "diagnosis_code": "N18",
                "diagnosis_name": "慢性肾病",
                "severity": "high",
                "description": "秋水仙碱在严重肾功能不全时需调整剂量"
            },
            {
                "id": "dt_001",
                "type": "drug_test",
                "enabled": True,
                "priority": 2,
                "drug_code": "A10BH01",
                "drug_name": "西格列汀",
                "test_code": "GLU",
                "test_name": "空腹血糖",
                "severity": "medium",
                "description": "DPP-4抑制剂需监测血糖"
            },
            {
                "id": "dt_002",
                "type": "drug_test",
                "enabled": True,
                "priority": 2,
                "drug_code": "C10AA01",
                "drug_name": "辛伐他汀",
                "test_code": "ALT",
                "test_name": "谷丙转氨酶",
                "severity": "high",
                "description": "他汀类药物需监测肝功能"
            },
            {
                "id": "dt_003",
                "type": "drug_test",
                "enabled": True,
                "priority": 2,
                "drug_code": "C09CA01",
                "drug_name": "氯沙坦",
                "test_code": "Cr",
                "test_name": "肌酐",
                "severity": "medium",
                "description": "ARB类药物需监测肾功能"
            },
            {
                "id": "dt_004",
                "type": "drug_test",
                "enabled": True,
                "priority": 3,
                "drug_code": "M04AC01",
                "drug_name": "秋水仙碱",
                "test_code": "WBC",
                "test_name": "白细胞计数",
                "severity": "high",
                "description": "秋水仙碱可能引起骨髓抑制"
            },
            {
                "id": "dt_005",
                "type": "drug_test",
                "enabled": True,
                "priority": 3,
                "drug_code": "B01AC06",
                "drug_name": "氯吡格雷",
                "test_code": "PLT",
                "test_name": "血小板计数",
                "severity": "high",
                "description": "抗血小板药物需监测血小板"
            }
        ],
        "version": "1.0",
        "description": "药品互斥规则配置"
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(default_rules, f, ensure_ascii=False, indent=2)
    logger.info(f"默认规则配置已创建: {output_path}")