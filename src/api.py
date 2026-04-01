"""
DRG 分组辅助核查工具 - FastAPI Web 服务

提供 HTTP API 接口，支持病案分组、差异分析、申诉材料生成
"""

import sys
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import date, datetime

# 添加 src 目录到路径以便导入
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, HTTPException, Query, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from contextlib import asynccontextmanager

from auth import (
    verify_api_key,
    setup_middleware,
    rate_limiter,
    request_logger,
)
from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DiagnosisType,
    OperationType,
    DRGResult
)
from data_parser import DataParser
from rules_engine import DRGRulesEngine
from diff_analyzer import DiffAnalyzer
from exceptions import (
    DRGBaseException,
    DRGDataException,
    DRGRuleException,
    DRGGroupException,
    DRGFileException,
    DRGAuthException,
    DRGSystemException,
    ErrorCode,
    data_error,
    rule_error,
    group_error,
    file_error,
    auth_error,
    system_error,
    drg_exception_handler,
    general_exception_handler,
    format_exception,
    get_error_response
)


# ========== Pydantic 请求/响应模型 ==========

class DiagnosisInput(BaseModel):
    """诊断输入模型"""
    code: str = Field(..., description="诊断编码（ICD-10）")
    name: str = Field("", description="诊断名称")
    type: str = Field("主诊", description="诊断类型：主诊/附诊")

    class Config:
        json_schema_extra = {
            "example": {
                "code": "J18.901",
                "name": "肺炎",
                "type": "主诊"
            }
        }


class OperationInput(BaseModel):
    """手术操作输入模型"""
    code: str = Field(..., description="手术操作编码（ICD-9-CM-3）")
    name: str = Field("", description="手术操作名称")
    date: str = Field(..., description="手术日期（YYYY-MM-DD）")
    type: str = Field("手术", description="手术类型：手术/操作/麻醉")
    level: Optional[int] = Field(None, description="手术级别")

    class Config:
        json_schema_extra = {
            "example": {
                "code": "31.1",
                "name": "气管切开术",
                "date": "2024-01-15",
                "type": "手术",
                "level": 3
            }
        }


class MedicalRecordInput(BaseModel):
    """病案首页输入模型"""
    patient_id: str = Field(..., description="患者ID/病案号")
    admission_date: str = Field(..., description="入院日期（YYYY-MM-DD）")
    discharge_date: str = Field(..., description="出院日期（YYYY-MM-DD）")
    gender: Optional[str] = Field(None, description="性别：男/女")
    age: Optional[int] = Field(None, description="年龄")
    department: Optional[str] = Field(None, description="科室")
    discharge_way: Optional[str] = Field(None, description="出院方式")
    total_cost: Optional[float] = Field(None, description="总费用")
    diagnoses: List[DiagnosisInput] = Field(default_factory=list, description="诊断列表")
    operations: List[OperationInput] = Field(default_factory=list, description="手术操作列表")

    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "P001",
                "admission_date": "2024-01-10",
                "discharge_date": "2024-01-20",
                "gender": "男",
                "age": 65,
                "department": "呼吸内科",
                "diagnoses": [
                    {"code": "J18.901", "name": "肺炎", "type": "主诊"},
                    {"code": "I10", "name": "高血压", "type": "附诊"}
                ],
                "operations": [
                    {"code": "31.1", "name": "气管切开术", "date": "2024-01-15", "type": "手术", "level": 3}
                ]
            }
        }


class BatchClassifyRequest(BaseModel):
    """批量分类请求模型"""
    medical_records: List[MedicalRecordInput] = Field(..., description="病案列表")

    class Config:
        json_schema_extra = {
            "example": {
                "medical_records": [
                    {
                        "patient_id": "P001",
                        "admission_date": "2024-01-10",
                        "discharge_date": "2024-01-20",
                        "diagnoses": [{"code": "J18.901", "name": "肺炎", "type": "主诊"}]
                    }
                ]
            }
        }


class DiffRequest(BaseModel):
    """差异分析请求模型"""
    medical_record: MedicalRecordInput = Field(..., description="病案信息")

    class Config:
        json_schema_extra = {
            "example": {
                "medical_record": {
                    "patient_id": "P001",
                    "admission_date": "2024-01-10",
                    "discharge_date": "2024-01-20",
                    "diagnoses": [{"code": "J18.901", "name": "肺炎", "type": "主诊"}]
                }
            }
        }


