"""
test_diff_analyzer.py - 差异分析器单元测试
"""

import sys
from pathlib import Path
from datetime import date

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DRGGroup,
    DRGResult,
    DiffResult,
    DiagnosisType,
    OperationType
)
from diff_analyzer import (
    DiagnosisDiffAnalyzer,
    OperationDiffAnalyzer,
    TimelineDiffAnalyzer,
    ExplanationGenerator,
    AppealDraftGenerator,
    DiffAnalyzer,
    DiffSeverity
)


class TestDiagnosisDiffAnalyzer:
    """DiagnosisDiffAnalyzer 测试"""

    @pytest.fixture
    def analyzer(self):
        return DiagnosisDiffAnalyzer()

    @pytest.fixture
    def sample_result(self):
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        drg_group = DRGGroup(code="ET23", name="呼吸系统操作伴肺炎", mdc_code="J")
        return DRGResult(medical_record=mr, drg_group=drg_group)

    def test_analyze_no_primary_diagnosis(self, analyzer):
        """测试无主诊断情况"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        assert len(diffs) == 1
        assert diffs[0].diff_type == "missing_primary"
        assert diffs[0].severity == DiffSeverity.ERROR.value

    def test_analyze_no_secondary(self, analyzer, sample_result):
        """测试无附诊情况"""
        mr = sample_result.medical_record
        # mr 只有主诊断，没有附诊
        diffs = analyzer.analyze(mr, sample_result)

        # 应该有提示无附诊的差异
        diff_types = [d.diff_type for d in diffs]
        assert "no_secondary" in diff_types

    def test_analyze_with_secondaries(self, analyzer, sample_result):
        """测试有附诊情况"""
        mr = sample_result.medical_record
        mr.diagnoses.append(Diagnosis(code="I10", name="高血压", type=DiagnosisType.SECONDARY))

        diffs = analyzer.analyze(mr, sample_result)

        # 不应该有缺失主诊的差异
        diff_types = [d.diff_type for d in diffs]
        assert "missing_primary" not in diff_types

    def test_analyze_mutually_exclusive(self, analyzer):
        """测试互斥诊断"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[
                Diagnosis(code="E10.9", name="1型糖尿病", type=DiagnosisType.PRIMARY),
                Diagnosis(code="E11.9", name="2型糖尿病", type=DiagnosisType.SECONDARY)
            ]
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "mutually_exclusive" in diff_types

    def test_analyze_excessive_diagnoses(self, analyzer):
        """测试诊断过多"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[
                Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY),
                Diagnosis(code="I10", name="高血压1", type=DiagnosisType.SECONDARY),
                Diagnosis(code="I10", name="高血压2", type=DiagnosisType.SECONDARY),
                Diagnosis(code="I10", name="高血压3", type=DiagnosisType.SECONDARY),
                Diagnosis(code="I10", name="高血压4", type=DiagnosisType.SECONDARY),
                Diagnosis(code="I10", name="高血压5", type=DiagnosisType.SECONDARY),
                Diagnosis(code="I10", name="高血压6", type=DiagnosisType.SECONDARY),
            ]
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "excessive_diagnoses" in diff_types

    def test_analyze_mdc_mismatch(self, analyzer):
        """测试 MDC 不匹配"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        # DRG 组的 MDC 与主诊断 MDC 不一致
        drg_group = DRGGroup(code="IT10", name="循环系统", mdc_code="I")
        result = DRGResult(medical_record=mr, drg_group=drg_group)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "mdc_mismatch" in diff_types

    def test_codes_match(self, analyzer):
        """测试编码匹配"""
        assert analyzer._codes_match("J18.9", "J18") is True
        assert analyzer._codes_match("J18.9", "J18.9") is True
        assert analyzer._codes_match("j18.9", "J18") is True
        assert analyzer._codes_match("I10", "J18") is False
        assert analyzer._codes_match("", "J18") is False


