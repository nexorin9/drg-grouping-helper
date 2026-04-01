"""
DRG 分组辅助核查工具 - 数据导出模块

支持多种格式导出：CSV、Excel、JSON、HTML、Word（申诉材料）
"""

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

import pandas as pd
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from models import (
    MedicalRecord,
    DRGResult,
    DiffResult,
    Diagnosis,
    Operation,
    DiagnosisType
)


class BaseExporter:
    """导出器基类"""

    def __init__(self, output_dir: Optional[str] = None):
        """
        初始化导出器

        Args:
            output_dir: 输出目录路径，默认为 None（使用当前目录）
        """
        self.output_dir = Path(output_dir) if output_dir else Path.cwd()
        self.output_dir.mkdir(parents=True, exist_ok=True)


class CSVExporter(BaseExporter):
    """CSV 导出器"""

    def export(
        self,
        records: List[Dict[str, Any]],
        output_path: str
    ) -> str:
        """
        导出为 CSV 格式

        Args:
            records: 病案记录列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        if not records:
            raise ValueError("没有数据可导出")

        # 构建 CSV 数据
        rows = []
        for rec in records:
            medical_record = rec["medical_record"]
            result = rec.get("result")
            diffs = rec.get("diffs", [])

            # 主诊断信息
            primary_diag = medical_record.primary_diagnosis
            primary_diag_code = primary_diag.code if primary_diag else ""
            primary_diag_name = primary_diag.name if primary_diag else ""

            # 附诊信息
            secondary_diags = medical_record.secondary_diagnoses
            secondary_diag_str = "; ".join([f"{d.code} {d.name}" for d in secondary_diags])

            # 手术操作信息
            operations_str = "; ".join([
                f"{o.code} {o.name}({o.date})" for o in medical_record.operations
            ])

            # DRG 分组结果
            drg_code = result.drg_group.code if result and result.drg_group else ""
            drg_name = result.drg_group.name if result and result.drg_group else ""
            drg_mdc = result.drg_group.mdc_code if result and result.drg_group else ""
            drg_weight = result.drg_group.weight if result and result.drg_group else ""
            drg_reason = result.reason if result else ""

            # 备选分组
            alternatives = "; ".join([
                f"{g.code} {g.name}" for g in (result.alternative_groups if result else [])
            ]) or ""

            # 警告信息
            warnings = "; ".join(result.warnings if result else []) or ""

            # 差异信息
            diff_descriptions = "; ".join([d.description for d in diffs]) or ""
            diff_suggestions = "; ".join([d.suggestion for d in diffs if d.suggestion]) or ""

            row = {
                "病案号": medical_record.patient_id,
                "性别": medical_record.gender or "",
                "年龄": medical_record.age or "",
                "科室": medical_record.department or "",
                "入院日期": medical_record.admission_date.strftime("%Y-%m-%d") if medical_record.admission_date else "",
                "出院日期": medical_record.discharge_date.strftime("%Y-%m-%d") if medical_record.discharge_date else "",
                "住院天数": medical_record.stay_days,
                "总费用": medical_record.total_cost or "",
                "主诊断编码": primary_diag_code,
                "主诊断名称": primary_diag_name,
                "附诊信息": secondary_diag_str,
                "手术操作": operations_str,
                "DRG组编码": drg_code,
                "DRG组名称": drg_name,
                "MDC": drg_mdc,
                "权重": drg_weight,
                "分组原因": drg_reason,
                "备选分组": alternatives,
                "警告": warnings,
                "差异描述": diff_descriptions,
                "申诉建议": diff_suggestions,
            }
            rows.append(row)

        # 写入 CSV
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

        return str(output_path)


class ExcelExporter(BaseExporter):
    """Excel 导出器（含样式）"""

    def export(
        self,
        records: List[Dict[str, Any]],
        output_path: str,
        include_summary: bool = True
    ) -> str:
        """
        导出为 Excel 格式（含样式）

        Args:
            records: 病案记录列表
            output_path: 输出文件路径
            include_summary: 是否包含汇总 sheet

        Returns:
            输出文件路径
        """
        if not records:
            raise ValueError("没有数据可导出")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Sheet1: 分组结果
            self._write_results_sheet(records, writer)

            # Sheet2: 差异分析
            self._write_diffs_sheet(records, writer)

            # Sheet3: 汇总统计（可选）
            if include_summary:
                self._write_summary_sheet(records, writer)

        return str(output_path)

    def _write_results_sheet(self, records: List[Dict[str, Any]], writer) -> None:
        """写入分组结果 Sheet"""
        rows = []
        for rec in records:
            medical_record = rec["medical_record"]
            result = rec.get("result")

            primary_diag = medical_record.primary_diagnosis
            secondary_diags = medical_record.secondary_diagnoses

            row = {
                "病案号": medical_record.patient_id,
                "性别": medical_record.gender or "",
                "年龄": medical_record.age or "",
                "科室": medical_record.department or "",
                "入院日期": medical_record.admission_date.strftime("%Y-%m-%d") if medical_record.admission_date else "",
                "出院日期": medical_record.discharge_date.strftime("%Y-%m-%d") if medical_record.discharge_date else "",
                "住院天数": medical_record.stay_days,
                "总费用": medical_record.total_cost or 0,
                "主诊断": f"{primary_diag.code} {primary_diag.name}" if primary_diag else "",
                "附诊数量": len(secondary_diags),
                "手术数量": len(medical_record.operations),
                "DRG组": result.drg_group.code if result and result.drg_group else "未匹配",
                "DRG名称": result.drg_group.name if result and result.drg_group else "",
                "MDC": result.drg_group.mdc_code if result and result.drg_group else "",
                "匹配分数": round(result.score, 2) if result and result.score else 0,
                "是否匹配": "是" if result and result.is_matched else "否",
            }
            rows.append(row)

        df = pd.DataFrame(rows)
        df.to_excel(writer, sheet_name="分组结果", index=False)

        # 样式设置
        worksheet = writer.sheets["分组结果"]
        self._apply_header_style(worksheet)
        self._auto_adjust_column_width(worksheet, df.columns.tolist())

    def _write_diffs_sheet(self, records: List[Dict[str, Any]], writer) -> None:
        """写入差异分析 Sheet"""
        rows = []
        for rec in records:
            medical_record = rec["medical_record"]
            result = rec.get("result")
            diffs = rec.get("diffs", [])

            for diff in diffs:
                row = {
                    "病案号": medical_record.patient_id,
                    "科室": medical_record.department or "",
                    "DRG组": result.drg_group.code if result and result.drg_group else "未匹配",
                    "差异类型": diff.diff_type,
                    "严重程度": diff.severity,
                    "差异描述": diff.description,
                    "申诉建议": diff.suggestion,
                }
                rows.append(row)

        if rows:
            df = pd.DataFrame(rows)
            df.to_excel(writer, sheet_name="差异分析", index=False)

            worksheet = writer.sheets["差异分析"]
            self._apply_header_style(worksheet)
            self._auto_adjust_column_width(worksheet, df.columns.tolist())
        else:
            # 无差异时创建空 sheet
            pd.DataFrame(columns=["病案号", "科室", "DRG组", "差异类型", "严重程度", "差异描述", "申诉建议"]) \
                .to_excel(writer, sheet_name="差异分析", index=False)

    def _write_summary_sheet(self, records: List[Dict[str, Any]], writer) -> None:
        """写入汇总统计 Sheet"""
        # DRG 分布统计
        drg_counts: Dict[str, int] = {}
        total_cost = 0.0
        matched_count = 0

        for rec in records:
            result = rec.get("result")
            medical_record = rec["medical_record"]

            if result and result.drg_group:
                drg_code = result.drg_group.code
                drg_counts[drg_code] = drg_counts.get(drg_code, 0) + 1
                if result.is_matched:
                    matched_count += 1

            if medical_record.total_cost:
                total_cost += medical_record.total_cost

        total = len(records)
        drg_rows = []
        for drg_code, count in sorted(drg_counts.items(), key=lambda x: -x[1]):
            percentage = (count / total * 100) if total > 0 else 0
            drg_rows.append({
                "DRG组编码": drg_code,
                "病案数": count,
                "占比": f"{percentage:.1f}%"
            })

        # 写入汇总
        summary_data = {
            "项目": ["病案总数", "已匹配数", "未匹配数", "总费用（元）", "DRG组种类数"],
            "数值": [
                total,
                matched_count,
                total - matched_count,
                f"{total_cost:.2f}",
                len(drg_counts)
            ]
        }
        pd.DataFrame(summary_data).to_excel(writer, sheet_name="汇总统计", index=False)

        # DRG 分布
        if drg_rows:
            pd.DataFrame(drg_rows).to_excel(writer, sheet_name="汇总统计", index=False, startrow=7)

        worksheet = writer.sheets["汇总统计"]
        self._apply_header_style(worksheet)

    def _apply_header_style(self, worksheet) -> None:
        """应用表头样式"""
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1a73e8", end_color="1a73e8", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")

        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        for cell in worksheet[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

    def _auto_adjust_column_width(self, worksheet, columns: List[str]) -> None:
        """自动调整列宽"""
        for i, col in enumerate(columns, 1):
            max_length = len(col)
            for cell in worksheet.column_cells(i):
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[worksheet.cell(row=1, column=i).column_letter].width = adjusted_width


class JSONExporter(BaseExporter):
    """JSON 导出器"""

    def export(
        self,
        records: List[Dict[str, Any]],
        output_path: str
    ) -> str:
        """
        导出为 JSON 格式

        Args:
            records: 病案记录列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        if not records:
            raise ValueError("没有数据可导出")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 构建导出数据
        export_data = {
            "export_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_records": len(records),
            "records": []
        }

        for rec in records:
            medical_record = rec["medical_record"]
            result = rec.get("result")
            diffs = rec.get("diffs", [])

            record_data = {
                "medical_record": medical_record.to_dict(),
                "drg_result": result.to_dict() if result else None,
                "diffs": [d.to_dict() for d in diffs]
            }
            export_data["records"].append(record_data)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        return str(output_path)