class AppealRequest(BaseModel):
    """申诉材料请求模型"""
    medical_record: MedicalRecordInput = Field(..., description="病案信息")

    class Config:
        json_schema_extra = {
            "example": {
                "medical_record": {
                    "patient_id": "P001",
                    "admission_date": "2024-01-10",
                    "discharge_date": "2024-01-20",
                    "diagnoses": [{"code": "J18.901", "name": "肺炎", "type": "主诊"}]
                }
            }
        }


class DRGClassifyResponse(BaseModel):
    """DRG 分类响应模型"""
    patient_id: str
    primary_diagnosis: Optional[str] = None
    drg_group: Optional[str] = None
    drg_name: Optional[str] = None
    mdc_code: Optional[str] = None
    weight: Optional[float] = None
    standard_cost: Optional[float] = None
    score: float = 0.0
    has_alternatives: bool = False
    alternative_groups: List[Dict[str, Any]] = []
    reason: str = ""
    diffs: List[Dict[str, Any]] = []
    has_errors: bool = False
    has_warnings: bool = False
    explanation: str = ""


class BatchClassifyResponse(BaseModel):
    """批量分类响应模型"""
    total: int
    success_count: int
    error_count: int
    results: List[DRGClassifyResponse]


class DiffResponse(BaseModel):
    """差异分析响应模型"""
    patient_id: str
    primary_diagnosis: Optional[str] = None
    drg_group: Optional[str] = None
    diffs: List[Dict[str, Any]] = []
    has_errors: bool = False
    has_warnings: bool = False
    explanation: str = ""


class AppealResponse(BaseModel):
    """申诉材料响应模型"""
    patient_id: str
    appeal_draft: str


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str
    timestamp: str
    version: str = "1.0.0"


# ========== 辅助函数 ==========

def convert_input_to_medical_record(input_data: MedicalRecordInput) -> MedicalRecord:
    """将输入模型转换为 MedicalRecord 对象"""
    # 转换诊断
    diagnoses = []
    for diag_input in input_data.diagnoses:
        diag_type = DiagnosisType.PRIMARY if diag_input.type == "主诊" else DiagnosisType.SECONDARY
        diagnoses.append(Diagnosis(
            code=diag_input.code,
            name=diag_input.name,
            type=diag_type
        ))

    # 转换手术操作
    operations = []
    for op_input in input_data.operations:
        op_type_str = op_input.type.lower()
        if op_type_str in ["手术", "surgery"]:
            op_type = OperationType.SURGERY
        elif op_type_str in ["操作", "procedure"]:
            op_type = OperationType.PROCEDURE
        elif op_type_str in ["麻醉", "anesthesia"]:
            op_type = OperationType.ANESTHESIA
        else:
            op_type = OperationType.SURGERY

        # 解析日期
        op_date = datetime.strptime(op_input.date, "%Y-%m-%d").date()

        operations.append(Operation(
            code=op_input.code,
            name=op_input.name,
            date=op_date,
            type=op_type,
            level=op_input.level
        ))

    # 转换日期
    admission_date = datetime.strptime(input_data.admission_date, "%Y-%m-%d").date()
    discharge_date = datetime.strptime(input_data.discharge_date, "%Y-%m-%d").date()

    return MedicalRecord(
        patient_id=input_data.patient_id,
        admission_date=admission_date,
        discharge_date=discharge_date,
        diagnoses=diagnoses,
        operations=operations,
        gender=input_data.gender,
        age=input_data.age,
        department=input_data.department,
        discharge_way=input_data.discharge_way,
        total_cost=input_data.total_cost
    )


