"""
test_models.py - 数据模型单元测试
"""

import sys
from pathlib import Path
from datetime import date

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
from models import (
    Diagnosis,
    Operation,
    MedicalRecord,
    DRGGroup,
    DRGRule,
    DRGResult,
    DiffResult,
    DiagnosisType,
    OperationType
)


class TestDiagnosis:
    """Diagnosis 模型测试"""

    def test_create_diagnosis(self):
        """测试创建诊断对象"""
        diag = Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)
        assert diag.code == "J18.9"
        assert diag.name == "肺炎"
        assert diag.type == DiagnosisType.PRIMARY
        assert diag.description is None

    def test_diagnosis_from_dict(self):
        """测试从字典创建诊断"""
        data = {"code": "I10", "name": "高血压", "type": "主诊"}
        diag = Diagnosis.from_dict(data)
        assert diag.code == "I10"
        assert diag.name == "高血压"
        assert diag.type == DiagnosisType.PRIMARY

    def test_diagnosis_to_dict(self):
        """测试诊断转字典"""
        diag = Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)
        result = diag.to_dict()
        assert result["code"] == "J18.9"
        assert result["name"] == "肺炎"
        assert result["type"] == "主诊"

    def test_diagnosis_type_string_conversion(self):
        """测试诊断类型字符串转换"""
        diag = Diagnosis(code="J18.9", name="肺炎", type="主诊")
        assert diag.type == DiagnosisType.PRIMARY

    def test_diagnosis_default_type(self):
        """测试诊断默认类型"""
        diag = Diagnosis(code="J18.9", name="肺炎")
        assert diag.type == DiagnosisType.SECONDARY


class TestOperation:
    """Operation 模型测试"""

    def test_create_operation(self):
        """测试创建手术操作"""
        op = Operation(
            code="31.1",
            name="支气管镜检查",
            date=date(2024, 1, 5),
            type=OperationType.SURGERY,
            level=2
        )
        assert op.code == "31.1"
        assert op.name == "支气管镜检查"
        assert op.date == date(2024, 1, 5)
        assert op.level == 2

    def test_operation_from_dict(self):
        """测试从字典创建手术操作"""
        data = {"code": "45.23", "name": "结肠镜检查", "date": "2024-01-05", "type": "手术"}
        op = Operation.from_dict(data)
        assert op.code == "45.23"
        assert op.date == date(2024, 1, 5)

    def test_operation_to_dict(self):
        """测试手术操作转字典"""
        op = Operation(code="31.1", name="检查", date=date(2024, 1, 5))
        result = op.to_dict()
        assert result["code"] == "31.1"
        assert result["date"] == "2024-01-05"

    def test_operation_type_string_conversion(self):
        """测试手术类型字符串转换"""
        op = Operation(code="31.1", name="检查", date=date(2024, 1, 5), type="操作")
        assert op.type == OperationType.PROCEDURE


