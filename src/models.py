"""
DRG 分组辅助核查工具 - 核心数据模型

定义病案首页、诊断、手术操作、DRG分组等相关数据结构
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import List, Optional, Dict, Any


class DiagnosisType(Enum):
    """诊断类型枚举"""
    PRIMARY = "主诊"       # 主诊断
    SECONDARY = "附诊"    # 副诊断/其他诊断


class OperationType(Enum):
    """手术操作类型枚举"""
    SURGERY = "手术"
    PROCEDURE = "操作"
    ANESTHESIA = "麻醉"


@dataclass
class Diagnosis:
    """
    诊断模型

    Attributes:
        code: 诊断编码（如 ICD-10 编码）
        name: 诊断名称
        type: 诊断类型（主诊/附诊）
        description: 诊断描述（可选）
    """
    code: str
    name: str
    type: DiagnosisType = DiagnosisType.SECONDARY
    description: Optional[str] = None

    def __post_init__(self):
        if isinstance(self.type, str):
            self.type = DiagnosisType(self.type)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "type": self.type.value,
            "description": self.description
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Diagnosis":
        return cls(
            code=data["code"],
            name=data["name"],
            type=data.get("type", "附诊"),
            description=data.get("description")
        )


@dataclass
class Operation:
    """
    手术操作模型

    Attributes:
        code: 手术操作编码（如 ICD-9-CM-3 编码）
        name: 手术操作名称
        date: 手术操作日期
        type: 手术操作类型
        level: 手术级别（可选，用于分级手术）
    """
    code: str
    name: str
    date: date
    type: OperationType = OperationType.SURGERY
    level: Optional[int] = None

    def __post_init__(self):
        if isinstance(self.type, str):
            self.type = OperationType(self.type)
        if isinstance(self.date, str):
            self.date = datetime.strptime(self.date, "%Y-%m-%d").date()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "date": self.date.strftime("%Y-%m-%d"),
            "type": self.type.value,
            "level": self.level
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Operation":
        return cls(
            code=data["code"],
            name=data["name"],
            date=data["date"],
            type=data.get("type", "手术"),
            level=data.get("level")
        )


@dataclass
class MedicalRecord:
    """
    病案首页模型

    Attributes:
        patient_id: 患者ID
        admission_date: 入院日期
        discharge_date: 出院日期
        diagnoses: 诊断列表
        operations: 手术操作列表
        gender: 性别（可选）
        age: 年龄（可选）
        department: 科室（可选）
        discharge_way: 出院方式（可选）
        total_cost: 总费用（可选）
    """
    patient_id: str
    admission_date: date
    discharge_date: date
    diagnoses: List[Diagnosis] = field(default_factory=list)
    operations: List[Operation] = field(default_factory=list)
    gender: Optional[str] = None
    age: Optional[int] = None
    department: Optional[str] = None
    discharge_way: Optional[str] = None
    total_cost: Optional[float] = None

    def __post_init__(self):
        if isinstance(self.admission_date, str):
            self.admission_date = datetime.strptime(self.admission_date, "%Y-%m-%d").date()
        if isinstance(self.discharge_date, str):
            self.discharge_date = datetime.strptime(self.discharge_date, "%Y-%m-%d").date()

    @property
    def primary_diagnosis(self) -> Optional[Diagnosis]:
        """获取主诊断"""
        for diag in self.diagnoses:
            if diag.type == DiagnosisType.PRIMARY:
                return diag
        return self.diagnoses[0] if self.diagnoses else None

    @property
    def secondary_diagnoses(self) -> List[Diagnosis]:
        """获取所有附诊"""
        return [d for d in self.diagnoses if d.type == DiagnosisType.SECONDARY]

    @property
    def stay_days(self) -> int:
        """计算住院天数"""
        return (self.discharge_date - self.admission_date).days + 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "admission_date": self.admission_date.strftime("%Y-%m-%d"),
            "discharge_date": self.discharge_date.strftime("%Y-%m-%d"),
            "diagnoses": [d.to_dict() for d in self.diagnoses],
            "operations": [o.to_dict() for o in self.operations],
            "gender": self.gender,
            "age": self.age,
            "department": self.department,
            "discharge_way": self.discharge_way,
            "total_cost": self.total_cost
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MedicalRecord":
        diagnoses = [Diagnosis.from_dict(d) for d in data.get("diagnoses", [])]
        operations = [Operation.from_dict(o) for o in data.get("operations", [])]
        return cls(
            patient_id=data["patient_id"],
            admission_date=data["admission_date"],
            discharge_date=data["discharge_date"],
            diagnoses=diagnoses,
            operations=operations,
            gender=data.get("gender"),
            age=data.get("age"),
            department=data.get("department"),
            discharge_way=data.get("discharge_way"),
            total_cost=data.get("total_cost")
        )


@dataclass
class DRGRule:
    """
    DRG 规则模型

    Attributes:
        condition: 匹配条件（诊断和手术组合）
        priority: 优先级（数值越小优先级越高）
        excludes: 排除的诊断/手术编码列表
        requires: 必须包含的诊断/手术编码列表
    """
    condition: Dict[str, Any]  # 如 {"diagnoses": ["J18*"], "operations": ["31.1*"]}
    priority: int = 100
    excludes: List[str] = field(default_factory=list)
    requires: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "condition": self.condition,
            "priority": self.priority,
            "excludes": self.excludes,
            "requires": self.requires
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DRGRule":
        return cls(
            condition=data.get("condition", {}),
            priority=data.get("priority", 100),
            excludes=data.get("excludes", []),
            requires=data.get("requires", [])
        )


@dataclass
class DRGGroup:
    """
    DRG 组模型

    Attributes:
        code: DRG 组编码（如 AA19）
        name: DRG 组名称
        mdc_code: 主要诊断大类编码（如 AA）
        rules: 分组规则列表
        weight: 权重（可选，用于费用计算）
        standard_cost: 标准费用（可选）
    """
    code: str
    name: str
    mdc_code: str
    rules: List[DRGRule] = field(default_factory=list)
    weight: Optional[float] = None
    standard_cost: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "mdc_code": self.mdc_code,
            "rules": [r.to_dict() for r in self.rules],
            "weight": self.weight,
            "standard_cost": self.standard_cost
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DRGGroup":
        rules = [DRGRule.from_dict(r) for r in data.get("rules", [])]
        return cls(
            code=data["code"],
            name=data["name"],
            mdc_code=data["mdc_code"],
            rules=rules,
            weight=data.get("weight"),
            standard_cost=data.get("standard_cost")
        )


@dataclass
class DRGResult:
    """
    DRG 分组结果模型

    Attributes:
        medical_record: 原始病案
        drg_group: 匹配的 DRG 组
        alternative_groups: 备选 DRG 组列表（可能匹配的其他组）
        reason: 分组原因/说明
        score: 匹配分数（0-1）
        matched_rules: 匹配的规则列表
        warnings: 警告信息列表
    """
    medical_record: MedicalRecord
    drg_group: Optional[DRGGroup] = None
    alternative_groups: List[DRGGroup] = field(default_factory=list)
    reason: str = ""
    score: float = 0.0
    matched_rules: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_matched(self) -> bool:
        """是否成功匹配到 DRG 组"""
        return self.drg_group is not None

    @property
    def has_alternatives(self) -> bool:
        """是否有备选分组方案"""
        return len(self.alternative_groups) > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "medical_record_id": self.medical_record.patient_id,
            "drg_group": self.drg_group.to_dict() if self.drg_group else None,
            "alternative_groups": [g.to_dict() for g in self.alternative_groups],
            "reason": self.reason,
            "score": self.score,
            "matched_rules": self.matched_rules,
            "warnings": self.warnings,
            "is_matched": self.is_matched,
            "has_alternatives": self.has_alternatives
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], medical_record: MedicalRecord) -> "DRGResult":
        drg_group = DRGGroup.from_dict(data["drg_group"]) if data.get("drg_group") else None
        alternative_groups = [DRGGroup.from_dict(g) for g in data.get("alternative_groups", [])]
        return cls(
            medical_record=medical_record,
            drg_group=drg_group,
            alternative_groups=alternative_groups,
            reason=data.get("reason", ""),
            score=data.get("score", 0.0),
            matched_rules=data.get("matched_rules", []),
            warnings=data.get("warnings", [])
        )


@dataclass
class DiffResult:
    """
    DRG 差异分析结果模型

    Attributes:
        result: 分组结果
        diff_type: 差异类型
        description: 差异描述
        suggestion: 建议
        severity: 严重程度（info/warning/error）
    """
    result: DRGResult
    diff_type: str
    description: str
    suggestion: str = ""
    severity: str = "info"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "diff_type": self.diff_type,
            "description": self.description,
            "suggestion": self.suggestion,
            "severity": self.severity,
            "drg_code": self.result.drg_group.code if self.result.drg_group else None
        }
