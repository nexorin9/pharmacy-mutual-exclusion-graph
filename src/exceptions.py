"""自定义异常类模块 - 项目异常体系"""

from typing import Optional, Any, Dict


class PharmacyGraphError(Exception):
    """项目基础异常类"""

    def __init__(self, message: str, code: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.code = code or "ERR_UNKNOWN"
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            'error': self.__class__.__name__,
            'message': self.message,
            'code': self.code,
            'details': self.details
        }


class DataLoadError(PharmacyGraphError):
    """数据加载异常"""

    def __init__(self, message: str, filepath: Optional[str] = None, cause: Optional[Exception] = None):
        details = {}
        if filepath:
            details['filepath'] = filepath
        if cause:
            details['cause'] = str(cause)

        super().__init__(
            message=message,
            code="ERR_DATA_LOAD",
            details=details
        )
        self.filepath = filepath
        self.cause = cause


class GraphBuildError(PharmacyGraphError):
    """图谱构建异常"""

    def __init__(self, message: str, drug_code: Optional[str] = None, rule_type: Optional[str] = None, cause: Optional[Exception] = None):
        details = {}
        if drug_code:
            details['drug_code'] = drug_code
        if rule_type:
            details['rule_type'] = rule_type
        if cause:
            details['cause'] = str(cause)

        super().__init__(
            message=message,
            code="ERR_GRAPH_BUILD",
            details=details
        )
        self.drug_code = drug_code
        self.rule_type = rule_type
        self.cause = cause


class DetectionError(PharmacyGraphError):
    """冲突检测异常"""

    def __init__(self, message: str, order_id: Optional[str] = None, conflict_type: Optional[str] = None):
        details = {}
        if order_id:
            details['order_id'] = order_id
        if conflict_type:
            details['conflict_type'] = conflict_type

        super().__init__(
            message=message,
            code="ERR_DETECTION",
            details=details
        )
        self.order_id = order_id
        self.conflict_type = conflict_type


class ConfigError(PharmacyGraphError):
    """配置异常"""

    def __init__(self, message: str, config_key: Optional[str] = None, config_value: Optional[Any] = None):
        details = {}
        if config_key:
            details['config_key'] = config_key
        if config_value is not None:
            details['config_value'] = str(config_value)

        super().__init__(
            message=message,
            code="ERR_CONFIG",
            details=details
        )
        self.config_key = config_key
        self.config_value = config_value


class ValidationError(PharmacyGraphError):
    """数据验证异常"""

    def __init__(self, message: str, field: Optional[str] = None, value: Optional[Any] = None):
        details = {}
        if field:
            details['field'] = field
        if value is not None:
            details['value'] = str(value)

        super().__init__(
            message=message,
            code="ERR_VALIDATION",
            details=details
        )
        self.field = field
        self.value = value


class ExportError(PharmacyGraphError):
    """导出异常"""

    def __init__(self, message: str, output_path: Optional[str] = None, format: Optional[str] = None):
        details = {}
        if output_path:
            details['output_path'] = output_path
        if format:
            details['format'] = format

        super().__init__(
            message=message,
            code="ERR_EXPORT",
            details=details
        )
        self.output_path = output_path
        self.export_format = format


class APIError(PharmacyGraphError):
    """API服务异常"""

    def __init__(self, message: str, endpoint: Optional[str] = None, status_code: Optional[int] = None):
        details = {}
        if endpoint:
            details['endpoint'] = endpoint
        if status_code:
            details['status_code'] = status_code

        super().__init__(
            message=message,
            code="ERR_API",
            details=details
        )
        self.endpoint = endpoint
        self.status_code = status_code


def format_error_message(error: Exception, include_instructions: bool = True) -> str:
    """格式化错误消息，包含可能原因和修复建议"""

    if isinstance(error, DataLoadError):
        msg = f"[ERR_DATA_LOAD] 数据加载失败: {error.message}"
        if error.filepath:
            msg += f"\n  文件路径: {error.filepath}"
        if error.details.get('cause'):
            msg += f"\n  可能原因: {error.details['cause']}"
        if include_instructions:
            msg += "\n  修复建议: 请检查文件路径是否正确，文件是否可读，格式是否为有效的 JSON/CSV"
        return msg

    elif isinstance(error, GraphBuildError):
        msg = f"[ERR_GRAPH_BUILD] 图谱构建失败: {error.message}"
        if error.drug_code:
            msg += f"\n  药品编码: {error.drug_code}"
        if error.rule_type:
            msg += f"\n  规则类型: {error.rule_type}"
        if include_instructions:
            msg += "\n  修复建议: 请检查规则数据格式是否正确，药品编码是否存在"
        return msg

    elif isinstance(error, DetectionError):
        msg = f"[ERR_DETECTION] 冲突检测失败: {error.message}"
        if error.order_id:
            msg += f"\n  医嘱编号: {error.order_id}"
        if error.conflict_type:
            msg += f"\n  冲突类型: {error.conflict_type}"
        if include_instructions:
            msg += "\n  修复建议: 请检查医嘱数据是否完整，格式是否正确"
        return msg

    elif isinstance(error, ConfigError):
        msg = f"[ERR_CONFIG] 配置错误: {error.message}"
        if error.config_key:
            msg += f"\n  配置项: {error.config_key}"
        if include_instructions:
            msg += "\n  修复建议: 请检查配置文件格式，配置项是否有效"
        return msg

    elif isinstance(error, ValidationError):
        msg = f"[ERR_VALIDATION] 数据验证失败: {error.message}"
        if error.field:
            msg += f"\n  字段: {error.field}"
        if include_instructions:
            msg += "\n  修复建议: 请检查数据字段是否完整，类型是否正确"
        return msg

    elif isinstance(error, ExportError):
        msg = f"[ERR_EXPORT] 导出失败: {error.message}"
        if error.output_path:
            msg += f"\n  输出路径: {error.output_path}"
        if include_instructions:
            msg += "\n  修复建议: 请检查输出路径是否可写，磁盘空间是否充足"
        return msg

    elif isinstance(error, APIError):
        msg = f"[ERR_API] API服务异常: {error.message}"
        if error.endpoint:
            msg += f"\n  端点: {error.endpoint}"
        if error.status_code:
            msg += f"\n  状态码: {error.status_code}"
        if include_instructions:
            msg += "\n  修复建议: 请检查服务是否运行，网络连接是否正常"
        return msg

    else:
        msg = f"[{error.__class__.__name__}] {str(error)}"
        if include_instructions:
            msg += "\n  修复建议: 请查看完整错误信息或联系开发人员"
        return msg