class TestMedicalRecord:
    """MedicalRecord 模型测试"""

    def test_create_medical_record(self):
        """测试创建病案"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )
        assert mr.patient_id == "MR001"
        assert mr.admission_date == date(2024, 1, 1)
        assert mr.discharge_date == date(2024, 1, 10)
        assert mr.diagnoses == []
        assert mr.operations == []

    def test_medical_record_with_diagnoses_and_operations(self, sample_diagnosis_primary, sample_operation):
        """测试带诊断和手术的病案"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[sample_diagnosis_primary],
            operations=[sample_operation]
        )
        assert len(mr.diagnoses) == 1
        assert len(mr.operations) == 1

    def test_primary_diagnosis(self, sample_diagnosis_primary, sample_diagnosis_secondary):
        """测试获取主诊断"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[sample_diagnosis_secondary, sample_diagnosis_primary]
        )
        assert mr.primary_diagnosis == sample_diagnosis_primary

    def test_primary_diagnosis_when_none(self):
        """测试无主诊断时"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[]
        )
        assert mr.primary_diagnosis is None

    def test_secondary_diagnoses(self, sample_diagnosis_primary, sample_diagnosis_secondary):
        """测试获取附诊列表"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[sample_diagnosis_primary, sample_diagnosis_secondary]
        )
        secondaries = mr.secondary_diagnoses
        assert len(secondaries) == 1
        assert secondaries[0] == sample_diagnosis_secondary

    def test_stay_days(self):
        """测试住院天数计算"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )
        # 1月1日到1月10日，包含首尾共10天
        assert mr.stay_days == 10

    def test_stay_days_same_day(self):
        """测试当天出院"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 1)
        )
        assert mr.stay_days == 1

    def test_medical_record_to_dict(self, sample_medical_record):
        """测试病案转字典"""
        result = sample_medical_record.to_dict()
        assert result["patient_id"] == "MR001"
        assert result["gender"] == "男"
        assert result["age"] == 65
        assert len(result["diagnoses"]) == 2
        assert len(result["operations"]) == 1

    def test_medical_record_from_dict(self):
        """测试从字典创建病案"""
        data = {
            "patient_id": "MR002",
            "admission_date": "2024-01-01",
            "discharge_date": "2024-01-10",
            "gender": "女",
            "age": 50,
            "diagnoses": [
                {"code": "J18.9", "name": "肺炎", "type": "主诊"}
            ],
            "operations": []
        }
        mr = MedicalRecord.from_dict(data)
        assert mr.patient_id == "MR002"
        assert mr.gender == "女"
        assert mr.age == 50
        assert len(mr.diagnoses) == 1
        assert mr.admission_date == date(2024, 1, 1)


class TestDRGRule:
    """DRGRule 模型测试"""

    def test_create_drg_rule(self):
        """测试创建 DRG 规则"""
        rule = DRGRule(
            condition={"diagnoses": ["J18*"], "operations": ["31.1*"]},
            priority=10,
            excludes=["J18.0"],
            requires=["I10"]
        )
        assert rule.priority == 10
        assert "J18.0" in rule.excludes
        assert "I10" in rule.requires

    def test_drg_rule_defaults(self):
        """测试 DRG 规则默认值"""
        rule = DRGRule(condition={})
        assert rule.priority == 100
        assert rule.excludes == []
        assert rule.requires == []

    def test_drg_rule_to_dict(self):
        """测试规则转字典"""
        rule = DRGRule(condition={"diagnoses": ["J18*"]}, priority=5)
        result = rule.to_dict()
        assert result["priority"] == 5
        assert result["condition"]["diagnoses"] == ["J18*"]

    def test_drg_rule_from_dict(self):
        """测试从字典创建规则"""
        data = {"condition": {"diagnoses": ["J18*"]}, "priority": 20}
        rule = DRGRule.from_dict(data)
        assert rule.priority == 20


class TestDRGGroup:
    """DRGGroup 模型测试"""

    def test_create_drg_group(self, sample_drg_rule):
        """测试创建 DRG 组"""
        group = DRGGroup(
            code="ET23",
            name="呼吸系统操作伴肺炎",
            mdc_code="J",
            rules=[sample_drg_rule],
            weight=1.5
        )
        assert group.code == "ET23"
        assert group.mdc_code == "J"
        assert group.weight == 1.5

    def test_drg_group_to_dict(self, sample_drg_group):
        """测试 DRG 组转字典"""
        result = sample_drg_group.to_dict()
        assert result["code"] == "ET23"
        assert result["name"] == "呼吸系统操作伴肺炎"
        assert result["weight"] == 1.5

    def test_drg_group_from_dict(self):
        """测试从字典创建 DRG 组"""
        data = {
            "code": "GT15",
            "name": "消化系统疾病",
            "mdc_code": "K",
            "weight": 1.2,
            "rules": []
        }
        group = DRGGroup.from_dict(data)
        assert group.code == "GT15"
        assert group.mdc_code == "K"


class TestDRGResult:
    """DRGResult 模型测试"""

    def test_create_drg_result(self, sample_medical_record, sample_drg_group):
        """测试创建 DRG 结果"""
        result = DRGResult(
            medical_record=sample_medical_record,
            drg_group=sample_drg_group,
            score=0.85,
            reason="主诊断匹配"
        )
        assert result.medical_record == sample_medical_record
        assert result.drg_group == sample_drg_group
        assert result.score == 0.85

    def test_drg_result_is_matched(self, sample_medical_record):
        """测试是否成功匹配"""
        result_matched = DRGResult(
            medical_record=sample_medical_record,
            drg_group=DRGGroup(code="ET23", name="测试", mdc_code="J")
        )
        assert result_matched.is_matched is True

        result_unmatched = DRGResult(medical_record=sample_medical_record)
        assert result_unmatched.is_matched is False

    def test_drg_result_has_alternatives(self, sample_medical_record, sample_drg_group):
        """测试是否有备选方案"""
        result = DRGResult(
            medical_record=sample_medical_record,
            drg_group=sample_drg_group,
            alternative_groups=[
                DRGGroup(code="ET24", name="备选1", mdc_code="J"),
                DRGGroup(code="ET25", name="备选2", mdc_code="J")
            ]
        )
        assert result.has_alternatives is True
        assert len(result.alternative_groups) == 2

    def test_drg_result_to_dict(self, sample_medical_record, sample_drg_group):
        """测试 DRG 结果转字典"""
        result = DRGResult(
            medical_record=sample_medical_record,
            drg_group=sample_drg_group,
            score=0.9
        )
        data = result.to_dict()
        assert data["score"] == 0.9
        assert data["is_matched"] is True


class TestDiffResult:
    """DiffResult 模型测试"""

    def test_create_diff_result(self, sample_medical_record, sample_drg_group):
        """测试创建差异结果"""
        drg_result = DRGResult(
            medical_record=sample_medical_record,
            drg_group=sample_drg_group
        )
        diff = DiffResult(
            result=drg_result,
            diff_type="diagnosis_conflict",
            description="主诊断与附诊存在组合差异",
            suggestion="建议核实",
            severity="warning"
        )
        assert diff.diff_type == "diagnosis_conflict"
        assert diff.severity == "warning"

    def test_diff_result_to_dict(self, sample_medical_record, sample_drg_group):
        """测试差异结果转字典"""
        drg_result = DRGResult(
            medical_record=sample_medical_record,
            drg_group=sample_drg_group
        )
        diff = DiffResult(
            result=drg_result,
            diff_type="test",
            description="测试",
            severity="info"
        )
        data = diff.to_dict()
        assert data["diff_type"] == "test"
        assert data["severity"] == "info"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
