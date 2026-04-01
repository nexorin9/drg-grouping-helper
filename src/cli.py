"""
DRG 分组辅助核查工具 - CLI 命令行界面

提供命令行工具，支持批量处理和交互式查询
"""

import sys
import json
import argparse
from pathlib import Path
from typing import List, Optional
from datetime import datetime

# 添加 src 目录到路径以便导入
sys.path.insert(0, str(Path(__file__).parent))

from models import MedicalRecord, Diagnosis, Operation, DiagnosisType, OperationType
from data_parser import DataParser
from rules_engine import DRGRulesEngine
from diff_analyzer import DiffAnalyzer
from batch_processor import BatchProcessor, ChunkedFileReader
from exporter import DRGExporter
from exceptions import (
    DRGBaseException,
    DRGDataException,
    DRGRuleException,
    DRGGroupException,
    DRGFileException,
    ErrorCode,
    data_error,
    rule_error,
    group_error,
    file_error,
    handle_cli_exception
)


class DRGCLI:
    """DRG 分组辅助工具 CLI 主类"""

    def __init__(self, rules_path: Optional[str] = None):
        self.rules_path = rules_path or self._find_default_rules()
        self.engine = DRGRulesEngine()
        self.diff_analyzer = DiffAnalyzer()
        self.data_parser = DataParser()

        if self.rules_path and Path(self.rules_path).exists():
            self.engine.load_rules(self.rules_path)
        else:
            # 使用内置默认规则
            self._load_default_rules()

    def _find_default_rules(self) -> Optional[str]:
        """查找默认规则文件"""
        possible_paths = [
            Path(__file__).parent.parent / "data" / "sample_drg_rules.yaml",
            Path(__file__).parent.parent / "data" / "sample_drg_rules.yml",
            Path(__file__).parent.parent / "config" / "drg_rules.yaml",
        ]
        for p in possible_paths:
            if p.exists():
                return str(p)
        return None

    def _load_default_rules(self) -> None:
        """加载内置默认规则"""
        default_rules = {
            "drg_groups": [
                {
                    "code": "FR19",
                    "name": "肺部感染/炎症，伴合并症",
                    "mdc_code": "J",
                    "weight": 1.2,
                    "standard_cost": 8500.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*", "J44*"]},
                            "priority": 1,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "FR29",
                    "name": "肺部感染/炎症，不伴合并症",
                    "mdc_code": "J",
                    "weight": 0.9,
                    "standard_cost": 6000.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["J18*", "J44*"]},
                            "priority": 2,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "IJ19",
                    "name": "心脏衰竭及休克，伴合并症",
                    "mdc_code": "I",
                    "weight": 1.5,
                    "standard_cost": 12000.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["I50*", "I51*"]},
                            "priority": 1,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "IJ29",
                    "name": "心脏衰竭及休克，不伴合并症",
                    "mdc_code": "I",
                    "weight": 1.0,
                    "standard_cost": 8000.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["I50*", "I51*"]},
                            "priority": 2,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "GS19",
                    "name": "胆囊/胆管疾病，伴合并症",
                    "mdc_code": "K",
                    "weight": 1.3,
                    "standard_cost": 9500.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["K80*", "K81*"]},
                            "priority": 1,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "GS29",
                    "name": "胆囊/胆管疾病，不伴合并症",
                    "mdc_code": "K",
                    "weight": 1.0,
                    "standard_cost": 7000.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["K80*", "K81*"]},
                            "priority": 2,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "BT29",
                    "name": "颅内出血",
                    "mdc_code": "B",
                    "weight": 2.0,
                    "standard_cost": 18000.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["B15*", "B16*"]},
                            "priority": 1,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                },
                {
                    "code": "ES39",
                    "name": "糖尿病，伴合并症",
                    "mdc_code": "E",
                    "weight": 1.1,
                    "standard_cost": 7500.0,
                    "rules": [
                        {
                            "condition": {"diagnoses": ["E10*", "E11*"]},
                            "priority": 1,
                            "requires": [],
                            "excludes": []
                        }
                    ]
                }
            ]
        }
        self.engine.load_rules_from_dict(default_rules)

    def classify_single(self, medical_record: MedicalRecord) -> dict:
        """单条病案分类"""
        result = self.engine.group(medical_record)
        diffs = self.diff_analyzer.analyze(medical_record, result)
        report = self.diff_analyzer.analyze_and_report(medical_record, result)
        return report

    def classify_batch(self, medical_records: List[MedicalRecord]) -> List[dict]:
        """批量病案分类"""
        results = []
        for mr in medical_records:
            result = self.engine.group(mr)
            report = self.diff_analyzer.analyze_and_report(mr, result)
            results.append(report)
        return results

    def generate_diff_report(self, medical_record: MedicalRecord) -> str:
        """生成差异分析报告"""
        result = self.engine.group(medical_record)
        diffs = self.diff_analyzer.analyze(medical_record, result)
        return self.diff_analyzer.generate_explanation(diffs)

    def generate_appeal_draft(self, medical_record: MedicalRecord) -> str:
        """生成申诉材料草稿"""
        result = self.engine.group(medical_record)
        diffs = self.diff_analyzer.analyze(medical_record, result)
        return self.diff_analyzer.generate_appeal_draft(medical_record, result, diffs)


