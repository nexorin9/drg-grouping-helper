"""
DRG 分组辅助核查工具 - 异常处理模块

定义项目专用异常类、错误码系统和友好的中文错误提示
"""

from typing import Optional, Dict, Any
from enum import Enum


# ========== 错误码定义 ==========

class ErrorCode(Enum):
    """
    错误码枚举

    格式：模块_序号
    - 1xxx: 数据相关错误
    - 2xxx: 规则相关错误
    - 3xxx: 分组相关错误
    - 4xxx: 文件/IO 相关错误
    - 5xxx: 认证/授权相关错误
    - 9xxx: 系统/未知错误
    """

    # 数据相关错误 (10xx)
    DATA_INVALID_FORMAT = ("1001", "数据格式错误", "请检查输入数据是否符合要求的格式")
    DATA_MISSING_FIELD = ("1002", "缺少必填字段", "请检查是否提供了所有必填字段")
    DATA_INVALID_DATE = ("1003", "日期格式错误", "日期应使用 YYYY-MM-DD 格式")
    DATA_INVALID_DIAGNOSIS_CODE = ("1004", "诊断编码格式错误", "请检查诊断编码是否符合 ICD-10 标准")
    DATA_INVALID_OPERATION_CODE = ("1005", "手术操作编码格式错误", "请检查手术操作编码是否符合 ICD-9-CM-3 标准")
    DATA_INVALID_PATIENT_ID = ("1006", "患者ID格式错误", "患者ID不能为空且长度不能超过50个字符")
    DATA_DATE_RANGE_INVALID = ("1007", "日期范围错误", "出院日期不能早于入院日期")
    DATA_NO_PRIMARY_DIAGNOSIS = ("1008", "缺少主诊断", "每个病案必须至少包含一个主诊断")
    DATA_TOO_MANY_DIAGNOSES = ("1009", "诊断数量超限", "单个病案的诊断数量不能超过100个")
    DATA_PARSE_FAILED = ("1010", "数据解析失败", "无法解析输入数据，请检查数据格式")

    # 规则相关错误 (20xx)
    RULE_FILE_NOT_FOUND = ("2001", "规则文件不存在", "请确认规则文件路径是否正确")
    RULE_FILE_FORMAT_ERROR = ("2002", "规则文件格式错误", "规则文件应为 YAML 或 JSON 格式")
    RULE_FILE_PARSE_ERROR = ("2003", "规则文件解析失败", "请检查规则文件内容是否符合规范")
    RULE_NO_GROUPS_DEFINED = ("2004", "规则文件中未定义 DRG 组", "规则文件必须包含 drg_groups 或 groups 定义")
    RULE_INVALID_STRUCTURE = ("2005", "规则结构错误", "规则定义缺少必要的字段或格式不正确")
    RULE_GROUP_NOT_FOUND = ("2006", "DRG 组不存在", "未找到指定的 DRG 组定义")
    RULE_CONDITION_INVALID = ("2007", "规则条件错误", "规则的匹配条件格式不正确")

    # 分组相关错误 (30xx)
    GROUP_NO_MATCH = ("3001", "未能匹配 DRG 分组", "根据提供的诊断和手术信息，无法匹配到标准 DRG 分组")
    GROUP_AMBIGUOUS = ("3002", "分组结果不明确", "存在多个可能的 DRG 分组方案，请检查诊断准确性")
    GROUP_SCORING_FAILED = ("3003", "分组评分失败", "无法计算分组匹配分数")
    GROUP_MDC_UNKOWN = ("3004", "无法确定 MDC 分类", "主诊断编码无法识别，请检查编码是否正确")
    GROUP_INTERNAL_ERROR = ("3005", "分组处理内部错误", "分组引擎发生内部错误，请稍后重试")

    # 文件/IO 相关错误 (40xx)
    FILE_NOT_FOUND = ("4001", "文件不存在", "请确认文件路径是否正确")
    FILE_PERMISSION_DENIED = ("4002", "文件访问权限不足", "无法读取或写入指定文件")
    FILE_FORMAT_UNSUPPORTED = ("4003", "不支持的文件格式", "支持 CSV、Excel 和 JSON 格式")
    FILE_TOO_LARGE = ("4004", "文件过大", "请将大文件拆分为多个小文件处理")
    FILE_EXPORT_FAILED = ("4005", "导出失败", "无法将数据导出为指定格式")
    FILE_READ_ERROR = ("4006", "文件读取失败", "无法读取文件内容，请检查文件是否损坏")
    FILE_WRITE_ERROR = ("4007", "文件写入失败", "无法写入文件，请检查磁盘空间是否充足")

    # 认证/限流相关错误 (50xx)
    AUTH_MISSING_KEY = ("5001", "缺少 API Key", "请在请求头中提供 X-API-Key")
    AUTH_INVALID_KEY = ("5002", "API Key 无效", "提供的 API Key 不正确或已失效")
    AUTH_RATE_LIMITED = ("5003", "请求过于频繁", "已达到 API 请求频率限制，请稍后重试")
    AUTH_IP_BLOCKED = ("5004", "IP 被禁止访问", "当前 IP 被禁止访问服务")

    # 系统/未知错误 (90xx)
    SYSTEM_INIT_FAILED = ("9001", "系统初始化失败", "无法初始化系统组件，请检查配置")
    SYSTEM_CONFIG_ERROR = ("9002", "配置错误", "系统配置不正确，请检查配置文件")
    SYSTEM_TIMEOUT = ("9003", "操作超时", "请求处理超时，请稍后重试")
    SYSTEM_UNKOWN = ("9099", "未知错误", "发生未知错误，请联系管理员")


