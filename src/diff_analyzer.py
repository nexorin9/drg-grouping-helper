"""
DRG 分组辅助核查工具 - DRG 差异分析与说明生成

实现诊断差异分析、手术操作影响分析、时间线异常检测、中文差异说明生成和申诉材料草稿
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DRGResult,
    DRGGroup,
    DiffResult,
    DiagnosisType,
    OperationType
)


class DiffSeverity(Enum):
    """差异严重程度枚举"""
    INFO = "info"           # 提示信息
    WARNING = "warning"     # 警告（需关注）
    ERROR = "error"         # 错误（可能导致分组异常）


class DiagnosisDiffAnalyzer:
    """
    诊断差异分析器

    分析主诊与附诊的组合差异，识别可能影响 DRG 分组的诊断组合问题
    """

    # 常见诊断组合互斥规则（示例，实际规则更复杂）
    MUTUALLY_EXCLUSIVE_PAIRS = [
        # (编码1前缀, 编码2前缀, 互斥说明)
        ("E10", "E11", "1型糖尿病与2型糖尿病不应同时存在"),
        ("I10", "I11", "原发性高血压与高血压性心脏病不应同时存在"),
        ("N18", "N19", "慢性肾病与未特指肾病不应同时存在"),
    ]

    # 主要诊断与附诊的修饰关系
    DIAGNOSIS_MODIFIERS = {
        # 主诊编码前缀: [不应同时存在的附诊编码前缀, 说明]
        "I21": ["I20", "既往心肌缺血可能影响本次治疗方案"],
        "J44": ["J43", "慢阻肺合并肺气肿病情更复杂"],
        "K29": ["K25", "胃炎合并胃溃疡需明确出血原因"],
    }

    def __init__(self):
        pass

    def analyze(self, medical_record: MedicalRecord, result: DRGResult) -> List[DiffResult]:
        """
        分析病案的诊断差异

        Args:
            medical_record: 病案对象
            result: 分组结果

        Returns:
            差异分析结果列表
        """
        diffs = []

        # 检查主诊断是否存在
        if not medical_record.primary_diagnosis:
            diffs.append(DiffResult(
                result=result,
                diff_type="missing_primary",
                description="该病案缺少主诊断",
                suggestion="请确认主要诊断并正确填写",
                severity=DiffSeverity.ERROR.value
            ))
            return diffs

        # 检查主附诊组合
        primary = medical_record.primary_diagnosis
        secondaries = medical_record.secondary_diagnoses

        if not secondaries:
            diffs.append(DiffResult(
                result=result,
                diff_type="no_secondary",
                description=f"主诊断 {primary.code}（{primary.name}）无附诊",
                suggestion="如存在合并症或并发症，建议填写附诊以准确反映病情复杂度",
                severity=DiffSeverity.INFO.value
            ))

        # 检查互斥诊断组合
        for sec_diag in secondaries:
            for exclusive_pair in self.MUTUALLY_EXCLUSIVE_PAIRS:
                code1, code2, reason = exclusive_pair
                if self._codes_match(primary.code, code1) and self._codes_match(sec_diag.code, code2):
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="mutually_exclusive",
                        description=f"主诊断 {primary.code} 与附诊 {sec_diag.code} 存在互斥关系：{reason}",
                        suggestion="请核实诊断准确性，如实填写主要诊断",
                        severity=DiffSeverity.ERROR.value
                    ))
                elif self._codes_match(primary.code, code2) and self._codes_match(sec_diag.code, code1):
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="mutually_exclusive",
                        description=f"主诊断 {primary.code} 与附诊 {sec_diag.code} 存在互斥关系：{reason}",
                        suggestion="请核实诊断准确性，如实填写主要诊断",
                        severity=DiffSeverity.ERROR.value
                    ))

        # 检查主诊断修饰关系
        for sec_diag in secondaries:
            for mod_code, (exclude_codes, reason) in self.DIAGNOSIS_MODIFIERS.items():
                if self._codes_match(primary.code, mod_code):
                    for exclude_code in exclude_codes:
                        if self._codes_match(sec_diag.code, exclude_code):
                            diffs.append(DiffResult(
                                result=result,
                                diff_type="diagnosis_modifier_conflict",
                                description=f"主诊断 {primary.code} 合并附诊 {sec_diag.code}：{reason}",
                                suggestion="建议在病程记录中详细说明病情复杂程度，以便准确分组",
                                severity=DiffSeverity.WARNING.value
                            ))

        # 检查附诊数量是否过多（超过5个附诊可能存在过度诊断）
        if len(secondaries) > 5:
            diffs.append(DiffResult(
                result=result,
                diff_type="excessive_diagnoses",
                description=f"该病案存在 {len(secondaries)} 个附诊，可能存在过度诊断",
                suggestion="请核实所有附诊是否与本次治疗相关，避免无关诊断",
                severity=DiffSeverity.WARNING.value
            ))

        # 检查诊断编码与DRG组的MDC一致性
        if result.drg_group:
            primary_mdc = self._extract_mdc_letter(primary.code)
            if primary_mdc and result.drg_group.mdc_code:
                if primary_mdc != result.drg_group.mdc_code:
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="mdc_mismatch",
                        description=f"主诊断 MDC（{primary_mdc}）与 DRG 组 MDC（{result.drg_group.mdc_code}）不一致",
                        suggestion="请核实主诊断是否正确，或检查 DRG 规则配置",
                        severity=DiffSeverity.ERROR.value
                    ))

        return diffs

    def _codes_match(self, code: str, pattern: str) -> bool:
        """检查编码是否匹配模式（支持前缀匹配）"""
        if not code or not pattern:
            return False
        code_upper = code.upper().strip()
        pattern_upper = pattern.upper().strip()
        return code_upper.startswith(pattern_upper) or code_upper == pattern_upper

    def _extract_mdc_letter(self, code: str) -> Optional[str]:
        """从诊断编码提取 MDC 字母"""
        if not code:
            return None
        code = code.upper().strip()
        if code and code[0].isalpha():
            return code[0]
        return None


class OperationDiffAnalyzer:
    """
    手术操作差异分析器

    分析手术操作对 DRG 分组的影响
    """

    def __init__(self):
        pass

    def analyze(self, medical_record: MedicalRecord, result: DRGResult) -> List[DiffResult]:
        """
        分析手术操作的差异

        Args:
            medical_record: 病案对象
            result: 分组结果

        Returns:
            差异分析结果列表
        """
        diffs = []
        operations = medical_record.operations

        # 无手术操作的情况
        if not operations:
            if result.drg_group and self._is_surgical_drg(result.drg_group.code):
                diffs.append(DiffResult(
                    result=result,
                    diff_type="missing_operation",
                    description=f"DRG 组 {result.drg_group.code} 为手术组，但病案无手术操作记录",
                    suggestion="请核实是否有手术操作未录入，或主诊断选择是否正确",
                    severity=DiffSeverity.WARNING.value
                ))
            return diffs

        # 检查主手术是否影响分组
        primary_op = self._get_primary_operation(operations)
        if primary_op and result.drg_group:
            if not self._operation_affects_drg(primary_op, result.drg_group):
                diffs.append(DiffResult(
                    result=result,
                    diff_type="operation_mismatch",
                    description=f"主手术 {primary_op.code}（{primary_op.name}）可能不影响 DRG 组 {result.drg_group.code}",
                    suggestion="请核实手术操作编码是否正确，或确认主诊断是否需要调整",
                    severity=DiffSeverity.INFO.value
                ))

        # 检查手术级别与DRG权重的匹配
        for op in operations:
            if op.level is not None:
                if result.drg_group and result.drg_group.weight:
                    if self._is_high_level_surgery(op) and result.drg_group.weight < 2.0:
                        diffs.append(DiffResult(
                            result=result,
                            diff_type="level_weight_mismatch",
                            description=f"高难度手术（{op.code}，级别{op.level}）匹配 DRG 权重较低（{result.drg_group.weight}）",
                            suggestion="请核实手术级别与 DRG 编码是否匹配",
                            severity=DiffSeverity.WARNING.value
                        ))

        # 检查手术数量是否过多
        if len(operations) > 5:
            diffs.append(DiffResult(
                result=result,
                diff_type="excessive_operations",
                description=f"该病案存在 {len(operations)} 个手术操作，可能存在过度手术",
                suggestion="请核实所有手术操作是否与本次治疗相关",
                severity=DiffSeverity.WARNING.value
            ))

        return diffs

    def _get_primary_operation(self, operations: List[Operation]) -> Optional[Operation]:
        """获取主手术（通常是第一个或级别最高的）"""
        if not operations:
            return None
        # 优先返回手术类型的第一个
        for op in operations:
            if op.type == OperationType.SURGERY:
                return op
        return operations[0] if operations else None

    def _is_surgical_drg(self, drg_code: str) -> bool:
        """判断是否为手术组 DRG（通常手术组编码有特定规则）"""
        if not drg_code:
            return False
        # 简化判断：实际应根据 DRG 规则判断
        surgical_prefixes = ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K']
        return drg_code[0] in surgical_prefixes if drg_code else False

    def _operation_affects_drg(self, operation: Operation, drg_group: DRGGroup) -> bool:
        """判断手术操作是否影响 DRG 分组"""
        if not drg_group or not drg_group.rules:
            return False
        # 检查 DRG 规则中是否包含该手术编码
        for rule in drg_group.rules:
            if 'operations' in rule.condition:
                for op_pattern in rule.condition['operations']:
                    if self._codes_match(operation.code, op_pattern):
                        return True
        return False

    def _codes_match(self, code: str, pattern: str) -> bool:
        """检查编码是否匹配模式"""
        if not code or not pattern:
            return False
        code_upper = code.upper().strip()
        pattern_upper = pattern.upper().strip()
        return code_upper.startswith(pattern_upper) or code_upper == pattern_upper

    def _is_high_level_surgery(self, operation: Operation) -> bool:
        """判断是否为高难度手术"""
        if operation.level is not None and operation.level >= 3:
            return True
        return False


class TimelineDiffAnalyzer:
    """
    时间线差异分析器

    分析病案中的时间线异常，如手术日期在入院前等
    """

    def __init__(self):
        pass

    def analyze(self, medical_record: MedicalRecord, result: DRGResult) -> List[DiffResult]:
        """
        分析时间线差异

        Args:
            medical_record: 病案对象
            result: 分组结果

        Returns:
            差异分析结果列表
        """
        diffs = []
        admission_date = medical_record.admission_date
        discharge_date = medical_record.discharge_date

        # 检查入院日期与出院日期
        if admission_date and discharge_date:
            if admission_date > discharge_date:
                diffs.append(DiffResult(
                    result=result,
                    diff_type="invalid_date_range",
                    description=f"入院日期（{admission_date}）晚于出院日期（{discharge_date}）",
                    suggestion="请核实并修正入院/出院日期",
                    severity=DiffSeverity.ERROR.value
                ))
                return diffs

            stay_days = (discharge_date - admission_date).days + 1

            # 住院天数过短（小于1天或当天出院）
            if stay_days < 1:
                diffs.append(DiffResult(
                    result=result,
                    diff_type="short_stay",
                    description=f"住院天数异常：{stay_days} 天",
                    suggestion="请核实入院和出院日期是否正确",
                    severity=DiffSeverity.WARNING.value
                ))

            # 住院天数过长（超过60天可能需要审核）
            if stay_days > 60:
                diffs.append(DiffResult(
                    result=result,
                    diff_type="long_stay",
                    description=f"住院天数较长：{stay_days} 天",
                    suggestion="请确认是否存在长期住院情况，如有需要请提供说明",
                    severity=DiffSeverity.INFO.value
                ))

        # 检查手术日期
        for op in medical_record.operations:
            if op.date:
                # 手术日期在入院前
                if admission_date and op.date < admission_date:
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="operation_before_admission",
                        description=f"手术日期（{op.date}）早于入院日期（{admission_date}）",
                        suggestion="请核实手术日期，或确认是否为入院前门诊手术（如有问题请及时修正）",
                        severity=DiffSeverity.ERROR.value
                    ))

                # 手术日期在出院后
                if discharge_date and op.date > discharge_date:
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="operation_after_discharge",
                        description=f"手术日期（{op.date}）晚于出院日期（{discharge_date}）",
                        suggestion="请核实手术日期与出院日期",
                        severity=DiffSeverity.ERROR.value
                    ))

                # 手术与入院同日（当天手术）
                if admission_date and op.date == admission_date:
                    diffs.append(DiffResult(
                        result=result,
                        diff_type="same_day_operation",
                        description=f"手术（{op.code}）在入院当日完成",
                        suggestion="请确认是否为急诊入院后当日手术，符合实际情况则无需修改",
                        severity=DiffSeverity.INFO.value
                    ))

        # 检查主诊断日期（如果有诊断日期字段）
        primary_diag = medical_record.primary_diagnosis
        if primary_diag:
            # 主诊断与入院时间关系检查（诊断通常在入院时或入院后）
            pass  # 诊断通常没有日期字段，此处预留扩展

        return diffs


class ExplanationGenerator:
    """
    中文差异说明生成器

    生成符合国内医院和医保实务习惯的中文差异说明
    """

    def __init__(self):
        self._templates = self._load_templates()

    def _load_templates(self) -> Dict[str, str]:
        """加载差异说明模板"""
        return {
            "primary_changed": "主诊断从 [{old}] 变更为 [{new}]，建议核实变更原因并确认是否符合临床路径。",
            "drg_changed": "DRG 分组从 [{old}] 变更为 [{new}]，权重从 {old_weight} 变为 {new_weight}。",
            "diagnosis_conflict": "主诊断 [{primary}] 与附诊 [{secondary}] 存在组合差异，建议核实主要诊断选择是否准确。",
            "operation_impact": "手术操作 [{operation}] 对分组影响较大，请确认手术信息填写完整。",
            "timeline_anomaly": "时间线存在异常：{description}，建议核实相关日期。",
            "missing_info": "缺少关键信息：{missing}，请补充完整以便准确分组。",
            "alternative_found": "存在 {count} 个备选分组方案，当前方案为 [{current}]。",
        }

    def generate(self, diffs: List[DiffResult]) -> str:
        """
        生成差异说明文本

        Args:
            diffs: 差异分析结果列表

        Returns:
            格式化的中文差异说明
        """
        if not diffs:
            return "未发现明显差异。"

        sections = ["【差异分析说明】"]
        sections.append("")

        # 按严重程度分组
        errors = [d for d in diffs if d.severity == DiffSeverity.ERROR.value]
        warnings = [d for d in diffs if d.severity == DiffSeverity.WARNING.value]
        infos = [d for d in diffs if d.severity == DiffSeverity.INFO.value]

        if errors:
            sections.append("一、需修正的错误（可能影响医保结算）")
            for i, diff in enumerate(errors, 1):
                sections.append(f"  {i}. {diff.description}")
                if diff.suggestion:
                    sections.append(f"     建议：{diff.suggestion}")
            sections.append("")

        if warnings:
            sections.append("二、需要注意的问题")
            for i, diff in enumerate(warnings, 1):
                sections.append(f"  {i}. {diff.description}")
                if diff.suggestion:
                    sections.append(f"     建议：{diff.suggestion}")
            sections.append("")

        if infos:
            sections.append("三、供参考的信息")
            for i, diff in enumerate(infos, 1):
                sections.append(f"  {i}. {diff.description}")
                if diff.suggestion:
                    sections.append(f"     建议：{diff.suggestion}")
            sections.append("")

        # 汇总
        sections.append("【汇总】")
        if errors:
            sections.append(f"共发现 {len(errors)} 项需要修正的错误，请优先处理。")
        if warnings:
            sections.append(f"另有 {len(warnings)} 项需要注意的问题，建议核实。")
        if infos:
            sections.append(f"还有 {len(infos)} 项信息供参考。")

        return "\n".join(sections)

    def generate_for_record(self, medical_record: MedicalRecord, diffs: List[DiffResult]) -> str:
        """
        为单条病案生成差异说明

        Args:
            medical_record: 病案对象
            diffs: 差异分析结果

        Returns:
            格式化差异说明
        """
        header = f"病案号：{medical_record.patient_id}"
        if medical_record.department:
            header += f" | 科室：{medical_record.department}"
        if medical_record.primary_diagnosis:
            header += f" | 主诊断：{medical_record.primary_diagnosis.code}（{medical_record.primary_diagnosis.name}）"

        content = self.generate(diffs)

        return f"{header}\n{'-' * 60}\n{content}"


class AppealDraftGenerator:
    """
    申诉材料草稿生成器

    生成符合国内医保申诉习惯的申诉材料草稿
    """

    def __init__(self):
        pass

    def generate(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult]
    ) -> Dict[str, str]:
        """
        生成申诉材料草稿

        Args:
            medical_record: 病案对象
            result: 分组结果
            diffs: 差异分析结果

        Returns:
            包含各类申诉材料的字典
        """
        materials = {}

        materials["基本情况说明"] = self._generate_basic_info(medical_record, result)
        materials["申诉理由"] = self._generate_appeal_reason(medical_record, result, diffs)
        materials["补充说明"] = self._generate_supplementary_info(medical_record, result)
        materials["附件清单"] = self._generate_attachment_list()

        return materials

    def _generate_basic_info(self, medical_record: MedicalRecord, result: DRGResult) -> str:
        """生成基本情况说明"""
        lines = [
            "一、基本情况",
            f"  病案号：{medical_record.patient_id}",
            f"  性别：{medical_record.gender or '未填写'}",
            f"  年龄：{medical_record.age or '未填写'}岁",
            f"  入院日期：{medical_record.admission_date}",
            f"  出院日期：{medical_record.discharge_date}",
            f"  住院天数：{medical_record.stay_days}天",
        ]

        if medical_record.department:
            lines.append(f"  住院科室：{medical_record.department}")

        if medical_record.discharge_way:
            lines.append(f"  出院方式：{medical_record.discharge_way}")

        lines.append("")
        lines.append("  诊断信息：")
        primary = medical_record.primary_diagnosis
        if primary:
            lines.append(f"    主诊断：{primary.code} {primary.name}")
        for sec in medical_record.secondary_diagnoses:
            lines.append(f"    附诊：{sec.code} {sec.name}")

        if medical_record.operations:
            lines.append("")
            lines.append("  手术操作信息：")
            for op in medical_record.operations:
                lines.append(f"    {op.code} {op.name}（{op.date}）")

        lines.append("")
        lines.append("  分组结果：")
        if result.drg_group:
            lines.append(f"    DRG组：{result.drg_group.code} {result.drg_group.name}")
            if result.drg_group.weight:
                lines.append(f"    权重：{result.drg_group.weight}")
            if result.drg_group.standard_cost:
                lines.append(f"    标准费用：{result.drg_group.standard_cost}元")
        else:
            lines.append("    未匹配到 DRG 分组")

        return "\n".join(lines)

    def _generate_appeal_reason(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult]
    ) -> str:
        """生成申诉理由"""
        lines = ["二、申诉理由"]

        errors = [d for d in diffs if d.severity == DiffSeverity.ERROR.value]
        warnings = [d for d in diffs if d.severity == DiffSeverity.WARNING.value]

        if errors:
            lines.append("")
            lines.append("  经核查，发现以下需要修正的问题：")
            for i, diff in enumerate(errors, 1):
                lines.append(f"  {i}. {diff.description}")
                if diff.suggestion:
                    lines.append(f"     依据说明：{diff.suggestion}")

        if warnings:
            lines.append("")
            lines.append("  另发现以下需要注意的问题：")
            for i, diff in enumerate(warnings, 1):
                lines.append(f"  {i}. {diff.description}")

        if not errors and not warnings:
            lines.append("")
            lines.append("  经核查，病案信息填写完整、准确，分组结果符合实际情况。")
            lines.append("  如审核结果与本病案实际诊疗过程存在差异，请予以复议。")

        # 如果有备选分组
        if result.has_alternatives:
            lines.append("")
            lines.append("  备选分组方案：")
            for alt in result.alternative_groups[:3]:
                lines.append(f"    {alt.code} {alt.name}")
            lines.append("  如主分组存在争议，建议按备选方案重新评估。")

        return "\n".join(lines)

    def _generate_supplementary_info(
        self,
        medical_record: MedicalRecord,
        result: DRGResult
    ) -> str:
        """生成补充说明"""
        lines = [
            "三、补充说明",
            "",
            "  1. 本病案如实反映患者住院期间的实际诊疗过程，所有诊断和手术操作均有病历记录支持。",
            "  2. 如需进一步核实相关情况，本院可提供完整的病程记录、手术记录及医嘱单等资料。",
            "  3. 如对本次分组结果有疑问，请联系本院医保办进行沟通。",
        ]

        if medical_record.total_cost:
            lines.append(f"  4. 本次住院总费用：{medical_record.total_cost}元。")

        return "\n".join(lines)

    def _generate_attachment_list(self) -> str:
        """生成附件清单"""
        lines = [
            "四、附件清单",
            "",
            "  1. 病案首页复印件",
            "  2. 入院记录",
            "  3. 手术记录（如有手术）",
            "  4. 出院记录",
            "  5. 长期医嘱单",
            "  6. 临时医嘱单",
            "  7. 检验检查报告",
            "",
            "  如需其他材料，请与本院医保办联系。",
        ]
        return "\n".join(lines)

    def generate_full_draft(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult]
    ) -> str:
        """
        生成完整的申诉材料草稿（格式化文本）

        Args:
            medical_record: 病案对象
            result: 分组结果
            diffs: 差异分析结果

        Returns:
            完整申诉材料文本
        """
        title = "DRG 分组申诉材料（草稿）"
        date_str = datetime.now().strftime("%Y年%m月%d日")

        lines = [
            title,
            "",
            f"生成日期：{date_str}",
            "",
            "-" * 60,
            "",
        ]

        materials = self.generate(medical_record, result, diffs)

        for section_name, content in materials.items():
            lines.append(content)
            lines.append("")
            lines.append("-" * 60)
            lines.append("")

        lines.append("")
        lines.append(f"申诉单位：______________（盖章）")
        lines.append("")
        lines.append(f"经办人：______________")
        lines.append("")
        lines.append(f"联系电话：______________")
        lines.append("")
        lines.append(f"日期：______________")

        return "\n".join(lines)


class DiffAnalyzer:
    """
    DRG 差异分析器（统一入口）

    整合诊断、手术、时间线分析器和说明生成器
    """

    def __init__(self):
        self.diag_analyzer = DiagnosisDiffAnalyzer()
        self.op_analyzer = OperationDiffAnalyzer()
        self.timeline_analyzer = TimelineDiffAnalyzer()
        self.expl_generator = ExplanationGenerator()
        self.appeal_generator = AppealDraftGenerator()

    def analyze(
        self,
        medical_record: MedicalRecord,
        result: DRGResult
    ) -> List[DiffResult]:
        """
        综合分析病案的 DRG 分组差异

        Args:
            medical_record: 病案对象
            result: 分组结果

        Returns:
            所有差异分析结果列表
        """
        all_diffs: List[DiffResult] = []

        # 诊断差异分析
        diag_diffs = self.diag_analyzer.analyze(medical_record, result)
        all_diffs.extend(diag_diffs)

        # 手术操作差异分析
        op_diffs = self.op_analyzer.analyze(medical_record, result)
        all_diffs.extend(op_diffs)

        # 时间线差异分析
        timeline_diffs = self.timeline_analyzer.analyze(medical_record, result)
        all_diffs.extend(timeline_diffs)

        return all_diffs

    def generate_explanation(self, diffs: List[DiffResult]) -> str:
        """
        生成差异说明

        Args:
            diffs: 差异分析结果列表

        Returns:
            中文差异说明文本
        """
        return self.expl_generator.generate(diffs)

    def generate_appeal_draft(
        self,
        medical_record: MedicalRecord,
        result: DRGResult,
        diffs: List[DiffResult]
    ) -> str:
        """
        生成申诉材料草稿

        Args:
            medical_record: 病案对象
            result: 分组结果
            diffs: 差异分析结果

        Returns:
            完整申诉材料文本
        """
        return self.appeal_generator.generate_full_draft(medical_record, result, diffs)

    def analyze_and_report(
        self,
        medical_record: MedicalRecord,
        result: DRGResult
    ) -> Dict[str, Any]:
        """
        完整分析并生成报告

        Args:
            medical_record: 病案对象
            result: 分组结果

        Returns:
            包含分析结果的完整报告字典
        """
        diffs = self.analyze(medical_record, result)

        return {
            "patient_id": medical_record.patient_id,
            "primary_diagnosis": medical_record.primary_diagnosis.code if medical_record.primary_diagnosis else None,
            "drg_group": result.drg_group.code if result.drg_group else None,
            "diffs": [d.to_dict() for d in diffs],
            "explanation": self.generate_explanation(diffs),
            "has_errors": any(d.severity == DiffSeverity.ERROR.value for d in diffs),
            "has_warnings": any(d.severity == DiffSeverity.WARNING.value for d in diffs),
        }