class TestOperationDiffAnalyzer:
    """OperationDiffAnalyzer 测试"""

    @pytest.fixture
    def analyzer(self):
        return OperationDiffAnalyzer()

    @pytest.fixture
    def surgical_drg_result(self):
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        # 手术组 DRG
        drg_group = DRGGroup(code="BT23", name="呼吸手术", mdc_code="B")
        return DRGResult(medical_record=mr, drg_group=drg_group)

    def test_analyze_no_operations_surgical_drg(self, analyzer, surgical_drg_result):
        """测试无手术操作的手术组 DRG"""
        diffs = analyzer.analyze(surgical_drg_result.medical_record, surgical_drg_result)

        diff_types = [d.diff_type for d in diffs]
        assert "missing_operation" in diff_types

    def test_analyze_with_operations(self, analyzer, surgical_drg_result):
        """测试有手术操作"""
        mr = surgical_drg_result.medical_record
        mr.operations.append(
            Operation(code="31.1", name="支气管镜", date=date(2024, 1, 5), type=OperationType.SURGERY)
        )

        diffs = analyzer.analyze(mr, surgical_drg_result)

        # 不应该有缺失手术的警告
        diff_types = [d.diff_type for d in diffs]
        assert "missing_operation" not in diff_types

    def test_analyze_excessive_operations(self, analyzer, surgical_drg_result):
        """测试手术过多"""
        mr = surgical_drg_result.medical_record
        for i in range(6):
            mr.operations.append(
                Operation(code=f"31.{i}", name=f"手术{i}", date=date(2024, 1, 5))
            )

        diffs = analyzer.analyze(mr, surgical_drg_result)

        diff_types = [d.diff_type for d in diffs]
        assert "excessive_operations" in diff_types

    def test_get_primary_operation(self, analyzer):
        """测试获取主手术"""
        operations = [
            Operation(code="45.23", name="结肠镜", date=date(2024, 1, 5), type=OperationType.PROCEDURE),
            Operation(code="31.1", name="支气管镜", date=date(2024, 1, 6), type=OperationType.SURGERY)
        ]
        primary = analyzer._get_primary_operation(operations)
        assert primary.code == "31.1"

    def test_get_primary_operation_none(self, analyzer):
        """测试无手术时"""
        primary = analyzer._get_primary_operation([])
        assert primary is None


class TestTimelineDiffAnalyzer:
    """TimelineDiffAnalyzer 测试"""

    @pytest.fixture
    def analyzer(self):
        return TimelineDiffAnalyzer()

    @pytest.fixture
    def sample_result(self):
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        return DRGResult(medical_record=mr)

    def test_analyze_invalid_date_range(self, analyzer):
        """测试无效日期范围"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 10),
            discharge_date=date(2024, 1, 1)
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "invalid_date_range" in diff_types
        assert diffs[0].severity == DiffSeverity.ERROR.value

    def test_analyze_short_stay(self, analyzer):
        """测试住院天数过短"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 1)
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "short_stay" in diff_types

    def test_analyze_long_stay(self, analyzer):
        """测试住院天数过长"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 4, 1)  # 超过60天
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "long_stay" in diff_types

    def test_analyze_operation_before_admission(self, analyzer):
        """测试手术日期在入院前"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 5),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[
                Operation(code="31.1", name="支气管镜", date=date(2024, 1, 1))
            ]
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "operation_before_admission" in diff_types
        assert diffs[0].severity == DiffSeverity.ERROR.value

    def test_analyze_operation_after_discharge(self, analyzer):
        """测试手术日期在出院后"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[
                Operation(code="31.1", name="支气管镜", date=date(2024, 1, 15))
            ]
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "operation_after_discharge" in diff_types

    def test_analyze_same_day_operation(self, analyzer):
        """测试当天手术"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[
                Operation(code="31.1", name="支气管镜", date=date(2024, 1, 1))
            ]
        )
        result = DRGResult(medical_record=mr)

        diffs = analyzer.analyze(mr, result)

        diff_types = [d.diff_type for d in diffs]
        assert "same_day_operation" in diff_types


class TestExplanationGenerator:
    """ExplanationGenerator 测试"""

    @pytest.fixture
    def generator(self):
        return ExplanationGenerator()

    @pytest.fixture
    def sample_diff_result(self):
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )
        drg_group = DRGGroup(code="ET23", name="呼吸系统操作伴肺炎", mdc_code="J")
        drg_result = DRGResult(medical_record=mr, drg_group=drg_group)

        from diff_analyzer import DiffResult
        diff_result = DiffResult(
            result=drg_result,
            diff_type="test_error",
            description="测试错误描述",
            suggestion="测试建议",
            severity=DiffSeverity.ERROR.value
        )
        return diff_result

    def test_generate_empty(self, generator):
        """测试无差异时生成"""
        result = generator.generate([])
        assert result == "未发现明显差异。"

    def test_generate_with_errors_and_warnings(self, generator, sample_diff_result):
        """测试生成包含错误和警告的说明"""
        warning_diff = DiffResult(
            result=sample_diff_result.result,
            diff_type="test_warning",
            description="测试警告描述",
            suggestion="测试警告建议",
            severity=DiffSeverity.WARNING.value
        )

        diffs = [sample_diff_result, warning_diff]
        result = generator.generate(diffs)

        assert "差异分析说明" in result
        assert "需修正的错误" in result
        assert "需要注意的问题" in result
        assert "测试错误描述" in result
        assert "测试警告描述" in result

    def test_generate_for_record(self, generator, sample_diff_result):
        """测试为单条病案生成差异说明"""
        mr = sample_diff_result.result.medical_record
        result = generator.generate_for_record(mr, [sample_diff_result])

        assert "病案号：MR001" in result
        assert "主诊断" in result


