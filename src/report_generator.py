"""
DRG 分组辅助核查工具 - HTML 报告生成器

生成可视化的 HTML 分组报告，支持差异高亮展示
"""

import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import asdict

from models import (
    MedicalRecord,
    DRGResult,
    DRGGroup,
    DiffResult,
    Diagnosis,
    Operation,
    DiagnosisType,
    OperationType
)


class HTMLReportGenerator:
    """
    HTML 报告生成器

    生成可视化的 HTML 分组报告，包含分组结果表格、差异高亮、统计信息等
    """

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化 HTML 报告生成器

        Args:
            template_dir: HTML 模板目录路径，默认为 None（使用内置模板）
        """
        self.template_dir = template_dir
        self._template_cache: Dict[str, str] = {}

    def generate_single_report(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult]
    ) -> str:
        """
        为单条病案生成 HTML 报告

        Args:
            medical_record: 病案对象
            result: 分组结果
            diffs: 差异分析结果列表

        Returns:
            HTML 报告内容
        """
        return self._build_html({
            "title": "DRG 分组辅助核查报告",
            "patient_id": medical_record.patient_id,
            "records": [{
                "patient_id": medical_record.patient_id,
                "gender": medical_record.gender or "未填写",
                "age": medical_record.age or "未填写",
                "department": medical_record.department or "未填写",
                "admission_date": medical_record.admission_date.strftime("%Y-%m-%d") if medical_record.admission_date else "未填写",
                "discharge_date": medical_record.discharge_date.strftime("%Y-%m-%d") if medical_record.discharge_date else "未填写",
                "stay_days": medical_record.stay_days,
                "total_cost": f"{medical_record.total_cost:.2f}" if medical_record.total_cost else "未填写",
                "primary_diagnosis": self._format_diagnosis(medical_record.primary_diagnosis) if medical_record.primary_diagnosis else "未填写",
                "secondary_diagnoses": [self._format_diagnosis(d) for d in medical_record.secondary_diagnoses],
                "operations": [self._format_operation(o) for o in medical_record.operations],
                "drg_result": self._format_drg_result(result),
                "diffs": [asdict(d) for d in diffs],
            }],
            "total_records": 1,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "report_type": "single"
        })

    def generate_batch_report(
        self,
        records: List[Dict[str, Any]],
        summary: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        批量生成 HTML 报告

        Args:
            records: 病案记录列表，每条记录包含 medical_record, result, diffs
            summary: 可选的汇总统计信息

        Returns:
            HTML 报告内容
        """
        formatted_records = []
        for rec in records:
            medical_record = rec["medical_record"]
            result = rec["result"]
            diffs = rec.get("diffs", [])

            formatted_records.append({
                "patient_id": medical_record.patient_id,
                "gender": medical_record.gender or "未填写",
                "age": medical_record.age or "未填写",
                "department": medical_record.department or "未填写",
                "admission_date": medical_record.admission_date.strftime("%Y-%m-%d") if medical_record.admission_date else "未填写",
                "discharge_date": medical_record.discharge_date.strftime("%Y-%m-%d") if medical_record.discharge_date else "未填写",
                "stay_days": medical_record.stay_days,
                "total_cost": f"{medical_record.total_cost:.2f}" if medical_record.total_cost else "未填写",
                "primary_diagnosis": self._format_diagnosis(medical_record.primary_diagnosis) if medical_record.primary_diagnosis else "未填写",
                "secondary_diagnoses": [self._format_diagnosis(d) for d in medical_record.secondary_diagnoses],
                "operations": [self._format_operation(o) for o in medical_record.operations],
                "drg_result": self._format_drg_result(result),
                "diffs": [asdict(d) for d in diffs],
            })

        return self._build_html({
            "title": "DRG 分组批量核查报告",
            "patient_id": "批量报告",
            "records": formatted_records,
            "total_records": len(formatted_records),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "report_type": "batch",
            "summary": summary or {}
        })

    def _format_diagnosis(self, diagnosis: Diagnosis) -> str:
        """格式化诊断信息"""
        type_str = "主诊" if diagnosis.type == DiagnosisType.PRIMARY else "附诊"
        return f"{diagnosis.code} {diagnosis.name}（{type_str}）"

    def _format_operation(self, operation: Operation) -> str:
        """格式化手术操作信息"""
        type_str = operation.type.value if operation.type else "手术"
        level_str = f", 级别{operation.level}" if operation.level else ""
        return f"{operation.code} {operation.name}（{operation.date}{type_str}{level_str}）"

    def _format_drg_result(self, result: DRGResult) -> Dict[str, Any]:
        """格式化 DRG 分组结果"""
        if not result.drg_group:
            return {
                "code": "未匹配",
                "name": "未匹配到 DRG 组",
                "weight": "N/A",
                "standard_cost": "N/A",
                "matched": False,
                "has_alternatives": result.has_alternatives,
                "alternatives": [f"{g.code} {g.name}" for g in result.alternative_groups] if result.alternative_groups else [],
                "warnings": result.warnings,
                "reason": result.reason
            }

        return {
            "code": result.drg_group.code,
            "name": result.drg_group.name,
            "mdc_code": result.drg_group.mdc_code,
            "weight": f"{result.drg_group.weight:.2f}" if result.drg_group.weight else "N/A",
            "standard_cost": f"{result.drg_group.standard_cost:.2f}" if result.drg_group.standard_cost else "N/A",
            "matched": True,
            "has_alternatives": result.has_alternatives,
            "alternatives": [f"{g.code} {g.name}" for g in result.alternative_groups] if result.alternative_groups else [],
            "matched_rules": result.matched_rules,
            "warnings": result.warnings,
            "reason": result.reason,
            "score": f"{result.score:.2f}" if result.score else "N/A"
        }

    def _build_html(self, data: Dict[str, Any]) -> str:
        """构建 HTML 页面"""
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{data['title']}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Microsoft YaHei", sans-serif;
            line-height: 1.6;
            color: #333;
            background: #f5f7fa;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }}
        .header {{
            background: linear-gradient(135deg, #1a73e8 0%, #0d47a1 100%);
            color: white;
            padding: 30px;
            border-radius: 12px;
            margin-bottom: 24px;
            box-shadow: 0 4px 12px rgba(26, 115, 232, 0.3);
        }}
        .header h1 {{
            font-size: 28px;
            margin-bottom: 8px;
        }}
        .header .meta {{
            font-size: 14px;
            opacity: 0.9;
        }}
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .summary-card {{
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
        }}
        .summary-card .label {{
            font-size: 13px;
            color: #666;
            margin-bottom: 4px;
        }}
        .summary-card .value {{
            font-size: 24px;
            font-weight: 600;
            color: #1a73e8;
        }}
        .summary-card .value.error {{ color: #dc3545; }}
        .summary-card .value.warning {{ color: #ffc107; }}
        .summary-card .value.success {{ color: #28a745; }}
        .record {{
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.08);
            margin-bottom: 24px;
            overflow: hidden;
        }}
        .record-header {{
            background: #f8f9fa;
            padding: 16px 24px;
            border-bottom: 1px solid #eee;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        .record-header h2 {{
            font-size: 18px;
            color: #1a73e8;
        }}
        .record-header .patient-id {{
            font-size: 14px;
            color: #666;
        }}
        .record-body {{
            padding: 24px;
        }}
        .info-section {{
            margin-bottom: 24px;
        }}
        .info-section h3 {{
            font-size: 16px;
            color: #333;
            margin-bottom: 12px;
            padding-bottom: 8px;
            border-bottom: 2px solid #1a73e8;
        }}
        .info-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 12px;
        }}
        .info-item {{
            padding: 10px 14px;
            background: #f8f9fa;
            border-radius: 6px;
        }}
        .info-item .label {{
            font-size: 12px;
            color: #888;
            margin-bottom: 2px;
        }}
        .info-item .value {{
            font-size: 14px;
            color: #333;
        }}
        .diagnosis-list, .operation-list {{
            list-style: none;
        }}
        .diagnosis-list li, .operation-list li {{
            padding: 8px 12px;
            background: #f8f9fa;
            border-radius: 4px;
            margin-bottom: 6px;
            font-size: 14px;
        }}
        .diagnosis-list li.primary {{
            background: #e3f2fd;
            border-left: 3px solid #1a73e8;
        }}
        .drg-result {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 20px;
            margin-top: 16px;
        }}
        .drg-result.matched {{
            background: #e8f5e9;
            border: 1px solid #a5d6a7;
        }}
        .drg-result.unmatched {{
            background: #ffebee;
            border: 1px solid #ef9a9a;
        }}
        .drg-result .drg-code {{
            font-size: 24px;
            font-weight: 700;
            color: #1a73e8;
            margin-bottom: 4px;
        }}
        .drg-result .drg-name {{
            font-size: 16px;
            color: #555;
            margin-bottom: 12px;
        }}
        .drg-result .drg-meta {{
            display: flex;
            gap: 24px;
            font-size: 14px;
            color: #666;
        }}
        .alternatives {{
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px dashed #ccc;
        }}
        .alternatives h4 {{
            font-size: 14px;
            color: #666;
            margin-bottom: 6px;
        }}
        .alternatives ul {{
            list-style: none;
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }}
        .alternatives li {{
            background: #fff3e0;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 13px;
            color: #e65100;
        }}
        .diff-section {{
            margin-top: 20px;
        }}
        .diff-section h3 {{
            font-size: 16px;
            color: #333;
            margin-bottom: 12px;
        }}
        .diff-item {{
            padding: 14px 16px;
            border-radius: 8px;
            margin-bottom: 10px;
        }}
        .diff-item.error {{
            background: #ffebee;
            border-left: 4px solid #dc3545;
        }}
        .diff-item.warning {{
            background: #fff8e1;
            border-left: 4px solid #ffc107;
        }}
        .diff-item.info {{
            background: #e3f2fd;
            border-left: 4px solid #17a2b8;
        }}
        .diff-item .diff-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 6px;
        }}
        .diff-item .diff-type {{
            font-size: 12px;
            padding: 2px 8px;
            border-radius: 3px;
            font-weight: 600;
        }}
        .diff-item.error .diff-type {{ background: #dc3545; color: white; }}
        .diff-item.warning .diff-type {{ background: #ffc107; color: #333; }}
        .diff-item.info .diff-type {{ background: #17a2b8; color: white; }}
        .diff-item .diff-desc {{
            font-size: 14px;
            color: #333;
            margin-bottom: 4px;
        }}
        .diff-item .diff-suggestion {{
            font-size: 13px;
            color: #666;
        }}
        .no-diff {{
            text-align: center;
            padding: 30px;
            color: #28a745;
            font-size: 16px;
        }}
        .no-diff::before {{
            content: "✓";
            display: block;
            font-size: 40px;
            margin-bottom: 10px;
        }}
        .footer {{
            text-align: center;
            padding: 20px;
            color: #888;
            font-size: 13px;
        }}
        .summary-section {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.08);
        }}
        .summary-section h3 {{
            margin-bottom: 16px;
            color: #1a73e8;
        }}
        .summary-table {{
            width: 100%;
            border-collapse: collapse;
        }}
        .summary-table th, .summary-table td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #eee;
        }}
        .summary-table th {{
            background: #f8f9fa;
            font-weight: 600;
            color: #333;
        }}
        .summary-table td {{
            color: #666;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{data['title']}</h1>
            <div class="meta">
                生成时间：{data['generated_at']} | 报告类型：{"单条病案" if data['report_type'] == 'single' else "批量报告"} | 病案数：{data['total_records']}
            </div>
        </div>
"""

        # 添加汇总卡片
        if data['report_type'] == 'batch':
            error_count = 0
            warning_count = 0
            matched_count = 0
            for rec in data['records']:
                for diff in rec.get('diffs', []):
                    if diff.get('severity') == 'error':
                        error_count += 1
                    elif diff.get('severity') == 'warning':
                        warning_count += 1
                if rec.get('drg_result', {}).get('matched'):
                    matched_count += 1

            total = len(data['records'])
            html += f"""
        <div class="summary-cards">
            <div class="summary-card">
                <div class="label">病案总数</div>
                <div class="value">{total}</div>
            </div>
            <div class="summary-card">
                <div class="label">已匹配分组</div>
                <div class="value success">{matched_count}</div>
            </div>
            <div class="summary-card">
                <div class="label">错误数量</div>
                <div class="value error">{error_count}</div>
            </div>
            <div class="summary-card">
                <div class="label">警告数量</div>
                <div class="value warning">{warning_count}</div>
            </div>
        </div>
"""

        # 添加汇总表格（如果有）
        if data.get('summary') and data['report_type'] == 'batch':
            summary = data['summary']
            html += f"""
        <div class="summary-section">
            <h3>分组统计</h3>
            <table class="summary-table">
                <tr>
                    <th>DRG 组</th>
                    <th>组名称</th>
                    <th>病案数</th>
                    <th>占比</th>
                </tr>
"""
            for item in summary.get('drg_distribution', []):
                html += f"""
                <tr>
                    <td>{item.get('code', 'N/A')}</td>
                    <td>{item.get('name', 'N/A')}</td>
                    <td>{item.get('count', 0)}</td>
                    <td>{item.get('percentage', '0%')}</td>
                </tr>
"""
            html += """
            </table>
        </div>
"""

        # 遍历每条病案记录
        for record in data['records']:
            drg_result = record.get('drg_result', {})
            diffs = record.get('diffs', [])
            matched = drg_result.get('matched', False)

            html += f"""
        <div class="record">
            <div class="record-header">
                <h2>病案信息</h2>
                <span class="patient-id">病案号：{record['patient_id']}</span>
            </div>
            <div class="record-body">
                <div class="info-section">
                    <h3>基本信息</h3>
                    <div class="info-grid">
                        <div class="info-item">
                            <div class="label">性别</div>
                            <div class="value">{record['gender']}</div>
                        </div>
                        <div class="info-item">
                            <div class="label">年龄</div>
                            <div class="value">{record['age']}</div>
                        </div>
                        <div class="info-item">
                            <div class="label">科室</div>
                            <div class="value">{record['department']}</div>
                        </div>
                        <div class="info-item">
                            <div class="label">住院天数</div>
                            <div class="value">{record['stay_days']}天</div>
                        </div>
                        <div class="info-item">
                            <div class="label">入院日期</div>
                            <div class="value">{record['admission_date']}</div>
                        </div>
                        <div class="info-item">
                            <div class="label">出院日期</div>
                            <div class="value">{record['discharge_date']}</div>
                        </div>
                        <div class="info-item">
                            <div class="label">总费用</div>
                            <div class="value">{record['total_cost']}元</div>
                        </div>
                    </div>
                </div>

                <div class="info-section">
                    <h3>诊断信息</h3>
                    <ul class="diagnosis-list">
                        <li class="primary">{record['primary_diagnosis']}</li>
"""
            for sec in record.get('secondary_diagnoses', []):
                html += f"                        <li>{sec}</li>\n"

            html += """                    </ul>
                </div>
"""

            if record.get('operations'):
                html += """
                <div class="info-section">
                    <h3>手术操作</h3>
                    <ul class="operation-list">
"""
                for op in record.get('operations', []):
                    html += f"                        <li>{op}</li>\n"
                html += """                    </ul>
                </div>
"""

            # DRG 分组结果
            result_class = "matched" if matched else "unmatched"
            html += f"""
                <div class="drg-result {result_class}">
                    <div class="drg-code">{drg_result.get('code', '未匹配')}</div>
                    <div class="drg-name">{drg_result.get('name', '未匹配到 DRG 组')}</div>
                    <div class="drg-meta">
"""
            if matched:
                html += f"""
                        <span>MDC：{drg_result.get('mdc_code', 'N/A')}</span>
                        <span>权重：{drg_result.get('weight', 'N/A')}</span>
                        <span>标准费用：{drg_result.get('standard_cost', 'N/A')}元</span>
"""
            html += f"""
                        <span>匹配分数：{drg_result.get('score', 'N/A')}</span>
                    </div>
"""
            if drg_result.get('has_alternatives') and drg_result.get('alternatives'):
                html += """
                    <div class="alternatives">
                        <h4>备选分组方案：</h4>
                        <ul>
"""
                for alt in drg_result.get('alternatives', []):
                    html += f"                            <li>{alt}</li>\n"
                html += """                        </ul>
                    </div>
"""
            html += """                </div>
"""

            # 差异分析
            html += """
                <div class="diff-section">
                    <h3>差异分析</h3>
"""
            if diffs:
                for diff in diffs:
                    severity = diff.get('severity', 'info')
                    html += f"""
                    <div class="diff-item {severity}">
                        <div class="diff-header">
                            <span class="diff-type">{self._get_diff_type_name(diff.get('diff_type', ''))}</span>
                        </div>
                        <div class="diff-desc">{diff.get('description', '')}</div>
"""
                    if diff.get('suggestion'):
                        html += f"""                        <div class="diff-suggestion">建议：{diff.get('suggestion', '')}</div>
"""
                    html += """                    </div>
"""
            else:
                html += """                    <div class="no-diff">未发现明显差异</div>
"""

            html += """                </div>
            </div>
        </div>
"""

        # 页脚
        html += """
        <div class="footer">
            <p>本报告由 DRG 分组辅助核查工具自动生成</p>
            <p>仅供内部审核参考，不作为最终结算依据</p>
        </div>
    </div>
</body>
</html>
"""
        return html

    def _get_diff_type_name(self, diff_type: str) -> str:
        """获取差异类型的中文名称"""
        type_names = {
            "missing_primary": "缺少主诊",
            "no_secondary": "无附诊",
            "mutually_exclusive": "互斥诊断",
            "diagnosis_modifier_conflict": "诊断修饰冲突",
            "excessive_diagnoses": "诊断过多",
            "mdc_mismatch": "MDC 不匹配",
            "missing_operation": "缺少手术",
            "operation_mismatch": "手术不匹配",
            "level_weight_mismatch": "级别权重不匹配",
            "excessive_operations": "手术过多",
            "invalid_date_range": "日期范围错误",
            "short_stay": "住院天数过短",
            "long_stay": "住院天数过长",
            "operation_before_admission": "手术日期早于入院",
            "operation_after_discharge": "手术日期晚于出院",
            "same_day_operation": "当日手术",
        }
        return type_names.get(diff_type, diff_type)

    def save_report(
        self,
        html_content: str,
        output_path: str
    ) -> None:
        """
        保存 HTML 报告到文件

        Args:
            html_content: HTML 内容
            output_path: 输出文件路径
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, 'w', encoding='utf-8') as f:
            f.write(html_content)

    def generate_and_save_single(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult],
        output_path: str
    ) -> None:
        """
        生成并保存单条病案报告

        Args:
            medical_record: 病案对象
            result: 分组结果
            diffs: 差异分析结果
            output_path: 输出文件路径
        """
        html = self.generate_single_report(medical_record, result, diffs)
        self.save_report(html, output_path)

    def generate_and_save_batch(
        self,
        records: List[Dict[str, Any]],
        output_path: str,
        summary: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        生成并保存批量报告

        Args:
            records: 病案记录列表
            output_path: 输出文件路径
            summary: 可选的汇总统计
        """
        html = self.generate_batch_report(records, summary)
        self.save_report(html, output_path)


def generate_drg_report(
    medical_record: MedicalRecord,
    result: DRGResult,
    diffs: List[DiffResult],
    output_path: Optional[str] = None
) -> str:
    """
    便捷函数：生成 DRG 分组报告

    Args:
        medical_record: 病案对象
        result: 分组结果
        diffs: 差异分析结果
        output_path: 可选的输出路径

    Returns:
        HTML 报告内容
    """
    generator = HTMLReportGenerator()
    html = generator.generate_single_report(medical_record, result, diffs)

    if output_path:
        generator.save_report(html, output_path)

    return html