# ========== 异常类定义 ==========

class DRGBaseException(Exception):
    """
    DRG 分组辅助工具异常基类

    所有自定义异常的基类，提供统一的错误码和格式化接口
    """

    def __init__(
        self,
        code: ErrorCode,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        self.code = code
        self.message = message or code.value[1]
        self.hint = code.value[2]
        self.detail = detail
        self.cause = cause
        super().__init__(self.message)

    def get_user_message(self) -> str:
        """
        获取用户友好的错误提示

        格式：主消息（提示信息）
        """
        parts = [self.message]
        parts.append(f"（{self.hint}）")
        if self.detail:
            parts.append(f"\n详细信息：{self.detail}")
        return "".join(parts)

    def get_full_message(self) -> str:
        """
        获取完整的错误信息（含错误码）

        格式：[错误码] 主消息（提示信息）
        """
        return f"[错误码 {self.code.value[0]}] {self.get_user_message()}"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式，便于 API 返回 JSON"""
        result = {
            "error": {
                "code": self.code.value[0],
                "message": self.message,
                "hint": self.hint
            }
        }
        if self.detail:
            result["error"]["detail"] = self.detail
        return result

    def __str__(self) -> str:
        return self.get_full_message()


class DRGDataException(DRGBaseException):
    """数据相关异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.DATA_INVALID_FORMAT
        super().__init__(code, message, detail, cause)


class DRGRuleException(DRGBaseException):
    """规则相关异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.RULE_FILE_PARSE_ERROR
        super().__init__(code, message, detail, cause)


class DRGGroupException(DRGBaseException):
    """分组相关异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.GROUP_NO_MATCH
        super().__init__(code, message, detail, cause)


class DRGFileException(DRGBaseException):
    """文件/IO 相关异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.FILE_NOT_FOUND
        super().__init__(code, message, detail, cause)


class DRGAuthException(DRGBaseException):
    """认证/授权相关异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.AUTH_INVALID_KEY
        super().__init__(code, message, detail, cause)


class DRGSystemException(DRGBaseException):
    """系统/未知错误异常"""

    def __init__(
        self,
        code: Optional[ErrorCode] = None,
        message: Optional[str] = None,
        detail: Optional[str] = None,
        cause: Optional[Exception] = None
    ):
        if code is None:
            code = ErrorCode.SYSTEM_UNKOWN
        super().__init__(code, message, detail, cause)


# ========== 异常处理辅助函数 ==========

def format_exception(exc: Exception) -> Dict[str, Any]:
    """
    将异常格式化为字典

    Args:
        exc: 任意异常对象

    Returns:
        包含错误信息的字典
    """
    if isinstance(exc, DRGBaseException):
        return exc.to_dict()

    # 处理标准异常
    error_mapping = {
        ValueError: (ErrorCode.DATA_INVALID_FORMAT, "数据格式错误"),
        KeyError: (ErrorCode.DATA_MISSING_FIELD, "缺少必要字段"),
        FileNotFoundError: (ErrorCode.FILE_NOT_FOUND, "文件不存在"),
        PermissionError: (ErrorCode.FILE_PERMISSION_DENIED, "文件权限不足"),
        TimeoutError: (ErrorCode.SYSTEM_TIMEOUT, "操作超时"),
    }

    for exc_type, (code, message) in error_mapping.items():
        if isinstance(exc, exc_type):
            return {
                "error": {
                    "code": code.value[0],
                    "message": message,
                    "hint": code.value[2],
                    "detail": str(exc)
                }
            }

    # 未知异常
    return {
        "error": {
            "code": ErrorCode.SYSTEM_UNKOWN.value[0],
            "message": ErrorCode.SYSTEM_UNKOWN.value[1],
            "hint": ErrorCode.SYSTEM_UNKOWN.value[2],
            "detail": f"{type(exc).__name__}: {str(exc)}"
        }
    }


def get_error_response(exc: Exception, include_detail: bool = True) -> Dict[str, Any]:
    """
    获取标准错误响应

    Args:
        exc: 异常对象
        include_detail: 是否包含详细错误信息

    Returns:
        符合 API 规范的错误响应字典
    """
    result = format_exception(exc)
    if not include_detail and "error" in result and "detail" in result["error"]:
        del result["error"]["detail"]
    return result


# ========== CLI 专用异常处理 ==========

def handle_cli_exception(exc: Exception, verbose: bool = False) -> int:
    """
    CLI 异常处理函数

    Args:
        exc: 捕获的异常
        verbose: 是否显示详细信息

    Returns:
        错误退出码
    """
    import sys

    if isinstance(exc, DRGBaseException):
        # 自定义异常，输出友好提示
        print(f"错误：{exc.message}", file=sys.stderr)
        print(f"提示：{exc.hint}", file=sys.stderr)
        if verbose and exc.detail:
            print(f"详情：{exc.detail}", file=sys.stderr)
        if verbose and exc.cause:
            import traceback
            traceback.print_exception(type(exc).__name__, exc, exc.__traceback__, file=sys.stderr)
    else:
        # 标准异常
        error_info = format_exception(exc)
        error = error_info.get("error", {})
        print(f"错误：{error.get('message', str(exc))}", file=sys.stderr)
        print(f"提示：{error.get('hint', '请检查输入是否正确')}", file=sys.stderr)
        if verbose:
            import traceback
            traceback.print_exc(file=sys.stderr)

    return 1


# ========== API 专用异常处理 ==========

from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse


async def drg_exception_handler(request: Request, exc: DRGBaseException) -> JSONResponse:
    """
    FastAPI 自定义异常处理器

    Args:
        request: FastAPI 请求对象
        exc: 自定义异常

    Returns:
        JSON 格式的错误响应
    """
    return JSONResponse(
        status_code=_get_http_status_code(exc),
        content=exc.to_dict()
    )


async def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    FastAPI 通用异常处理器

    Args:
        request: FastAPI 请求对象
        exc: 任意异常

    Returns:
        JSON 格式的错误响应
    """
    error_info = format_exception(exc)
    error = error_info.get("error", {})
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": error.get("code", ErrorCode.SYSTEM_UNKOWN.value[0]),
                "message": error.get("message", "服务器内部错误"),
                "hint": error.get("hint", "请联系管理员")
            }
        }
    )


def _get_http_status_code(exc: DRGBaseException) -> int:
    """
    将错误码映射为 HTTP 状态码

    Args:
        exc: DRG 异常对象

    Returns:
        HTTP 状态码
    """
    code = exc.code

    # 数据、规则、分组错误 -> 400
    if code in [
        ErrorCode.DATA_INVALID_FORMAT,
        ErrorCode.DATA_MISSING_FIELD,
        ErrorCode.DATA_INVALID_DATE,
        ErrorCode.DATA_INVALID_DIAGNOSIS_CODE,
        ErrorCode.DATA_INVALID_OPERATION_CODE,
        ErrorCode.DATA_INVALID_PATIENT_ID,
        ErrorCode.DATA_DATE_RANGE_INVALID,
        ErrorCode.DATA_NO_PRIMARY_DIAGNOSIS,
        ErrorCode.DATA_TOO_MANY_DIAGNOSES,
        ErrorCode.DATA_PARSE_FAILED,
        ErrorCode.RULE_FILE_FORMAT_ERROR,
        ErrorCode.RULE_FILE_PARSE_ERROR,
        ErrorCode.RULE_INVALID_STRUCTURE,
        ErrorCode.RULE_CONDITION_INVALID,
        ErrorCode.GROUP_AMBIGUOUS,
        ErrorCode.GROUP_SCORING_FAILED,
        ErrorCode.GROUP_MDC_UNKOWN,
    ]:
        return 400

    # 找不到资源 -> 404
    if code in [
        ErrorCode.RULE_FILE_NOT_FOUND,
        ErrorCode.RULE_GROUP_NOT_FOUND,
        ErrorCode.FILE_NOT_FOUND,
    ]:
        return 404

    # 认证/限流 -> 401/429
    if code == ErrorCode.AUTH_MISSING_KEY or code == ErrorCode.AUTH_INVALID_KEY:
        return 401
    if code == ErrorCode.AUTH_RATE_LIMITED or code == ErrorCode.AUTH_IP_BLOCKED:
        return 429

    # 文件权限问题 -> 403
    if code == ErrorCode.FILE_PERMISSION_DENIED:
        return 403

    # 文件过大 -> 413
    if code == ErrorCode.FILE_TOO_LARGE:
        return 413

    # 内部错误 -> 500
    return 500


# ========== 便捷异常创建函数 ==========

def data_error(
    code: ErrorCode = ErrorCode.DATA_INVALID_FORMAT,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGDataException:
    """创建数据相关异常"""
    return DRGDataException(code=code, detail=detail, cause=cause)


def rule_error(
    code: ErrorCode = ErrorCode.RULE_FILE_PARSE_ERROR,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGRuleException:
    """创建规则相关异常"""
    return DRGRuleException(code=code, detail=detail, cause=cause)


def group_error(
    code: ErrorCode = ErrorCode.GROUP_NO_MATCH,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGGroupException:
    """创建分组相关异常"""
    return DRGGroupException(code=code, detail=detail, cause=cause)


def file_error(
    code: ErrorCode = ErrorCode.FILE_NOT_FOUND,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGFileException:
    """创建文件相关异常"""
    return DRGFileException(code=code, detail=detail, cause=cause)


def auth_error(
    code: ErrorCode = ErrorCode.AUTH_INVALID_KEY,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGAuthException:
    """创建认证相关异常"""
    return DRGAuthException(code=code, detail=detail, cause=cause)


def system_error(
    code: ErrorCode = ErrorCode.SYSTEM_UNKOWN,
    detail: Optional[str] = None,
    cause: Optional[Exception] = None
) -> DRGSystemException:
    """创建系统相关异常"""
    return DRGSystemException(code=code, detail=detail, cause=cause)