def create_parser() -> argparse.ArgumentParser:
    """创建 CLI 参数解析器"""
    parser = argparse.ArgumentParser(
        prog="drg-helper",
        description="DRG 分组辅助核查工具 - 帮助医保办和病案室快速发现 DRG 分组异常",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 单条病案分组
  drg-helper single --patient-id P001 --diagnosis J18.901 --name 肺炎

  # 批量处理病案数据
  drg-helper batch --input data/medical_records.csv --output results.json

  # 输出差异分析报告
  drg-helper diff --input data/medical_records.csv

  # 生成申诉材料
  drg-helper appeal --patient-id P001 --input data/medical_records.csv
        """
    )

    # 全局参数
    parser.add_argument(
        "--rules",
        "-r",
        type=str,
        default=None,
        help="DRG 规则文件路径（YAML/JSON）"
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="显示详细输出"
    )

    # 子命令
    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # single 子命令
    single_parser = subparsers.add_parser(
        "single",
        help="单条病案 DRG 分组查询"
    )
    single_parser.add_argument("--patient-id", "-p", type=str, required=True, help="患者ID/病案号")
    single_parser.add_argument("--diagnosis", "-d", type=str, required=True, help="主诊断编码（如 J18.901）")
    single_parser.add_argument("--name", "-n", type=str, default="", help="诊断名称")
    single_parser.add_argument("--secondary", "-s", type=str, nargs="*", help="附诊编码列表")
    single_parser.add_argument("--operation", "-o", type=str, help="手术操作编码")
    single_parser.add_argument("--op-name", type=str, help="手术操作名称")
    single_parser.add_argument("--gender", "-g", type=str, choices=["男", "女"], help="性别")
    single_parser.add_argument("--age", "-a", type=int, help="年龄")
    single_parser.add_argument("--department", "-dept", type=str, help="科室")
    single_parser.add_argument("--admission-date", type=str, help="入院日期（YYYY-MM-DD）")
    single_parser.add_argument("--discharge-date", type=str, help="出院日期（YYYY-MM-DD）")
    single_parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["json", "text"],
        default="text",
        help="输出格式（默认: text）"
    )

    # batch 子命令
    batch_parser = subparsers.add_parser(
        "batch",
        help="批量处理病案数据"
    )
    batch_parser.add_argument("--input", "-i", type=str, required=True, help="输入文件路径（CSV/Excel/JSON）")
    batch_parser.add_argument("--output", "-o", type=str, default=None, help="输出文件路径（JSON）")
    batch_parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["json", "csv", "text"],
        default="json",
        help="输出格式（默认: json）"
    )
    batch_parser.add_argument("--show-errors", action="store_true", help="仅显示有错误的记录")
    batch_parser.add_argument("--show-warnings", action="store_true", help="仅显示有警告的记录")
    batch_parser.add_argument("--chunk-size", "-c", type=int, default=500, help="每批处理记录数（默认: 500）")
    batch_parser.add_argument("--workers", "-w", type=int, default=None, help="并发工作进程/线程数（默认: CPU核数-1）")
    batch_parser.add_argument("--concurrent", action="store_true", help="启用并发处理（多进程）")
    batch_parser.add_argument("--no-checkpoint", action="store_true", help="禁用断点恢复功能")
    batch_parser.add_argument("--no-progress", action="store_true", help="禁用进度条显示")
    batch_parser.add_argument("--checkpoint-name", type=str, default=None, help="检查点文件名（用于区分不同任务）")
    batch_parser.add_argument("--resume/--no-resume", default=True, dest="resume", help="从断点恢复（默认: 启用）")

    # diff 子命令
    diff_parser = subparsers.add_parser(
        "diff",
        help="输出差异分析报告"
    )
    diff_parser.add_argument("--input", "-i", type=str, required=True, help="输入文件路径")
    diff_parser.add_argument("--patient-id", "-p", type=str, help="指定病案号（不指定则处理全部）")
    diff_parser.add_argument("--output", "-o", type=str, help="输出文件路径")
    diff_parser.add_argument(
        "--format",
        "-f",
        type=str,
        choices=["json", "text"],
        default="text",
        help="输出格式（默认: text）"
    )

    # appeal 子命令
    appeal_parser = subparsers.add_parser(
        "appeal",
        help="生成申诉材料"
    )
    appeal_parser.add_argument("--input", "-i", type=str, required=True, help="输入文件路径")
    appeal_parser.add_argument("--patient-id", "-p", type=str, required=True, help="病案号")
    appeal_parser.add_argument("--output", "-o", type=str, help="输出文件路径")

    # export 子命令
    export_parser = subparsers.add_parser(
        "export",
        help="导出分析结果为多种格式"
    )
    export_parser.add_argument("--input", "-i", type=str, required=True, help="输入文件路径（JSON格式的分组结果）")
    export_parser.add_argument("--output-dir", "-o", type=str, default="output", help="输出目录（默认: output）")
    export_parser.add_argument(
        "--formats",
        "-f",
        type=str,
        nargs="+",
        choices=["csv", "excel", "json", "html", "word", "all"],
        default=["all"],
        help="导出格式（默认: all）"
    )
    export_parser.add_argument("--prefix", "-p", type=str, default="drg_export", help="输出文件名前缀（默认: drg_export）")
    export_parser.add_argument("--title", type=str, default="DRG分组申诉材料", help="Word文档标题（仅Word格式）")

    return parser


def build_medical_record_from_args(args) -> MedicalRecord:
    """从命令行参数构建病案对象"""
    from datetime import date

    # 处理入院/出院日期
    admission_date = date.today()
    discharge_date = date.today()

    if args.admission_date:
        try:
            admission_date = datetime.strptime(args.admission_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    if args.discharge_date:
        try:
            discharge_date = datetime.strptime(args.discharge_date, "%Y-%m-%d").date()
        except ValueError:
            pass

    # 构建诊断列表
    diagnoses = [
        Diagnosis(
            code=args.diagnosis,
            name=args.name or "",
            type=DiagnosisType.PRIMARY
        )
    ]

    # 添加附诊
    if args.secondary:
        for sec_code in args.secondary:
            diagnoses.append(Diagnosis(
                code=sec_code,
                name="",
                type=DiagnosisType.SECONDARY
            ))

    # 构建手术操作
    operations = []
    if args.operation:
        operations.append(Operation(
            code=args.operation,
            name=args.op_name or "",
            date=admission_date,
            type=OperationType.SURGERY
        ))

    return MedicalRecord(
        patient_id=args.patient_id,
        admission_date=admission_date,
        discharge_date=discharge_date,
        diagnoses=diagnoses,
        operations=operations,
        gender=args.gender,
        age=args.age,
        department=args.department
    )


def handle_single(args, cli: DRGCLI) -> int:
    """处理 single 命令"""
    medical_record = build_medical_record_from_args(args)
    report = cli.classify_single(medical_record)

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_single_report_text(medical_record, report)

    return 0


def _print_single_report_text(mr: MedicalRecord, report: dict) -> None:
    """格式化输出单条报告"""
    print("=" * 60)
    print(f"病案号：{mr.patient_id}")
    print(f"入院日期：{mr.admission_date}  出院日期：{mr.discharge_date}")
    if mr.department:
        print(f"科室：{mr.department}")
    if mr.gender and mr.age:
        print(f"患者：{mr.gender}  {mr.age}岁")

    primary = mr.primary_diagnosis
    if primary:
        print(f"\n主诊断：{primary.code}（{primary.name}）")

    if mr.secondary_diagnoses:
        print("附诊：")
        for sec in mr.secondary_diagnoses:
            print(f"  - {sec.code}（{sec.name}）")

    if mr.operations:
        print("\n手术操作：")
        for op in mr.operations:
            print(f"  - {op.code}（{op.name}）")

    print("\n" + "-" * 60)
    print(f"DRG 分组结果：{report.get('drg_group', '未匹配')}")

    diffs = report.get("diffs", [])
    if diffs:
        print(f"\n共发现 {len(diffs)} 项差异：")

        errors = [d for d in diffs if d.get("severity") == "error"]
        warnings = [d for d in diffs if d.get("severity") == "warning"]
        infos = [d for d in diffs if d.get("severity") == "info"]

        if errors:
            print("\n【需修正的错误】")
            for d in errors:
                print(f"  • {d.get('description', '')}")
                if d.get("suggestion"):
                    print(f"    建议：{d.get('suggestion')}")

        if warnings:
            print("\n【需要注意的问题】")
            for d in warnings:
                print(f"  • {d.get('description', '')}")
                if d.get("suggestion"):
                    print(f"    建议：{d.get('suggestion')}")

        if infos:
            print("\n【供参考的信息】")
            for d in infos:
                print(f"  • {d.get('description', '')}")
    else:
        print("\n未发现明显差异。")

    print("\n" + "=" * 60)


def handle_batch(args, cli: DRGCLI) -> int:
    """处理 batch 命令"""
    input_path = Path(args.input)

    if not input_path.exists():
        print(f"错误：输入文件不存在: {args.input}", file=sys.stderr)
        return 1

    # 创建批量处理器
    processor = BatchProcessor(
        rules_path=args.rules,
        chunk_size=args.chunk_size,
        max_workers=args.workers,
        enable_checkpoint=not args.no_checkpoint,
        enable_progress=not args.no_progress
    )

    try:
        if args.concurrent:
            # 使用并发处理
            print(f"正在并发处理病案数据（{args.workers or '自动'} 个工作进程）...")
            stats = processor.process_with_concurrency(
                input_path=str(input_path),
                output_path=args.output,
                format=args.format,
                use_multiprocessing=True
            )
        else:
            # 使用分片+断点恢复处理
            print(f"正在批量处理病案数据（每批 {args.chunk_size} 条）...")
            stats = processor.process_file(
                input_path=str(input_path),
                output_path=args.output,
                format=args.format,
                checkpoint_name=args.checkpoint_name,
                resume=args.resume
            )

        # 显示统计信息
        print("\n" + "=" * 60)
        print("处理完成！")
        print(f"总记录数: {stats.total}")
        print(f"成功: {stats.succeeded}")
        print(f"失败: {stats.failed}")
        if stats.start_time and stats.end_time:
            duration = (stats.end_time - stats.start_time).total_seconds()
            print(f"耗时: {duration:.2f} 秒")
            if stats.total > 0:
                print(f"速度: {stats.total / duration:.2f} 条/秒")
        print("=" * 60)

        # 如果有错误，显示简要信息
        if stats.errors:
            print(f"\n共有 {len(stats.errors)} 条错误记录，详见错误日志。")
            if args.verbose:
                for err in stats.errors[:5]:  # 只显示前5条
                    print(f"  - 病案号: {err['patient_id']} | 错误: {err['error']}")

    except Exception as e:
        print(f"错误：批量处理失败: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1

    return 0


def _print_results_csv(results: List[dict]) -> None:
    """CSV 格式输出批量结果"""
    print("病案号,主诊断,DRG组,是否有错误,是否有警告,差异数量")
    for r in results:
        print(f"{r.get('patient_id')},{r.get('primary_diagnosis')},{r.get('drg_group')},"
              f"{r.get('has_errors')},{r.get('has_warnings')},{len(r.get('diffs', []))}")


def _print_results_text(results: List[dict]) -> None:
    """文本格式输出批量结果"""
    print("\n" + "=" * 80)
    print(f"{'病案号':<15} {'主诊断':<12} {'DRG组':<10} {'状态':<20} {'差异数'}")
    print("-" * 80)

    for r in results:
        patient_id = r.get("patient_id", "")
        primary = r.get("primary_diagnosis") or ""
        drg = r.get("drg_group") or "未匹配"
        diffs = r.get("diffs", [])

        status = "正常"
        if r.get("has_errors"):
            status = "有错误"
        elif r.get("has_warnings"):
            status = "有警告"

        print(f"{patient_id:<15} {primary:<12} {drg:<10} {status:<20} {len(diffs)}")

    print("-" * 80)
    print(f"共 {len(results)} 条记录")


def handle_diff(args, cli: DRGCLI) -> int:
    """处理 diff 命令"""
    input_path = Path(args.input)

    if not input_path.exists():
        print(f"错误：输入文件不存在: {args.input}", file=sys.stderr)
        return 1

    try:
        records = cli.data_parser.parse(str(input_path))
    except Exception as e:
        print(f"错误：解析输入文件失败: {e}", file=sys.stderr)
        return 1

    # 按病案号过滤
    if args.patient_id:
        records = [r for r in records if r.patient_id == args.patient_id]
        if not records:
            print(f"错误：未找到病案号 {args.patient_id}", file=sys.stderr)
            return 1

    outputs = []
    for mr in records:
        diff_report = cli.generate_diff_report(mr)
        outputs.append({
            "patient_id": mr.patient_id,
            "primary_diagnosis": mr.primary_diagnosis.code if mr.primary_diagnosis else None,
            "report": diff_report
        })

    if args.output:
        output_path = Path(args.output)
        with open(output_path, "w", encoding="utf-8") as f:
            if args.format == "json":
                json.dump(outputs, f, ensure_ascii=False, indent=2)
            else:
                for item in outputs:
                    f.write(f"病案号：{item['patient_id']}\n")
                    f.write("-" * 60 + "\n")
                    f.write(item["report"])
                    f.write("\n\n")
        print(f"差异分析报告已保存到: {args.output}")
    else:
        if args.format == "json":
            print(json.dumps(outputs, ensure_ascii=False, indent=2))
        else:
            for item in outputs:
                print(f"病案号：{item['patient_id']}")
                print("-" * 60)
                print(item["report"])
                print()

    return 0


def handle_appeal(args, cli: DRGCLI) -> int:
    """处理 appeal 命令"""
    input_path = Path(args.input)

    if not input_path.exists():
        print(f"错误：输入文件不存在: {args.input}", file=sys.stderr)
        return 1

    try:
        records = cli.data_parser.parse(str(input_path))
    except Exception as e:
        print(f"错误：解析输入文件失败: {e}", file=sys.stderr)
        return 1

    # 查找指定病案
    target_record = None
    for r in records:
        if r.patient_id == args.patient_id:
            target_record = r
            break

    if not target_record:
        print(f"错误：未找到病案号 {args.patient_id}", file=sys.stderr)
        return 1

    appeal_draft = cli.generate_appeal_draft(target_record)

    if args.output:
        output_path = Path(args.output)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(appeal_draft)
        print(f"申诉材料草稿已保存到: {args.output}")
    else:
        print(appeal_draft)

    return 0


def handle_export(args, cli: DRGCLI) -> int:
    """处理 export 命令"""
    import os
    from exporter import export_drg_results

    input_path = Path(args.input)

    if not input_path.exists():
        print(f"错误：输入文件不存在: {args.input}", file=sys.stderr)
        return 1

    # 创建输出目录
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        # 读取输入文件
        with open(input_path, 'r', encoding='utf-8') as f:
            import json
            data = json.load(f)

        # 解析记录
        records = []
        for item in data.get("records", []):
            mr_dict = item.get("medical_record", {})
            result_dict = item.get("drg_result")
            diffs_dict = item.get("diffs", [])

            medical_record = MedicalRecord.from_dict(mr_dict)

            # 构建 DRGResult
            from models import DRGResult, DRGGroup, DiffResult

            result = None
            if result_dict:
                drg_group = None
                if result_dict.get("drg_group"):
                    drg_group = DRGGroup.from_dict(result_dict["drg_group"])
                alternative_groups = []
                if result_dict.get("alternative_groups"):
                    alternative_groups = [DRGGroup.from_dict(g) for g in result_dict["alternative_groups"]]

                result = DRGResult(
                    medical_record=medical_record,
                    drg_group=drg_group,
                    alternative_groups=alternative_groups,
                    reason=result_dict.get("reason", ""),
                    score=result_dict.get("score", 0.0),
                    matched_rules=result_dict.get("matched_rules", []),
                    warnings=result_dict.get("warnings", [])
                )

            # 解析差异
            diffs = []
            for d in diffs_dict:
                diff_result = None
                if result:
                    diff_result = DRGResult(
                        medical_record=medical_record,
                        drg_group=result.drg_group
                    )
                diffs.append(DiffResult(
                    result=diff_result,
                    diff_type=d.get("diff_type", ""),
                    description=d.get("description", ""),
                    suggestion=d.get("suggestion", ""),
                    severity=d.get("severity", "info")
                ))

            records.append({
                "medical_record": medical_record,
                "result": result,
                "diffs": diffs
            })

        if not records:
            print("错误：输入文件中没有可导出的记录", file=sys.stderr)
            return 1

        # 确定导出格式
        formats = args.formats
        if "all" in formats:
            formats = ["csv", "excel", "json", "html", "word"]

        # 导出
        print(f"正在导出 {len(records)} 条记录...")
        print(f"输出目录: {output_dir}")
        print(f"导出格式: {', '.join(formats)}")

        results = export_drg_results(
            records=records,
            output_dir=str(output_dir),
            formats=formats,
            filename_prefix=args.prefix
        )

        # 显示结果
        print("\n" + "=" * 60)
        print("导出完成！")
        print("=" * 60)
        for fmt, path in results.items():
            if path and not path.startswith("Error"):
                print(f"  {fmt.upper()}: {path}")
            else:
                print(f"  {fmt.upper()}: 失败 - {path}")

    except Exception as e:
        print(f"错误：导出失败: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1

    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """CLI 主入口"""
    parser = create_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    # 初始化 CLI
    cli = DRGCLI(rules_path=args.rules)

    # 根据子命令分发处理
    try:
        if args.command == "single":
            return handle_single(args, cli)
        elif args.command == "batch":
            return handle_batch(args, cli)
        elif args.command == "diff":
            return handle_diff(args, cli)
        elif args.command == "appeal":
            return handle_appeal(args, cli)
        elif args.command == "export":
            return handle_export(args, cli)
        else:
            parser.print_help()
            return 0
    except DRGBaseException as e:
        return handle_cli_exception(e, verbose=args.verbose)
    except Exception as e:
        return handle_cli_exception(e, verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())