class HTMLExporter(BaseExporter):
    """HTML 报告导出器"""

    def __init__(self, output_dir: Optional[str] = None):
        super().__init__(output_dir)
        # 延迟导入避免循环依赖
        from report_generator import HTMLReportGenerator
        self.report_generator = HTMLReportGenerator()

    def export(
        self,
        records: List[Dict[str, Any]],
        output_path: str,
        report_type: str = "batch"
    ) -> str:
        """
        导出为 HTML 报告

        Args:
            records: 病案记录列表
            output_path: 输出文件路径
            report_type: 报告类型 ("single" 或 "batch")

        Returns:
            输出文件路径
        """
        if not records:
            raise ValueError("没有数据可导出")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if report_type == "single" and len(records) == 1:
            rec = records[0]
            html = self.report_generator.generate_single_report(
                rec["medical_record"],
                rec.get("result"),
                rec.get("diffs", [])
            )
        else:
            html = self.report_generator.generate_batch_report(records)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html)

        return str(output_path)


class WordExporter(BaseExporter):
    """Word 文档导出器（申诉材料）"""

    def export(
        self,
        records: List[Dict[str, Any]],
        output_path: str,
        title: str = "DRG分组申诉材料"
    ) -> str:
        """
        导出为 Word 文档（申诉材料）

        Args:
            records: 病案记录列表
            output_path: 输出文件路径
            title: 文档标题

        Returns:
            输出文件路径
        """
        if not records:
            raise ValueError("没有数据可导出")

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        doc = Document()

        # 设置文档标题
        title_para = doc.add_heading(title, 0)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # 添加生成时间
        time_para = doc.add_paragraph()
        time_para.add_run(f"生成时间：{datetime.now().strftime('%Y年%m月%d日 %H:%M')}")
        time_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT

        doc.add_paragraph()  # 空行

        # 统计信息
        total = len(records)
        matched = sum(1 for r in records if r.get("result") and r["result"].is_matched)
        unmatched = total - matched

        summary_para = doc.add_paragraph()
        summary_para.add_run(f"本次共导出 {total} 条病案记录，其中已匹配 DRG 分组 {matched} 条，未匹配 {unmatched} 条。")

        doc.add_heading("一、申诉明细", 1)

        # 遍历每条记录
        for idx, rec in enumerate(records, 1):
            medical_record = rec["medical_record"]
            result = rec.get("result")
            diffs = rec.get("diffs", [])

            # 病案信息标题
            doc.add_heading(f"（{idx}）病案号：{medical_record.patient_id}", 2)

            # 基本信息表格
            table = doc.add_table(rows=6, cols=2)
            table.style = 'Table Grid'
            table.alignment = WD_TABLE_ALIGNMENT.CENTER

            self._add_table_row(table, 0, "患者ID", medical_record.patient_id)
            self._add_table_row(table, 1, "科室", medical_record.department or "未填写")
            self._add_table_row(table, 2, "入院日期",
                                medical_record.admission_date.strftime("%Y-%m-%d") if medical_record.admission_date else "未填写")
            self._add_table_row(table, 3, "出院日期",
                                medical_record.discharge_date.strftime("%Y-%m-%d") if medical_record.discharge_date else "未填写")
            self._add_table_row(table, 4, "住院天数", f"{medical_record.stay_days} 天")
            self._add_table_row(table, 5, "总费用",
                                f"{medical_record.total_cost:.2f} 元" if medical_record.total_cost else "未填写")

            doc.add_paragraph()  # 空行

            # 诊断信息
            primary_diag = medical_record.primary_diagnosis
            if primary_diag:
                diag_para = doc.add_paragraph()
                diag_para.add_run("主诊断：").bold = True
                diag_para.add_run(f"{primary_diag.code} {primary_diag.name}")

            if medical_record.secondary_diagnoses:
                sec_para = doc.add_paragraph()
                sec_para.add_run("附诊：").bold = True
                sec_para.add_run("; ".join([f"{d.code} {d.name}" for d in medical_record.secondary_diagnoses]))

            # 手术操作
            if medical_record.operations:
                op_para = doc.add_paragraph()
                op_para.add_run("手术操作：").bold = True
                op_para.add_run("; ".join([f"{o.code} {o.name}({o.date})" for o in medical_record.operations]))

            doc.add_paragraph()  # 空行

            # DRG 分组结果
            if result:
                drg_para = doc.add_paragraph()
                drg_para.add_run("DRG 分组结果：").bold = True
                if result.drg_group:
                    drg_para.add_run(f"{result.drg_group.code} {result.drg_group.name}")
                    drg_para.add_run(f"（MDC: {result.drg_group.mdc_code}，权重: {result.drg_group.weight}）")
                else:
                    drg_para.add_run("未匹配到 DRG 组")

                if result.reason:
                    reason_para = doc.add_paragraph()
                    reason_para.add_run("分组依据：").bold = True
                    reason_para.add_run(result.reason)

                # 备选分组
                if result.alternative_groups:
                    alt_para = doc.add_paragraph()
                    alt_para.add_run("备选分组：").bold = True
                    alt_para.add_run("; ".join([f"{g.code} {g.name}" for g in result.alternative_groups]))

                # 警告信息
                if result.warnings:
                    warn_para = doc.add_paragraph()
                    warn_para.add_run("警告：").bold = True
                    warn_para.add_run("; ".join(result.warnings))

            # 差异分析
            if diffs:
                doc.add_heading("差异分析：", 3)
                for diff in diffs:
                    diff_para = doc.add_paragraph()
                    severity_tag = {"error": "错误", "warning": "警告", "info": "提示"}.get(diff.severity, diff.severity)
                    diff_para.add_run(f"【{severity_tag}】{diff.description}").bold = True

                    if diff.suggestion:
                        sug_para = doc.add_paragraph()
                        sug_para.add_run("    建议：")
                        sug_para.add_run(diff.suggestion)

                    doc.add_paragraph()  # 空行

            # 分隔线
            if idx < total:
                doc.add_paragraph("─" * 50)

        # 页脚
        doc.add_paragraph()
        footer_para = doc.add_paragraph()
        footer_para.add_run("本申诉材料由 DRG 分组辅助核查工具自动生成，仅供内部审核参考。")
        footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.save(output_path)
        return str(output_path)

    def _add_table_row(self, table, row_idx: int, key: str, value: str) -> None:
        """向表格添加行"""
        cells = table.rows[row_idx].cells
        cells[0].text = key
        cells[1].text = value
        # 设置键列为粗体
        for paragraph in cells[0].paragraphs:
            for run in paragraph.runs:
                run.bold = True


