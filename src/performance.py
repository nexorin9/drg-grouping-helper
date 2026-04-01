"""
DRG 分组辅助核查工具 - 性能优化模块

提供缓存机制、规则匹配优化、懒加载和性能监控功能
"""

import functools
import hashlib
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar
from datetime import datetime
import threading

from models import MedicalRecord

# 配置日志
logger = logging.getLogger("drg_performance")


class LRUCache:
    """
    LRU（最近最少使用）缓存实现

    用于缓存 DRG 分组结果，避免对相同病案的重复计算
    """

    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._cache: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        """获取缓存值"""
        with self._lock:
            if key in self._cache:
                # 移动到末尾（最近使用）
                self._cache.move_to_end(key)
                self._hits += 1
                return self._cache[key]
            self._misses += 1
            return None

    def put(self, key: str, value: Any) -> None:
        """设置缓存值"""
        with self._lock:
            if key in self._cache:
                # 更新已有值
                self._cache.move_to_end(key)
            else:
                # 添加新值
                if len(self._cache) >= self.max_size:
                    # 删除最旧的项
                    self._cache.popitem(last=False)
            self._cache[key] = value

    def clear(self) -> None:
        """清空缓存"""
        with self._lock:
            self._cache.clear()
            self._hits = 0
            self._misses = 0

    def get_stats(self) -> Dict[str, Any]:
        """获取缓存统计信息"""
        with self._lock:
            total = self._hits + self._misses
            hit_rate = self._hits / total if total > 0 else 0.0
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate": round(hit_rate, 4)
            }


class MedicalRecordHasher:
    """
    病案哈希器

    将病案对象转换为哈希键，用于缓存查找
    """

    @staticmethod
    def hash_record(record: MedicalRecord) -> str:
        """
        计算病案的哈希值

        哈希基于：主诊断编码 + 所有手术编码（按字母排序）+ MDC分类
        这样相同诊断组合的病案会命中相同的缓存

        Args:
            record: 病案对象

        Returns:
            哈希字符串
        """
        parts = []

        # 添加主诊断编码
        primary = record.primary_diagnosis
        if primary:
            parts.append(f"PD:{primary.code.upper()}")

        # 添加所有附诊编码（排序保证顺序一致）
        secondary_codes = sorted([d.code.upper() for d in record.secondary_diagnoses])
        for code in secondary_codes:
            parts.append(f"SD:{code}")

        # 添加手术编码（排序保证顺序一致）
        op_codes = sorted([o.code.upper() for o in record.operations])
        for code in op_codes:
            parts.append(f"OP:{code}")

        # 组合成字符串
        key_string = "|".join(parts)

        # 计算 MD5 哈希
        return hashlib.md5(key_string.encode('utf-8')).hexdigest()


# 全局缓存实例
_drg_result_cache = LRUCache(max_size=2000)


def cached_group(func: Callable) -> Callable:
    """
    分组结果缓存装饰器

    使用病案哈希值作为缓存键，缓存 DRG 分组结果
    """
    @functools.wraps(func)
    def wrapper(self, record: MedicalRecord, *args, **kwargs):
        # 计算哈希键
        cache_key = MedicalRecordHasher.hash_record(record)

        # 尝试从缓存获取
        cached_result = _drg_result_cache.get(cache_key)
        if cached_result is not None:
            logger.debug(f"缓存命中: {record.patient_id} -> {cached_result.drg_group.code if cached_result.drg_group else 'None'}")
            return cached_result

        # 执行原函数
        result = func(self, record, *args, **kwargs)

        # 存入缓存
        _drg_result_cache.put(cache_key, result)
        logger.debug(f"缓存存储: {record.patient_id}")

        return result

    return wrapper


def get_cache_stats() -> Dict[str, Any]:
    """获取全局缓存统计"""
    return _drg_result_cache.get_stats()


def clear_cache() -> None:
    """清空全局缓存"""
    _drg_result_cache.clear()
    logger.info("DRG 分组结果缓存已清空")


class PerformanceMonitor:
    """
    性能监控器

    记录各操作耗时，用于性能分析和优化
    """

    def __init__(self):
        self._timings: Dict[str, List[float]] = {}
        self._lock = threading.Lock()
        self._enabled = True

    def enable(self) -> None:
        """启用性能监控"""
        self._enabled = True

    def disable(self) -> None:
        """禁用性能监控"""
        self._enabled = False

    def record(self, operation: str, duration: float) -> None:
        """
        记录操作耗时

        Args:
            operation: 操作名称
            duration: 耗时（秒）
        """
        if not self._enabled:
            return

        with self._lock:
            if operation not in self._timings:
                self._timings[operation] = []
            self._timings[operation].append(duration)

    def get_stats(self) -> Dict[str, Any]:
        """
        获取性能统计

        Returns:
            各操作的统计信息
        """
        with self._lock:
            stats = {}
            for op, times in self._timings.items():
                if times:
                    stats[op] = {
                        "count": len(times),
                        "total": round(sum(times), 4),
                        "avg": round(sum(times) / len(times), 4),
                        "min": round(min(times), 4),
                        "max": round(max(times), 4)
                    }
            return stats

    def clear(self) -> None:
        """清空性能记录"""
        with self._lock:
            self._timings.clear()

    def log_stats(self) -> None:
        """将性能统计写入日志"""
        stats = self.get_stats()
        if not stats:
            logger.info("暂无性能统计数据")
            return

        logger.info("=== 性能统计 ===")
        for op, stat in sorted(stats.items()):
            logger.info(
                f"{op}: 调用 {stat['count']} 次, "
                f"总耗时 {stat['total']}s, 平均 {stat['avg']}s, "
                f"最快 {stat['min']}s, 最慢 {stat['max']}s"
            )


