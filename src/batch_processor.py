"""
DRG 分组辅助核查工具 - 批量处理器

支持大文件分片处理、进度显示、错误日志、中断恢复和并发处理
"""

import csv
import json
import logging
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Callable, Iterator, Any, Dict
from dataclasses import dataclass, field
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from multiprocessing import cpu_count
import threading
import io

try:
    from tqdm import tqdm
    TQDM_SUPPORT = True
except ImportError:
    TQDM_SUPPORT = False

from models import MedicalRecord
from data_parser import DataParser, CSVParser, ExcelParser, JSONParser
from performance import (
    Timer,
    get_performance_monitor,
    LazyRecordIterator,
    get_cache_stats,
    clear_cache
)


@dataclass
class ProcessingStats:
    """处理统计信息"""
    total: int = 0
    processed: int = 0
    succeeded: int = 0
    failed: int = 0
    errors: List[Dict[str, str]] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def increment_processed(self):
        with self.lock:
            self.processed += 1

    def increment_succeeded(self):
        with self.lock:
            self.succeeded += 1

    def increment_failed(self):
        with self.lock:
            self.failed += 1

    def add_error(self, patient_id: str, error: str):
        with self.lock:
            self.errors.append({
                "patient_id": patient_id,
                "error": error,
                "timestamp": datetime.now().isoformat()
            })

    def to_dict(self) -> dict:
        duration = None
        if self.start_time and self.end_time:
            duration = (self.end_time - self.start_time).total_seconds()
        return {
            "total": self.total,
            "processed": self.processed,
            "succeeded": self.succeeded,
            "failed": self.failed,
            "duration_seconds": duration,
            "errors": self.errors
        }


class CheckpointManager:
    """检查点管理器 - 支持中断恢复"""

    def __init__(self, checkpoint_file: str):
        self.checkpoint_file = Path(checkpoint_file)
        self.processed_ids: set = set()
        self._load()

    def _load(self):
        """从文件加载已处理的记录ID"""
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.processed_ids = set(data.get("processed_ids", []))
            except Exception:
                self.processed_ids = set()

    def save(self):
        """保存检查点"""
        self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.checkpoint_file, 'w', encoding='utf-8') as f:
            json.dump({
                "processed_ids": list(self.processed_ids),
                "timestamp": datetime.now().isoformat()
            }, f, ensure_ascii=False)

    def is_processed(self, patient_id: str) -> bool:
        return patient_id in self.processed_ids

    def mark_processed(self, patient_id: str):
        self.processed_ids.add(patient_id)

    def clear(self):
        """清除检查点"""
        self.processed_ids.clear()
        if self.checkpoint_file.exists():
            self.checkpoint_file.unlink()


class ErrorLogger:
    """错误日志记录器"""

    def __init__(self, log_file: Optional[str] = None):
        self.log_file = Path(log_file) if log_file else None
        self.logger = self._setup_logger()

    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger("drg_batch_errors")
        logger.setLevel(logging.ERROR)
        logger.handlers.clear()

        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stderr)
        console_handler.setLevel(logging.ERROR)
        formatter = logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s')
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        # 文件处理器
        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.FileHandler(self.log_file, encoding='utf-8')
            file_handler.setLevel(logging.ERROR)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

        return logger

    def log_error(self, patient_id: str, error: str, details: Optional[str] = None):
        msg = f"病案号: {patient_id} - {error}"
        if details:
            msg += f" | 详情: {details}"
        self.logger.error(msg)