def convert_result_to_response(result: DRGResult, medical_record: MedicalRecord, diff_analyzer: DiffAnalyzer) -> DRGClassifyResponse:
    """将分组结果转换为响应模型"""
    diffs = diff_analyzer.analyze(medical_record, result)
    explanation = diff_analyzer.generate_explanation(diffs)

    # 收集备选分组
    alternative_groups = []
    if result.alternative_groups:
        for alt_group in result.alternative_groups[:5]:
            alternative_groups.append({
                "code": alt_group.code,
                "name": alt_group.name,
                "mdc_code": alt_group.mdc_code,
                "weight": alt_group.weight
            })

    return DRGClassifyResponse(
        patient_id=medical_record.patient_id,
        primary_diagnosis=medical_record.primary_diagnosis.code if medical_record.primary_diagnosis else None,
        drg_group=result.drg_group.code if result.drg_group else None,
        drg_name=result.drg_group.name if result.drg_group else None,
        mdc_code=result.drg_group.mdc_code if result.drg_group else None,
        weight=result.drg_group.weight if result.drg_group else None,
        standard_cost=result.drg_group.standard_cost if result.drg_group else None,
        score=result.score,
        has_alternatives=result.has_alternatives,
        alternative_groups=alternative_groups,
        reason=result.reason,
        diffs=[d.to_dict() for d in diffs],
        has_errors=any(d.severity == "error" for d in diffs),
        has_warnings=any(d.severity == "warning" for d in diffs),
        explanation=explanation
    )


# ========== FastAPI 应用 ==========

# 全局引擎实例
_rules_engine: Optional[DRGRulesEngine] = None
_diff_analyzer: Optional[DiffAnalyzer] = None
_data_parser: Optional[DataParser] = None


def get_rules_engine() -> DRGRulesEngine:
    """获取或初始化 DRG 规则引擎"""
    global _rules_engine
    if _rules_engine is None:
        _rules_engine = DRGRulesEngine()
        # 加载默认规则
        _rules_engine.load_rules_from_dict(_get_default_rules())
    return _rules_engine


def get_diff_analyzer() -> DiffAnalyzer:
    """获取差异分析器"""
    global _diff_analyzer
    if _diff_analyzer is None:
        _diff_analyzer = DiffAnalyzer()
    return _diff_analyzer


def get_data_parser() -> DataParser:
    """获取数据解析器"""
    global _data_parser
    if _data_parser is None:
        _data_parser = DataParser()
    return _data_parser


def _get_default_rules() -> Dict[str, Any]:
    """获取默认 DRG 规则"""
    return {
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化
    get_rules_engine()
    get_diff_analyzer()
    get_data_parser()
    yield
    # 关闭时清理（如有需要）


# 创建 FastAPI 应用
app = FastAPI(
    title="DRG 分组辅助核查工具 API",
    description="""
## DRG 分组辅助核查工具

基于规则引擎与病案数据的 DRG 分组辅助核查工具，帮助医保办和病案室快速发现 DRG 分组异常。

### 功能特性

- **单条病案分组**：对单条病案进行 DRG 分组
- **批量分组**：批量处理病案数据
- **差异分析**：分析分组差异，生成中文说明
- **申诉材料生成**：生成符合国内医保申诉习惯的申诉材料草稿

### 使用说明

1. 直接调用各接口即可使用默认规则
2. 支持自定义 DRG 规则文件（通过配置文件）
3. 所有请求/响应均为 JSON 格式
    """,
    version="1.0.0",
    lifespan=lifespan
)

# 添加 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
    ],  # 生产环境应限制具体域名
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# 配置认证与限流中间件（不强制认证，放开使用）
setup_middleware(app, require_auth=False)

# 注册自定义异常处理器
app.add_exception_handler(DRGBaseException, drg_exception_handler)
app.add_exception_handler(DRGDataException, drg_exception_handler)
app.add_exception_handler(DRGRuleException, drg_exception_handler)
app.add_exception_handler(DRGGroupException, drg_exception_handler)
app.add_exception_handler(DRGFileException, drg_exception_handler)
app.add_exception_handler(DRGAuthException, drg_exception_handler)
app.add_exception_handler(DRGSystemException, drg_exception_handler)


# ========== API 路由 ==========

@app.get("/health", response_model=HealthResponse, tags=["系统"])
async def health_check():
    """
    健康检查接口

    返回服务状态和版本信息
    """
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        version="1.0.0"
    )