class Timer:
    """
    计时器上下文管理器

    使用方法:
        with Timer("operation_name"):
            # 执行操作
            pass
    """

    def __init__(self, operation: str, monitor: Optional[PerformanceMonitor] = None, log: bool = True):
        self.operation = operation
        self.monitor = monitor
        self.log = log
        self.start_time: float = 0
        self.duration: float = 0

    def __enter__(self):
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.duration = time.perf_counter() - self.start_time

        if self.monitor:
            self.monitor.record(self.operation, self.duration)

        if self.log:
            logger.debug(f"{self.operation}: {self.duration:.4f}s")

        return False


# 全局性能监控器
_performance_monitor = PerformanceMonitor()


def get_performance_monitor() -> PerformanceMonitor:
    """获取全局性能监控器"""
    return _performance_monitor


class LazyRecordIterator:
    """
    懒加载病案迭代器

    逐条读取病案数据，避免一次性加载全部数据到内存
    适用于超大文件的处理场景
    """

    def __init__(
        self,
        file_path: str,
        parser: Any,
        chunk_size: int = 100
    ):
        """
        Args:
            file_path: 数据文件路径
            parser: 数据解析器（需支持分块读取）
            chunk_size: 每块记录数
        """
        self.file_path = file_path
        self.parser = parser
        self.chunk_size = chunk_size
        self._chunks_cache: Dict[int, List[MedicalRecord]] = {}
        self._total_chunks: Optional[int] = None
        self._lock = threading.Lock()

    def get_total_chunks(self) -> int:
        """获取总块数"""
        if self._total_chunks is not None:
            return self._total_chunks

        # 估算总块数（实际读取时可能调整）
        from data_parser import ChunkedFileReader
        reader = ChunkedFileReader(self.file_path, self.chunk_size)
        self._total_chunks = (reader.get_total_lines() + self.chunk_size - 1) // self.chunk_size
        return self._total_chunks

    def get_chunk(self, chunk_index: int) -> List[MedicalRecord]:
        """
        获取指定块的数据

        Args:
            chunk_index: 块索引（从 0 开始）

        Returns:
            该块的病案列表
        """
        # 先检查缓存
        with self._lock:
            if chunk_index in self._chunks_cache:
                return self._chunks_cache[chunk_index]

        # 懒加载：从文件读取
        from data_parser import ChunkedFileReader
        reader = ChunkedFileReader(self.file_path, self.chunk_size)

        chunk_data = []
        for i, chunk in enumerate(reader.read_chunks()):
            if i == chunk_index:
                chunk_data = chunk
                break

        # 缓存结果（限制缓存大小）
        with self._lock:
            if len(self._chunks_cache) < 10:  # 最多缓存 10 个块
                self._chunks_cache[chunk_index] = chunk_data

        return chunk_data

    def iterate(self):
        """
        迭代器生成器

        使用方法:
            for record in lazy_iterator.iterate():
                # 处理单条记录
                pass
        """
        from data_parser import ChunkedFileReader
        reader = ChunkedFileReader(self.file_path, self.chunk_size)

        for chunk in reader.read_chunks():
            for record in chunk:
                yield record

    def clear_cache(self) -> None:
        """清空块缓存"""
        with self._lock:
            self._chunks_cache.clear()


def optimize_fnmatch_patterns(patterns: List[str]) -> List[Any]:
    """
    优化 fnmatch 模式列表

    将 fnmatch 模式转换为预编译的正则表达式，提升匹配速度

    Args:
        patterns: fnmatch 模式列表

    Returns:
        编译后的正则表达式列表
    """
    import re

    compiled = []
    for pattern in patterns:
        # 将 fnmatch 模式转换为正则表达式
        regex_pattern = pattern.replace('.', r'\.')
        regex_pattern = regex_pattern.replace('*', '.*')
        regex_pattern = regex_pattern.replace('?', '.')
        regex_pattern = f'^{regex_pattern}$'
        compiled.append(re.compile(regex_pattern, re.IGNORECASE))

    return compiled


def create_optimized_matcher(patterns: List[str]) -> Callable[[str], bool]:
    """
    创建优化的匹配函数

    返回一个函数，输入字符串，判定是否匹配任一模式

    Args:
        patterns: 模式列表

    Returns:
        匹配函数
    """
    if not patterns:
        return lambda x: True

    compiled = optimize_fnmatch_patterns(patterns)

    def matcher(text: str) -> bool:
        text_upper = text.upper()
        return any(p.match(text_upper) for p in compiled)

    return matcher
