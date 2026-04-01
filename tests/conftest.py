"""
测试配置和共享 fixtures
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
    DRGRule,
    DiagnosisType,
    OperationType
)


@pytest.fixture
def sample_diagnosis_primary():
    """主诊断示例"""
    return Diagnosis(
        code="J18.9",
        name="肺炎",
        type=DiagnosisType.PRIMARY
    )


@pytest.fixture
def sample_diagnosis_secondary():
    """附诊示例"""
    return Diagnosis(
        code="I10",
        name="原发性高血压",
        type=DiagnosisType.SECONDARY
    )


@pytest.fixture
def sample_operation():
    """手术操作示例"""
    return Operation(
        code="31.1",
        name="纤维支气管镜检查",
        date=date(2024, 1, 5),
        type=OperationType.PROCEDURE,
        level=2
    )


@pytest.fixture
def sample_medical_record(sample_diagnosis_primary, sample_diagnosis_secondary, sample_operation):
    """完整病案示例"""
    return MedicalRecord(
        patient_id="MR001",
        admission_date=date(2024, 1, 1),
        discharge_date=date(2024, 1, 10),
        diagnoses=[sample_diagnosis_primary, sample_diagnosis_secondary],
        operations=[sample_operation],
        gender="男",
        age=65,
        department="呼吸内科",
        discharge_way="治愈出院",
        total_cost=15000.0
    )


@pytest.fixture
def sample_drg_rule():
    """DRG 规则示例"""
    return DRGRule(
        condition={"diagnoses": ["J18*"], "operations": ["31.1*"]},
        priority=10,
        excludes=["J18.0"],
        requires=[]
    )


@pytest.fixture
def sample_drg_group(sample_drg_rule):
    """DRG 组示例"""
    return DRGGroup(
        code="ET23",
        name="呼吸系统操作伴肺炎",
        mdc_code="J",
        rules=[sample_drg_rule],
        weight=1.5,
        standard_cost=12000.0
    )