class DRGExporter:
    """
    DRG 数据导出器（统一入口）

    整合所有导出功能，提供统一的导出接口
    """

    def __init__(self, output_dir: Optional[str] = None):
        """
        初始化导出器

        Args:
            output_dir: 输出目录路径
        """
        self.output_dir = Path(output_dir) if output_dir else Path.cwd()
        self.csv_exporter = CSVExporter(self.output_dir)
        self.excel_exporter = ExcelExporter(self.output_dir)
        self.json_exporter = JSONExporter(self.output_dir)
        self.html_exporter = HTMLExporter(self.output_dir)
        self.word_exporter = WordExporter(self.output_dir)

    def export_csv(
        self,
        records: List[Dict[str, Any]],
        filename: str = "drg_export.csv"
    ) -> str:
        """导出为 CSV"""
        output_path = self.output_dir / filename
        return self.csv_exporter.export(records, str(output_path))

    def export_excel(
        self,
        records: List[Dict[str, Any]],
        filename: str = "drg_export.xlsx"
    ) -> str:
        """导出为 Excel"""
        output_path = self.output_dir / filename
        return self.excel_exporter.export(records, str(output_path))

    def export_json(
        self,
        records: List[Dict[str, Any]],
        filename: str = "drg_export.json"
    ) -> str:
        """导出为 JSON"""
        output_path = self.output_dir / filename
        return self.json_exporter.export(records, str(output_path))

    def export_html(
        self,
        records: List[Dict[str, Any]],
        filename: str = "drg_report.html",
        report_type: str = "batch"
    ) -> str:
        """导出为 HTML"""
        output_path = self.output_dir / filename
        return self.html_exporter.export(records, str(output_path), report_type)

    def export_word(
        self,
        records: List[Dict[str, Any]],
        filename: str = "drg_appeal.docx",
        title: str = "DRG分组申诉材料"
    ) -> str:
        """导出为 Word（申诉材料）"""
        output_path = self.output_dir / filename
        return self.word_exporter.export(records, str(output_path), title)

    def export_all(
        self,
        records: List[Dict[str, Any]],
        prefix: str = "drg_export"
    ) -> Dict[str, str]:
        """
        导出所有格式

        Args:
            records: 病案记录列表
            prefix: 文件名前缀

        Returns:
            包含所有导出文件路径的字典
        """
        return {
            "csv": self.export_csv(records, f"{prefix}.csv"),
            "excel": self.export_excel(records, f"{prefix}.xlsx"),
            "json": self.export_json(records, f"{prefix}.json"),
            "html": self.export_html(records, f"{prefix}.html"),
            "word": self.export_word(records, f"{prefix}_appeal.docx")
        }


def export_drg_results(
    records: List[Dict[str, Any]],
    output_dir: Optional[str] = None,
    formats: Optional[List[str]] = None,
    filename_prefix: str = "drg_export"
) -> Dict[str, str]:
    """
    便捷导出函数

    Args:
        records: 病案记录列表
        output_dir: 输出目录
        formats: 导出格式列表，如 ["csv", "excel", "json", "html", "word"]
        filename_prefix: 文件名前缀

    Returns:
        导出文件路径字典
    """
    exporter = DRGExporter(output_dir)

    if formats is None:
        formats = ["csv", "excel", "json", "html", "word"]

    result = {}
    format_map = {
        "csv": "csv",
        "excel": "xlsx",
        "json": "json",
        "html": "html",
        "word": "docx"
    }

    for fmt in formats:
        if fmt in format_map:
            export_method = getattr(exporter, f"export_{fmt}")
            try:
                path = export_method(records, f"{filename_prefix}.{format_map[fmt]}")
                result[fmt] = path
            except Exception as e:
                result[fmt] = f"Error: {str(e)}"

    return result