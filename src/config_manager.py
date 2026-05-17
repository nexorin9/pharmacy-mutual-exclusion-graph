"""配置管理模块 - 配置文件加载、验证和参数化检测规则"""

import json
import logging
import os
from typing import Dict, List, Optional, Any
from pathlib import Path
from .exceptions import ConfigError, DataLoadError

logger = logging.getLogger(__name__)


class ConfigManager:
    """配置管理器"""

    DEFAULT_CONFIG_PATH = "config/default_config.json"

    def __init__(self, config_path: Optional[str] = None):
        self.config: Dict[str, Any] = {}
        self.config_path = config_path
        self._env_prefix = "PHME_"  # 环境变量前缀

    def load_config(self, config_path: Optional[str] = None) -> Dict[str, Any]:
        """从JSON文件加载配置"""
        path = config_path or self.config_path or self.DEFAULT_CONFIG_PATH

        try:
            if not os.path.exists(path):
                raise DataLoadError(
                    message=f"配置文件不存在: {path}",
                    filepath=path
                )

            with open(path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
        except DataLoadError:
            raise
        except json.JSONDecodeError as e:
            raise DataLoadError(
                message=f"配置文件JSON格式错误: {path}",
                filepath=path,
                cause=e
            )
        except Exception as e:
            raise DataLoadError(
                message=f"加载配置文件失败: {path}",
                filepath=path,
                cause=e
            )

        # 从环境变量覆盖配置项
        self._apply_env_overrides()

        # 验证配置
        self.validate_config()

        return self.config

    def _apply_env_overrides(self) -> None:
        """从环境变量覆盖配置项"""
        env_mappings = {
            f"{self._env_prefix}DETECTION_SEVERITY_THRESHOLD": ("detection", "severity_threshold"),
            f"{self._env_prefix}ENABLE_DRUG_DIAGNOSIS": ("detection", "enable_drug_diagnosis"),
            f"{self._env_prefix}ENABLE_DRUG_DRUG": ("detection", "enable_drug_drug"),
            f"{self._env_prefix}ENABLE_DRUG_TEST": ("detection", "enable_drug_test"),
            f"{self._env_prefix}OUTPUT_FORMAT": ("output", "default_format"),
            f"{self._env_prefix}LOG_LEVEL": ("logging", "level"),
            f"{self._env_prefix}LOG_FILE": ("logging", "file"),
            f"{self._env_prefix}CACHE_ENABLE": ("cache", "enable_cache"),
            f"{self._env_prefix}CACHE_MAX_SIZE": ("cache", "max_size"),
        }

        for env_key, config_path in env_mappings.items():
            env_value = os.environ.get(env_key)
            if env_value is not None:
                self._set_nested(config_path, env_value)

    def _set_nested(self, path: List[str], value: Any) -> None:
        """设置嵌套配置值"""
        current = self.config
        for key in path[:-1]:
            if key not in current:
                current[key] = {}
            current = current[key]

        # 类型转换
        if isinstance(value, str):
            if value.lower() in ('true', 'false'):
                value = value.lower() == 'true'
            elif value.isdigit():
                value = int(value)
            elif '.' in value and value.replace('.', '').isdigit():
                value = float(value)

        current[path[-1]] = value

    def get_detection_threshold(self, conflict_type: str) -> str:
        """获取指定冲突类型的检测阈值"""
        thresholds = self.config.get('detection', {}).get('severity_threshold', 'medium')

        # 可以为不同冲突类型设置不同阈值
        type_thresholds = {
            'drug_diagnosis': 'high',
            'drug_drug': 'medium',
            'drug_test': 'medium',
        }

        return type_thresholds.get(conflict_type, thresholds)

    def get_exclusion_rules(self) -> Dict[str, List[str]]:
        """返回排除规则列表"""
        exclusion = self.config.get('exclusion_rules', {})
        return {
            'exclude_departments': exclusion.get('exclude_departments', []),
            'exclude_drugs': exclusion.get('exclude_drugs', []),
            'exclude_doctors': exclusion.get('exclude_doctors', []),
        }

    def validate_config(self) -> bool:
        """验证配置的有效性"""
        required_sections = ['detection', 'output', 'exclusion_rules', 'thresholds', 'logging', 'cache']

        for section in required_sections:
            if section not in self.config:
                raise ConfigError(
                    message=f"配置缺少必需节: {section}",
                    config_key=section
                )

        # 验证 severity_threshold 值
        valid_severities = ['critical', 'high', 'medium', 'low']
        severity = self.config.get('detection', {}).get('severity_threshold', 'medium')
        if severity not in valid_severities:
            raise ConfigError(
                message=f"无效的 severity_threshold: {severity}",
                config_key="detection.severity_threshold",
                config_value=severity
            )

        # 验证 output format
        valid_formats = ['table', 'json', 'html', 'csv']
        output_format = self.config.get('output', {}).get('default_format', 'table')
        if output_format not in valid_formats:
            raise ConfigError(
                message=f"无效的 output format: {output_format}",
                config_key="output.default_format",
                config_value=output_format
            )

        # 验证 logging level
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        log_level = self.config.get('logging', {}).get('level', 'INFO')
        if log_level not in valid_levels:
            raise ConfigError(
                message=f"无效的 log level: {log_level}",
                config_key="logging.level",
                config_value=log_level
            )

        return True

    def get_config(self) -> Dict[str, Any]:
        """返回当前配置副本"""
        return self.config.copy()

    def is_detection_enabled(self, conflict_type: str) -> bool:
        """检查指定冲突类型的检测是否启用"""
        detection_config = self.config.get('detection', {})
        enable_key = f"enable_{conflict_type}"
        return detection_config.get(enable_key, True)

    def should_exclude_department(self, department: str) -> bool:
        """检查科室是否应被排除"""
        exclusion = self.get_exclusion_rules()
        return department in exclusion['exclude_departments']

    def should_exclude_drug(self, drug_code: str) -> bool:
        """检查药品是否应被排除"""
        exclusion = self.get_exclusion_rules()
        return drug_code in exclusion['exclude_drugs']

    def should_exclude_doctor(self, doctor: str) -> bool:
        """检查医生是否应被排除"""
        exclusion = self.get_exclusion_rules()
        return doctor in exclusion['exclude_doctors']

    def get_cache_config(self) -> Dict[str, Any]:
        """返回缓存配置"""
        return self.config.get('cache', {
            'enable_cache': True,
            'max_size': 1000,
            'ttl_seconds': 3600
        })

    def get_log_config(self) -> Dict[str, Any]:
        """返回日志配置"""
        return self.config.get('logging', {
            'level': 'INFO',
            'file': 'logs/detection.log',
            'max_bytes': 10485760,
            'backup_count': 5
        })

    def get_output_config(self) -> Dict[str, Any]:
        """返回输出配置"""
        return self.config.get('output', {
            'default_format': 'table',
            'include_remediation': True,
            'max_conflicts_per_order': 10,
            'sort_by': 'severity'
        })


def load_config(config_path: Optional[str] = None) -> ConfigManager:
    """便捷函数：加载配置"""
    manager = ConfigManager(config_path)
    manager.load_config()
    return manager


def get_default_config() -> Dict[str, Any]:
    """返回默认配置"""
    return {
        "detection": {
            "severity_threshold": "medium",
            "enable_drug_diagnosis": True,
            "enable_drug_drug": True,
            "enable_drug_test": True,
            "allow_whitelist_bypass": False
        },
        "output": {
            "default_format": "table",
            "include_remediation": True,
            "max_conflicts_per_order": 10,
            "sort_by": "severity"
        },
        "exclusion_rules": {
            "exclude_departments": [],
            "exclude_drugs": [],
            "exclude_doctors": []
        },
        "thresholds": {
            "high_conflict_min": 1,
            "critical_conflict_min": 1,
            "max_conflicts_per_run": 10000
        },
        "logging": {
            "level": "INFO",
            "file": "logs/detection.log",
            "max_bytes": 10485760,
            "backup_count": 5
        },
        "cache": {
            "enable_cache": True,
            "max_size": 1000,
            "ttl_seconds": 3600
        }
    }