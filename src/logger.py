"""
DRG 分组辅助核查工具 - 日志系统

统一日志记录，支持文件和控制台输出，支持日志级别设置和日志文件轮转
"""

import logging
import sys
import os
from pathlib import Path
from datetime import datetime
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from typing import Optional
from functools import lru_cache


class StructuredLogFormatter(logging.Formatter):
    """结构化日志格式化器"""

    def __init__(self, fmt: Optional[str] = None, datefmt: Optional[str] = None):
        super().__init__(fmt, datefmt)

    def format(self, record: logging.LogRecord) -> str:
        # 添加时间戳
        if not hasattr(record, 'timestamp'):
            record.timestamp = datetime.now().isoformat()

        # 基础格式
        base_format = "[{timestamp}] [{level}] [{name}] {message}"

        if record.exc_info:
            # 包含异常信息
            exc_text = self.formatException(record.exc_info)
            return base_format.format(
                timestamp=record.timestamp,
                level=record.levelname,
                name=record.name,
                message=record.getMessage()
            ) + f"\n{exc_text}"

        return base_format.format(
            timestamp=record.timestamp,
            level=record.levelname,
            name=record.name,
            message=record.getMessage()
        )


class DRGLogger:
    """
    DRG 分组辅助核查工具专用日志器

    支持：
    - 控制台和文件同时输出
    - 日志级别设置
    - 日志文件轮转（按大小和时间）
    - 结构化日志输出
    """

    _instances: dict = {}

    def __init__(
        self,
        name: str = "drg_helper",
        log_dir: str = "logs",
        level: int = logging.INFO,
        console: bool = True,
        file: bool = True,
        max_bytes: int = 10 * 1024 * 1024,  # 10MB
        backup_count: int = 5,
        when: str = "midnight",  # 按天轮转
        interval: int = 1
    ):
        self.name = name
        self.log_dir = Path(log_dir)
        self.level = level
        self.console = console
        self.file = file
        self.max_bytes = max_bytes
        self.backup_count = backup_count
        self.when = when
        self.interval = interval

        self._logger: Optional[logging.Logger] = None
        self._setup_logger()

    def _setup_logger(self):
        """设置日志器"""
        self._logger = logging.getLogger(self.name)
        self._logger.setLevel(self.level)
        self._logger.handlers.clear()

        # 设置格式化器
        formatter = StructuredLogFormatter(
            fmt="[{asctime}] [{levelname}] [{name}] {message}",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

        # 控制台处理器
        if self.console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(self.level)
            console_handler.setFormatter(formatter)
            self._logger.addHandler(console_handler)

        # 文件处理器（按大小轮转）
        if self.file:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                filename=self.log_dir / f"{self.name}.log",
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
                encoding="utf-8"
            )
            file_handler.setLevel(self.level)
            file_handler.setFormatter(formatter)
            self._logger.addHandler(file_handler)

            # 添加错误日志文件（仅记录 ERROR 及以上）
            error_handler = RotatingFileHandler(
                filename=self.log_dir / f"{self.name}_error.log",
                maxBytes=self.max_bytes,
                backupCount=self.backup_count,
                encoding="utf-8"
            )
            error_handler.setLevel(logging.ERROR)
            error_handler.setFormatter(formatter)
            self._logger.addHandler(error_handler)

    def set_level(self, level: int):
        """设置日志级别

        Args:
            level: 日志级别（DEBUG=10, INFO=20, WARNING=30, ERROR=40, CRITICAL=50）
        """
        self.level = level
        if self._logger:
            self._logger.setLevel(level)
            for handler in self._logger.handlers:
                handler.setLevel(level)

    def debug(self, msg: str, **kwargs):
        """记录 DEBUG 级别日志"""
        if self._logger:
            self._logger.debug(msg, **kwargs)

    def info(self, msg: str, **kwargs):
        """记录 INFO 级别日志"""
        if self._logger:
            self._logger.info(msg, **kwargs)

    def warning(self, msg: str, **kwargs):
        """记录 WARNING 级别日志"""
        if self._logger:
            self._logger.warning(msg, **kwargs)

    def error(self, msg: str, **kwargs):
        """记录 ERROR 级别日志"""
        if self._logger:
            self._logger.error(msg, **kwargs)

    def critical(self, msg: str, **kwargs):
        """记录 CRITICAL 级别日志"""
        if self._logger:
            self._logger.critical(msg, **kwargs)

    def exception(self, msg: str, **kwargs):
        """记录异常日志（自动包含堆栈信息）"""
        if self._logger:
            self._logger.exception(msg, **kwargs)

    @property
    def logger(self) -> logging.Logger:
        """获取原始 logging.Logger 对象"""
        return self._logger


@lru_cache(maxsize=1)
def get_logger(
    name: str = "drg_helper",
    log_dir: str = "logs",
    level: int = logging.INFO
) -> DRGLogger:
    """
    获取全局日志器实例（单例模式）

    Args:
        name: 日志器名称
        log_dir: 日志目录
        level: 日志级别

    Returns:
        DRGLogger 实例
    """
    return DRGLogger(name=name, log_dir=log_dir, level=level)


def set_log_level(level: str):
    """
    设置全局日志级别

    Args:
        level: 日志级别字符串（DEBUG, INFO, WARNING, ERROR, CRITICAL）
    """
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL
    }
    if level.upper() in level_map:
        logger = get_logger()
        logger.set_level(level_map[level.upper()])


# 便捷函数
def log_debug(msg: str, **kwargs):
    """记录 DEBUG 日志"""
    get_logger().debug(msg, **kwargs)


def log_info(msg: str, **kwargs):
    """记录 INFO 日志"""
    get_logger().info(msg, **kwargs)


def log_warning(msg: str, **kwargs):
    """记录 WARNING 日志"""
    get_logger().warning(msg, **kwargs)


def log_error(msg: str, **kwargs):
    """记录 ERROR 日志"""
    get_logger().error(msg, **kwargs)


def log_critical(msg: str, **kwargs):
    """记录 CRITICAL 日志"""
    get_logger().critical(msg, **kwargs)


def log_exception(msg: str, **kwargs):
    """记录异常日志"""
    get_logger().exception(msg, **kwargs)
