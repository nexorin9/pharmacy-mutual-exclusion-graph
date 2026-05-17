"""规则引擎模块 - 规则优先级、评分和可配置的排除逻辑"""

from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum


class RulePriority(Enum):
    """规则优先级枚举"""
    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4
    INFO = 5


class ConflictType(Enum):
    """冲突类型枚举"""
    DRUG_DIAGNOSIS = "drug_diagnosis"
    DRUG_DRUG = "drug_drug"
    DRUG_TEST = "drug_test"


@dataclass
class Rule:
    """规则定义"""
    name: str
    rule_type: str
    priority: int
    enabled: bool = True
    description: str = ""
    condition: Optional[Callable] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __repr__(self):
        return f"Rule(name={self.name}, type={self.rule_type}, priority={self.priority}, enabled={self.enabled})"


@dataclass
class ConflictRecord:
    """冲突记录"""
    order_id: str
    conflict_type: str
    severity: str
    description: str
    rule_name: Optional[str] = None
    score: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class RuleEngine:
    """规则引擎"""

    def __init__(self):
        self._rules: Dict[str, Rule] = {}
        self._rule_functions: Dict[str, Callable] = {}
        self._exclusion_rules: List[Dict[str, Any]] = []

    def register_rule(
        self,
        rule_name: str,
        rule_func: Callable,
        priority: int = RulePriority.MEDIUM.value,
        rule_type: str = "custom",
        description: str = ""
    ) -> None:
        """注册规则"""
        rule = Rule(
            name=rule_name,
            rule_type=rule_type,
            priority=priority,
            description=description,
            condition=rule_func
        )
        self._rules[rule_name] = rule
        self._rule_functions[rule_name] = rule_func

    def evaluate_rules(self, order: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> List[ConflictRecord]:
        """评估所有规则，返回匹配的冲突记录"""
        conflicts = []
        ctx = context or {}

        for rule_name, rule in self._rules.items():
            if not rule.enabled:
                continue

            try:
                rule_func = self._rule_functions.get(rule_name)
                if rule_func and rule_func(order, ctx):
                    conflict = ConflictRecord(
                        order_id=order.get('order_id', ''),
                        conflict_type=rule.rule_type,
                        severity=self._priority_to_severity(rule.priority),
                        description=rule.description,
                        rule_name=rule_name,
                        score=self._calculate_rule_score(rule)
                    )
                    conflicts.append(conflict)
            except Exception as e:
                # 规则执行出错，跳过该规则
                continue

        return conflicts

    def apply_exclusion_rules(self, conflicts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """应用排除规则，过滤不需要的冲突"""
        if not conflicts:
            return []

        filtered = []
        for conflict in conflicts:
            if self._should_exclude(conflict):
                continue
            filtered.append(conflict)

        return filtered

    def _should_exclude(self, conflict: Dict[str, Any]) -> bool:
        """判断冲突是否应被排除"""
        for exclusion in self._exclusion_rules:
            if self._matches_exclusion(conflict, exclusion):
                return True
        return False

    def _matches_exclusion(self, conflict: Dict[str, Any], exclusion: Dict[str, Any]) -> bool:
        """检查冲突是否匹配排除规则"""
        match_fields = exclusion.get('match_fields', {})

        for field_name, expected_value in match_fields.items():
            actual_value = conflict.get(field_name)
            if actual_value != expected_value:
                return False

        return True

    def get_rule_coverage_report(self) -> Dict[str, Any]:
        """生成规则覆盖报告"""
        report = {
            'total_rules': len(self._rules),
            'enabled_rules': sum(1 for r in self._rules.values() if r.enabled),
            'disabled_rules': sum(1 for r in self._rules.values() if not r.enabled),
            'by_type': {},
            'by_priority': {},
            'rules': []
        }

        for rule in self._rules.values():
            # 按类型统计
            rule_type = rule.rule_type
            if rule_type not in report['by_type']:
                report['by_type'][rule_type] = 0
            report['by_type'][rule_type] += 1

            # 按优先级统计
            priority_name = self._priority_to_name(rule.priority)
            if priority_name not in report['by_priority']:
                report['by_priority'][priority_name] = 0
            report['by_priority'][priority_name] += 1

            # 规则详情
            report['rules'].append({
                'name': rule.name,
                'type': rule.rule_type,
                'priority': priority_name,
                'enabled': rule.enabled,
                'description': rule.description
            })

        return report

    def add_custom_rule(self, rule_json: Dict[str, Any]) -> bool:
        """动态添加自定义规则（从JSON配置）"""
        try:
            rule_name = rule_json.get('name')
            if not rule_name:
                return False

            # 创建规则评估函数
            condition = self._create_rule_condition(rule_json)
            if condition is None:
                return False

            priority = rule_json.get('priority', RulePriority.MEDIUM.value)
            rule_type = rule_json.get('type', 'custom')
            description = rule_json.get('description', '')

            self.register_rule(
                rule_name=rule_name,
                rule_func=condition,
                priority=priority,
                rule_type=rule_type,
                description=description
            )

            return True
        except Exception:
            return False

    def _create_rule_condition(self, rule_json: Dict[str, Any]) -> Optional[Callable]:
        """从JSON配置创建规则条件函数"""
        field_name = rule_json.get('field')
        operator = rule_json.get('operator')
        value = rule_json.get('value')

        if not field_name or not operator:
            return None

        def condition(order: Dict[str, Any], context: Dict[str, Any]) -> bool:
            field_value = self._get_nested_field(order, field_name)

            if operator == 'equals':
                return field_value == value
            elif operator == 'not_equals':
                return field_value != value
            elif operator == 'contains':
                return value in str(field_value)
            elif operator == 'in':
                return field_value in value
            elif operator == 'greater_than':
                return field_value > value
            elif operator == 'less_than':
                return field_value < value
            elif operator == 'exists':
                return field_value is not None
            elif operator == 'not_exists':
                return field_value is None

            return False

        return condition

    def _get_nested_field(self, data: Dict[str, Any], field_path: str) -> Any:
        """获取嵌套字段值"""
        keys = field_path.split('.')
        current = data

        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None

        return current

    def _priority_to_severity(self, priority: int) -> str:
        """将优先级转换为严重程度"""
        priority_map = {
            RulePriority.CRITICAL.value: 'critical',
            RulePriority.HIGH.value: 'high',
            RulePriority.MEDIUM.value: 'medium',
            RulePriority.LOW.value: 'low',
            RulePriority.INFO.value: 'low'
        }
        return priority_map.get(priority, 'medium')

    def _priority_to_name(self, priority: int) -> str:
        """将优先级数值转换为名称"""
        priority_map = {
            RulePriority.CRITICAL.value: 'CRITICAL',
            RulePriority.HIGH.value: 'HIGH',
            RulePriority.MEDIUM.value: 'MEDIUM',
            RulePriority.LOW.value: 'LOW',
            RulePriority.INFO.value: 'INFO'
        }
        return priority_map.get(priority, 'MEDIUM')

    def _calculate_rule_score(self, rule: Rule) -> float:
        """计算规则得分"""
        # 得分基于优先级和是否启用
        base_score = (10 - rule.priority) * 10
        if not rule.enabled:
            base_score *= 0.5
        return base_score

    def enable_rule(self, rule_name: str) -> bool:
        """启用规则"""
        if rule_name in self._rules:
            self._rules[rule_name].enabled = True
            return True
        return False

    def disable_rule(self, rule_name: str) -> bool:
        """禁用规则"""
        if rule_name in self._rules:
            self._rules[rule_name].enabled = False
            return True
        return False

    def get_rule(self, rule_name: str) -> Optional[Rule]:
        """获取规则"""
        return self._rules.get(rule_name)

    def list_rules(self) -> List[Rule]:
        """列出所有规则"""
        return list(self._rules.values())

    def add_exclusion_rule(self, exclusion: Dict[str, Any]) -> None:
        """添加排除规则"""
        self._exclusion_rules.append(exclusion)

    def clear_exclusion_rules(self) -> None:
        """清除所有排除规则"""
        self._exclusion_rules.clear()

    def remove_rule(self, rule_name: str) -> bool:
        """移除规则"""
        if rule_name in self._rules:
            del self._rules[rule_name]
            if rule_name in self._rule_functions:
                del self._rule_functions[rule_name]
            return True
        return False


# 示例：创建自定义规则
def create_drug_interaction_rule(drug1: str, drug2: str) -> Callable:
    """创建药品相互作用的规则条件"""
    def condition(order: Dict[str, Any], context: Dict[str, Any]) -> bool:
        other_drugs = order.get('other_drugs', [])
        drug_code = order.get('drug_code', '')

        # 检查是否包含指定药品
        if drug_code == drug1:
            for other in other_drugs:
                if isinstance(other, str):
                    other_code = other.split(':')[0] if ':' in other else other
                    if other_code == drug2:
                        return True
        return False

    return condition


def create_diagnosis_rule(drug_code: str, diagnosis_code: str) -> Callable:
    """创建药品-诊断冲突规则条件"""
    def condition(order: Dict[str, Any], context: Dict[str, Any]) -> bool:
        if order.get('drug_code') != drug_code:
            return False

        diagnosis_codes = order.get('diagnosis_codes', [])
        return diagnosis_code in diagnosis_codes

    return condition