@app.post("/drg/classify", response_model=DRGClassifyResponse, tags=["DRG 分组"])
async def classify_medical_record(record_input: MedicalRecordInput):
    """
    单条病案 DRG 分组

    对单条病案进行 DRG 分组，返回分组结果和差异分析

    - **patient_id**: 患者ID/病案号
    - **admission_date**: 入院日期（YYYY-MM-DD）
    - **discharge_date**: 出院日期（YYYY-MM-DD）
    - **diagnoses**: 诊断列表（至少包含主诊断）
    - **operations**: 手术操作列表（可选）
    """
    try:
        # 转换输入
        medical_record = convert_input_to_medical_record(record_input)

        # 执行分组
        engine = get_rules_engine()
        result = engine.group(medical_record)

        # 差异分析
        diff_analyzer = get_diff_analyzer()
        response = convert_result_to_response(result, medical_record, diff_analyzer)

        return response

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"数据格式错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"分组处理失败: {str(e)}")


@app.post("/drg/batch-classify", response_model=BatchClassifyResponse, tags=["DRG 分组"])
async def batch_classify(request: BatchClassifyRequest):
    """
    批量病案 DRG 分组

    批量处理多条病案数据，返回分组结果列表

    - **medical_records**: 病案列表
    """
    try:
        engine = get_rules_engine()
        diff_analyzer = get_diff_analyzer()

        results = []
        success_count = 0
        error_count = 0

        for record_input in request.medical_records:
            try:
                medical_record = convert_input_to_medical_record(record_input)
                result = engine.group(medical_record)
                response = convert_result_to_response(result, medical_record, diff_analyzer)
                results.append(response)
                success_count += 1
            except Exception as e:
                # 单条记录错误不影响其他记录
                error_count += 1
                results.append(DRGClassifyResponse(
                    patient_id=record_input.patient_id,
                    has_errors=True,
                    explanation=f"处理失败: {str(e)}"
                ))

        return BatchClassifyResponse(
            total=len(request.medical_records),
            success_count=success_count,
            error_count=error_count,
            results=results
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"批量分组处理失败: {str(e)}")


@app.post("/drg/diff", response_model=DiffResponse, tags=["差异分析"])
async def analyze_diff(request: DiffRequest):
    """
    DRG 差异分析

    对病案进行差异分析，返回差异说明和建议

    - **medical_record**: 病案信息
    """
    try:
        # 转换输入
        medical_record = convert_input_to_medical_record(request.medical_record)

        # 执行分组
        engine = get_rules_engine()
        result = engine.group(medical_record)

        # 差异分析
        diff_analyzer = get_diff_analyzer()
        diffs = diff_analyzer.analyze(medical_record, result)
        explanation = diff_analyzer.generate_explanation(diffs)

        return DiffResponse(
            patient_id=medical_record.patient_id,
            primary_diagnosis=medical_record.primary_diagnosis.code if medical_record.primary_diagnosis else None,
            drg_group=result.drg_group.code if result.drg_group else None,
            diffs=[d.to_dict() for d in diffs],
            has_errors=any(d.severity == "error" for d in diffs),
            has_warnings=any(d.severity == "warning" for d in diffs),
            explanation=explanation
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"数据格式错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"差异分析失败: {str(e)}")


@app.post("/drg/appeal", response_model=AppealResponse, tags=["申诉材料"])
async def generate_appeal(request: AppealRequest):
    """
    生成申诉材料草稿

    根据病案分组结果生成符合国内医保申诉习惯的申诉材料

    - **medical_record**: 病案信息
    """
    try:
        # 转换输入
        medical_record = convert_input_to_medical_record(request.medical_record)

        # 执行分组
        engine = get_rules_engine()
        result = engine.group(medical_record)

        # 差异分析
        diff_analyzer = get_diff_analyzer()
        diffs = diff_analyzer.analyze(medical_record, result)

        # 生成申诉材料
        appeal_draft = diff_analyzer.generate_appeal_draft(medical_record, result, diffs)

        return AppealResponse(
            patient_id=medical_record.patient_id,
            appeal_draft=appeal_draft
        )

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"数据格式错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"申诉材料生成失败: {str(e)}")


@app.get("/", tags=["系统"])
async def root():
    """API 根路径"""
    return {
        "name": "DRG 分组辅助核查工具 API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)