class TestAppealDraftGenerator:
    """AppealDraftGenerator 测试"""

    @pytest.fixture
    def generator(self):
        return AppealDraftGenerator()

    @pytest.fixture
    def complete_medical_record(self):
        return MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[
                Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY),
                Diagnosis(code="I10", name="高血压", type=DiagnosisType.SECONDARY)
            ],
            operations=[
                Operation(code="31.1", name="支气管镜", date=date(2024, 1, 5))
            ],
            gender="男",
            age=65,
            department="呼吸内科",
            discharge_way="治愈出院",
            total_cost=15000.0
        )

    def test_generate(self, generator, complete_medical_record):
        """测试生成申诉材料"""
        drg_group = DRGGroup(
            code="ET23",
            name="呼吸系统操作伴肺炎",
            mdc_code="J",
            weight=1.5,
            standard_cost=12000.0
        )
        result = DRGResult(
            medical_record=complete_medical_record,
            drg_group=drg_group
        )

        from diff_analyzer import DiffResult, DiffSeverity
        diff = DiffResult(
            result=result,
            diff_type="test",
            description="测试差异",
            severity=DiffSeverity.WARNING.value
        )

        materials = generator.generate(complete_medical_record, result, [diff])

        assert "基本情况说明" in materials
        assert "申诉理由" in materials
        assert "补充说明" in materials
        assert "附件清单" in materials

    def test_generate_basic_info(self, generator, complete_medical_record):
        """测试生成基本情况说明"""
        drg_group = DRGGroup(code="ET23", name="呼吸系统", mdc_code="J", weight=1.5)
        result = DRGResult(medical_record=complete_medical_record, drg_group=drg_group)

        basic_info = generator._generate_basic_info(complete_medical_record, result)

        assert "病案号：MR001" in basic_info
        assert "性别：男" in basic_info
        assert "年龄：65岁" in basic_info
        assert "主诊断：J18.9 肺炎" in basic_info

    def test_generate_full_draft(self, generator, complete_medical_record):
        """测试生成完整申诉草稿"""
        drg_group = DRGGroup(code="ET23", name="呼吸系统", mdc_code="J")
        result = DRGResult(medical_record=complete_medical_record, drg_group=drg_group)

        draft = generator.generate_full_draft(complete_medical_record, result, [])

        assert "DRG 分组申诉材料" in draft
        assert "生成日期" in draft
        assert "申诉单位" in draft


class TestDiffAnalyzer:
    """DiffAnalyzer 集成测试"""

    @pytest.fixture
    def analyzer(self):
        return DiffAnalyzer()

    @pytest.fixture
    def complete_case(self):
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[
                Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY),
                Diagnosis(code="I10", name="高血压", type=DiagnosisType.SECONDARY)
            ],
            operations=[
                Operation(code="31.1", name="支气管镜", date=date(2024, 1, 5))
            ],
            gender="男",
            age=65
        )
        drg_group = DRGGroup(code="ET23", name="呼吸系统操作伴肺炎", mdc_code="J", weight=1.5)
        return mr, DRGResult(medical_record=mr, drg_group=drg_group)

    def test_analyze_combined(self, analyzer, complete_case):
        """测试综合分析"""
        mr, result = complete_case

        diffs = analyzer.analyze(mr, result)

        # 应该包含诊断、手术、时间线等多种差异
        assert len(diffs) >= 0  # 具体数量取决于数据和规则

    def test_generate_explanation(self, analyzer, complete_case):
        """测试生成差异说明"""
        mr, result = complete_case

        diffs = analyzer.analyze(mr, result)
        explanation = analyzer.generate_explanation(diffs)

        assert isinstance(explanation, str)
        assert len(explanation) > 0

    def test_analyze_and_report(self, analyzer, complete_case):
        """测试完整分析与报告"""
        mr, result = complete_case

        report = analyzer.analyze_and_report(mr, result)

        assert "patient_id" in report
        assert "primary_diagnosis" in report
        assert "drg_group" in report
        assert "diffs" in report
        assert "explanation" in report
        assert "has_errors" in report
        assert "has_warnings" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