class ChunkedFileReader:
    """分块文件读取器 - 支持大文件处理"""

    def __init__(
        self,
        file_path: str,
        chunk_size: int = 1000,
        parser: Optional[DataParser] = None
    ):
        self.file_path = Path(file_path)
        self.chunk_size = chunk_size
        self.parser = parser or DataParser()
        self._total_lines: Optional[int] = None

    def get_total_lines(self) -> int:
        """获取文件总行数"""
        if self._total_lines is not None:
            return self._total_lines

        suffix = self.file_path.suffix.lower()
        if suffix == '.csv':
            with open(self.file_path, 'r', encoding='utf-8-sig') as f:
                self._total_lines = sum(1 for _ in f) - 1  # 减去表头
        elif suffix in ['.xlsx', '.xls']:
            if TQDM_SUPPORT:
                try:
                    import openpyxl
                    wb = openpyxl.load_workbook(self.file_path, read_only=True, data_only=True)
                    sheet = wb.active
                    self._total_lines = sheet.max_row - 1 if sheet.max_row else 0
                    wb.close()
                except Exception:
                    self._total_lines = 0
            else:
                self._total_lines = 0
        elif suffix == '.json':
            with open(self.file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self._total_lines = len(data) if isinstance(data, list) else 1
        else:
            self._total_lines = 0

        return self._total_lines

    def read_chunks(self) -> Iterator[List[MedicalRecord]]:
        """分块读取文件"""
        suffix = self.file_path.suffix.lower()

        if suffix == '.csv':
            yield from self._read_csv_chunks()
        elif suffix in ['.xlsx', '.xls']:
            yield from self._read_excel_chunks()
        elif suffix == '.json':
            yield from self._read_json_chunks()

    def _read_csv_chunks(self) -> Iterator[List[MedicalRecord]]:
        """分块读取 CSV"""
        with open(self.file_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.reader(f)
            header = next(reader)  # 跳过表头

            chunk: List[MedicalRecord] = []
            for line in reader:
                if not line or not line[0].strip():
                    continue

                # 重新构建CSV行
                import io
                line_content = ','.join(line)
                records = self.parser.parse_from_string(
                    header_to_csv(header) + '\n' + line_content,
                    format_hint='csv'
                )
                chunk.extend(records)

                if len(chunk) >= self.chunk_size:
                    yield chunk
                    chunk = []

            if chunk:
                yield chunk

    def _read_excel_chunks(self) -> Iterator[List[MedicalRecord]]:
        """分块读取 Excel"""
        records = self.parser.parse(str(self.file_path))

        for i in range(0, len(records), self.chunk_size):
            yield records[i:i + self.chunk_size]

    def _read_json_chunks(self) -> Iterator[List[MedicalRecord]]:
        """分块读取 JSON"""
        records = self.parser.parse(str(self.file_path))

        for i in range(0, len(records), self.chunk_size):
            yield records[i:i + self.chunk_size]


def header_to_csv(header: List[str]) -> str:
    """将表头列表转换为 CSV 行"""
    return ','.join(f'"{h}"' if ',' in str(h) else str(h) for h in header)


class ProgressBar:
    """跨平台的进度条封装"""

    def __init__(self, total: int, desc: str = "Processing"):
        self.total = total
        self.desc = desc
        self.pbar = None
        if TQDM_SUPPORT:
            self.pbar = tqdm(total=total, desc=desc, unit="条")

    def update(self, n: int = 1):
        if self.pbar:
            self.pbar.update(n)

    def close(self):
        if self.pbar:
            self.pbar.close()

    def set_postfix(self, **kwargs):
        if self.pbar:
            self.pbar.set_postfix(**kwargs)


class BatchProcessor:
    """批量处理器核心类"""

    def __init__(
        self,
        rules_path: Optional[str] = None,
        checkpoint_dir: str = ".checkpoints",
        log_dir: str = "logs",
        chunk_size: int = 500,
        max_workers: int = None,
        enable_checkpoint: bool = True,
        enable_progress: bool = True
    ):
        from rules_engine import DRGRulesEngine
        from diff_analyzer import DiffAnalyzer

        self.rules_path = rules_path
        self.chunk_size = chunk_size
        self.max_workers = max_workers or max(1, cpu_count() - 1)
        self.enable_checkpoint = enable_checkpoint
        self.enable_progress = enable_progress

        # 性能监控
        self.perf_monitor = get_performance_monitor()

        # 初始化引擎
        self.engine = DRGRulesEngine()
        self.diff_analyzer = DiffAnalyzer()
        self.data_parser = DataParser()

        if self.rules_path and Path(self.rules_path).exists():
            self.engine.load_rules(self.rules_path)
        else:
            self._load_default_rules()

        # 目录配置
        self.checkpoint_dir = Path(checkpoint_dir)
        self.log_dir = Path(log_dir)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # 中断标志
        self._interrupted = False
        self._original_sigint = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """处理中断信号"""
        print("\n接收到中断信号，正在保存进度...")
        self._interrupted = True

    def _load_default_rules(self):
        """加载内置默认规则"""
        from rules_engine import DRGRulesEngine
        default_rules = {
            "drg_groups": [
                {"code": "FR19", "name": "肺部感染/炎症，伴合并症", "mdc_code": "J", "weight": 1.2},
                {"code": "FR29", "name": "肺部感染/炎症，不伴合并症", "mdc_code": "J", "weight": 0.9},
                {"code": "IJ19", "name": "心脏衰竭及休克，伴合并症", "mdc_code": "I", "weight": 1.5},
                {"code": "IJ29", "name": "心脏衰竭及休克，不伴合并症", "mdc_code": "I", "weight": 1.0},
                {"code": "GS19", "name": "胆囊/胆管疾病，伴合并症", "mdc_code": "K", "weight": 1.3},
                {"code": "GS29", "name": "胆囊/胆管疾病，不伴合并症", "mdc_code": "K", "weight": 1.0},
                {"code": "BT29", "name": "颅内出血", "mdc_code": "B", "weight": 2.0},
                {"code": "ES39", "name": "糖尿病，伴合并症", "mdc_code": "E", "weight": 1.1}
            ]
        }
        self.engine.load_rules_from_dict(default_rules)

    def process_file(
        self,
        input_path: str,
        output_path: Optional[str] = None,
        format: str = "json",
        checkpoint_name: Optional[str] = None,
        resume: bool = True
    ) -> ProcessingStats:
        """
        批量处理文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            format: 输出格式 (json/csv/text)
            checkpoint_name: 检查点文件名（用于区分不同任务）
            resume: 是否从断点恢复

        Returns:
            ProcessingStats: 处理统计信息
        """
        input_file = Path(input_path)
        if not input_file.exists():
            raise FileNotFoundError(f"输入文件不存在: {input_path}")

        with Timer("process_file", self.perf_monitor):
            # 创建检查点管理器
            checkpoint_name = checkpoint_name or input_file.stem
            checkpoint_file = self.checkpoint_dir / f"{checkpoint_name}.json"
            checkpoint_mgr = CheckpointManager(str(checkpoint_file)) if self.enable_checkpoint else None

            # 如果不恢复且存在检查点，清除旧的
            if checkpoint_mgr and not resume:
                checkpoint_mgr.clear()

            # 创建错误日志
            error_logger = ErrorLogger(str(self.log_dir / f"{checkpoint_name}_errors.log"))

            # 获取文件总行数
            reader = ChunkedFileReader(input_path, self.chunk_size, self.data_parser)
            total_lines = reader.get_total_lines()

            # 初始化统计
            stats = ProcessingStats(total=total_lines, start_time=datetime.now())

            # 如果有检查点，记录已处理数
            if checkpoint_mgr and resume:
                stats.processed = len(checkpoint_mgr.processed_ids)
                stats.succeeded = stats.processed
                print(f"从检查点恢复，已处理 {stats.processed} 条记录")

            # 创建进度条
            pbar = ProgressBar(total_lines, desc="批量处理") if self.enable_progress else None
            if pbar:
                pbar.update(stats.processed)

            # 收集结果
            all_results = []
            chunk_reader = ChunkedFileReader(input_path, self.chunk_size, self.data_parser)

            try:
                for chunk in chunk_reader.read_chunks():
                    if self._interrupted:
                        break

                    # 过滤已处理的记录
                    if checkpoint_mgr:
                        chunk = [r for r in chunk if not checkpoint_mgr.is_processed(r.patient_id)]

                    if not chunk:
                        continue

                    # 处理当前块
                    chunk_results = self._process_chunk(chunk, checkpoint_mgr, error_logger, stats)
                    all_results.extend(chunk_results)

                    # 更新进度
                    if pbar:
                        pbar.update(len(chunk))

                    # 定期保存检查点
                    if checkpoint_mgr and len(chunk_results) > 0:
                        checkpoint_mgr.save()

            finally:
                if pbar:
                    pbar.close()
                stats.end_time = datetime.now()
                signal.signal(signal.SIGINT, self._original_sigint)

            # 保存结果
            if output_path and all_results:
                self._save_results(all_results, output_path, format)

            # 保存错误报告
            if stats.errors:
                error_report_path = self.log_dir / f"{checkpoint_name}_error_report.json"
                with open(error_report_path, 'w', encoding='utf-8') as f:
                    json.dump(stats.to_dict(), f, ensure_ascii=False, indent=2)
                print(f"\n错误报告已保存到: {error_report_path}")

            # 输出性能统计
            cache_stats = get_cache_stats()
            print(f"\n缓存统计: 命中率 {cache_stats.get('hit_rate', 0):.2%}, 命中 {cache_stats.get('hits', 0)} 次")

            return stats

    def _process_chunk(
        self,
        chunk: List[MedicalRecord],
        checkpoint_mgr: Optional[CheckpointManager],
        error_logger: ErrorLogger,
        stats: ProcessingStats
    ) -> List[dict]:
        """处理一块数据"""
        results = []

        for record in chunk:
            if self._interrupted:
                break

            try:
                result = self.engine.group(record)
                report = self.diff_analyzer.analyze_and_report(record, result)
                results.append(report)

                stats.increment_succeeded()
                if checkpoint_mgr:
                    checkpoint_mgr.mark_processed(record.patient_id)

            except Exception as e:
                stats.increment_failed()
                stats.add_error(record.patient_id, str(e))
                error_logger.log_error(record.patient_id, str(e))
                # 添加失败记录到结果
                results.append({
                    "patient_id": record.patient_id,
                    "error": str(e),
                    "status": "failed"
                })

            stats.increment_processed()

        return results

    def process_with_concurrency(
        self,
        input_path: str,
        output_path: Optional[str] = None,
        format: str = "json",
        use_multiprocessing: bool = True
    ) -> ProcessingStats:
        """
        使用并发处理文件

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径
            format: 输出格式
            use_multiprocessing: True=多进程, False=多线程

        Returns:
            ProcessingStats: 处理统计信息
        """
        input_file = Path(input_path)
        if not input_file.exists():
            raise FileNotFoundError(f"输入文件不存在: {input_path}")

        # 创建错误日志
        error_logger = ErrorLogger(str(self.log_dir / "concurrent_errors.log"))

        # 解析所有记录
        records = self.data_parser.parse(input_path)
        total = len(records)

        stats = ProcessingStats(total=total, start_time=datetime.now())
        results: List[Optional[dict]] = [None] * total
        results_lock = threading.Lock()

        # 创建进度条
        pbar = ProgressBar(total, desc="并发处理") if self.enable_progress else None

        def process_single_record(args: tuple) -> dict:
            """处理单条记录（用于并发）"""
            idx, record = args
            try:
                result = self.engine.group(record)
                report = self.diff_analyzer.analyze_and_report(record, result)
                return idx, report
            except Exception as e:
                error_logger.log_error(record.patient_id, str(e))
                return idx, {"patient_id": record.patient_id, "error": str(e), "status": "failed"}

        ExecutorClass = ProcessPoolExecutor if use_multiprocessing else ThreadPoolExecutor

        with ExecutorClass(max_workers=self.max_workers) as executor:
            futures = {executor.submit(process_single_record, (i, r)): i
                       for i, r in enumerate(records)}

            for future in as_completed(futures):
                if self._interrupted:
                    executor.shutdown(wait=False)
                    break

                try:
                    idx, result = future.result(timeout=30)
                    with results_lock:
                        results[idx] = result
                        stats.increment_processed()
                        if result.get("status") != "failed":
                            stats.increment_succeeded()
                        else:
                            stats.increment_failed()

                    if pbar:
                        pbar.update(1)

                except Exception as e:
                    idx = futures[future]
                    with results_lock:
                        results[idx] = {"patient_id": records[idx].patient_id, "error": str(e), "status": "failed"}
                        stats.increment_processed()
                        stats.increment_failed()
                    if pbar:
                        pbar.update(1)

        if pbar:
            pbar.close()
        stats.end_time = datetime.now()

        # 过滤无效结果
        valid_results = [r for r in results if r is not None]

        # 保存结果
        if output_path and valid_results:
            self._save_results(valid_results, output_path, format)

        return stats

    def _save_results(self, results: List[dict], output_path: str, format: str):
        """保存处理结果"""
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        if format == "json":
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
        elif format == "csv":
            with open(output_file, 'w', encoding='utf-8-sig', newline='') as f:
                if results:
                    writer = csv.DictWriter(f, fieldnames=results[0].keys())
                    writer.writeheader()
                    writer.writerows(results)
        elif format == "text":
            with open(output_file, 'w', encoding='utf-8') as f:
                for r in results:
                    f.write(f"病案号: {r.get('patient_id', 'N/A')}\n")
                    f.write(f"主诊断: {r.get('primary_diagnosis', 'N/A')}\n")
                    f.write(f"DRG组: {r.get('drg_group', 'N/A')}\n")
                    f.write(f"状态: {'正常' if not r.get('has_errors') else '有错误'}\n")
                    f.write("-" * 40 + "\n")

        print(f"结果已保存到: {output_path}")


def process_medical_record_worker(args: tuple) -> dict:
    """
    多进程工作函数 - 必须在模块级别定义以便pickle

    Args:
        args: (record_dict, rules_config) 元组

    Returns:
        处理结果字典
    """
    from rules_engine import DRGRulesEngine
    from diff_analyzer import DiffAnalyzer

    record_dict, rules_config = args

    try:
        # 从字典重建病案对象
        from models import MedicalRecord, Diagnosis, Operation, DiagnosisType, OperationType
        from datetime import date

        diagnoses = [
            Diagnosis(
                code=d.get("code", ""),
                name=d.get("name", ""),
                type=DiagnosisType[d.get("type", "SECONDARY")]
            ) for d in record_dict.get("diagnoses", [])
        ]

        operations = [
            Operation(
                code=op.get("code", ""),
                name=op.get("name", ""),
                date=date.fromisoformat(op.get("date")) if op.get("date") else date.today(),
                type=OperationType[op.get("type", "SURGERY")]
            ) for op in record_dict.get("operations", [])
        ]

        record = MedicalRecord(
            patient_id=record_dict.get("patient_id"),
            admission_date=date.fromisoformat(record_dict.get("admission_date")) if record_dict.get("admission_date") else date.today(),
            discharge_date=date.fromisoformat(record_dict.get("discharge_date")) if record_dict.get("discharge_date") else date.today(),
            diagnoses=diagnoses,
            operations=operations,
            gender=record_dict.get("gender"),
            age=record_dict.get("age"),
            department=record_dict.get("department")
        )

        # 初始化引擎（使用共享配置）
        engine = DRGRulesEngine()
        if rules_config:
            engine.load_rules_from_dict(rules_config)

        diff_analyzer = DiffAnalyzer()

        result = engine.group(record)
        report = diff_analyzer.analyze_and_report(record, result)
        return report

    except Exception as e:
        return {
            "patient_id": record_dict.get("patient_id", "UNKNOWN"),
            "error": str(e),
            "status": "failed"
        }