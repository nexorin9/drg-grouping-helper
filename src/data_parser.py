"""
DRG 分组辅助核查工具 - 病案首页数据解析器

支持从 CSV/Excel/JSON 格式读取病案首页数据
"""

import csv
import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, date
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable

try:
    import openpyxl
    from openpyxl import load_workbook
    EXCEL_SUPPORT = True
except ImportError:
    EXCEL_SUPPORT = False

try:
    import pandas as pd
    PANDAS_SUPPORT = True
except ImportError:
    PANDAS_SUPPORT = False

from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DiagnosisType,
    OperationType
)


class ParserError(Exception):
    """解析器错误异常"""
    pass


class ValidationError(Exception):
    """数据验证错误异常"""
    pass


class FieldMapper:
    """
    字段映射器

    支持将不同系统的字段名映射到标准模型字段
    """

    # 默认字段映射规则（常见HIS系统字段名 -> 标准字段名）
    DEFAULT_MAPPING = {
        # 患者信息
        "patient_id": ["patient_id", "patientid", "patient_no", "patientno", "病案号", "patient_id"],
        "gender": ["gender", "sex", "患者性别", "性别", "xb"],
        "age": ["age", "患者年龄", "年龄", "nl"],
        "department": ["department", "dept", "科室", "ks", "bz"],
        "admission_date": ["admission_date", "admissiondate", "入院日期", "ryrq", "入院时间"],
        "discharge_date": ["discharge_date", "dischargedate", "出院日期", "cyrq", "出院时间"],
        "discharge_way": ["discharge_way", "dischargeway", "出院方式", "cyfs"],
        "total_cost": ["total_cost", "totalcost", "总费用", "zfy"],

        # 诊断信息
        "diagnosis_code": ["diagnosis_code", "diagnostic_code", "icd10", "诊断编码", "zdcode", "zdm"],
        "diagnosis_name": ["diagnosis_name", "diagnostic_name", "诊断名称", "zdmc"],
        "diagnosis_type": ["diagnosis_type", "diagnostic_type", "诊断类型", "zdlx"],

        # 主诊断标识
        "is_primary": ["is_primary", "primary", "主诊", "zz", "主诊断", "is_main"],
        "primary_diagnosis": ["primary_diagnosis", "main_diagnosis", "主诊断", "zzd"],

        # 手术信息
        "operation_code": ["operation_code", "surgery_code", "icd9", "手术编码", "ssbm", "ssm"],
        "operation_name": ["operation_name", "surgery_name", "手术名称", "ssmc"],
        "operation_date": ["operation_date", "surgery_date", "手术日期", "ssrq"],
        "operation_type": ["operation_type", "surgery_type", "手术类型", "sslx"],
        "operation_level": ["operation_level", "surgery_level", "手术级别", "ssjb"],
    }

    def __init__(self, custom_mapping: Optional[Dict[str, List[str]]] = None):
        """
        初始化字段映射器

        Args:
            custom_mapping: 自定义映射规则
        """
        self.mapping = self.DEFAULT_MAPPING.copy()
        if custom_mapping:
            self._merge_mapping(custom_mapping)

        # 构建反向映射（标准字段名 -> 实际字段名）
        self.reverse_mapping: Dict[str, str] = {}
        self._build_reverse_mapping()

    def _merge_mapping(self, custom_mapping: Dict[str, List[str]]) -> None:
        """合并自定义映射"""
        for std_field, aliases in custom_mapping.items():
            if std_field in self.mapping:
                self.mapping[std_field].extend(aliases)
            else:
                self.mapping[std_field] = aliases

    def _build_reverse_mapping(self) -> None:
        """构建反向映射表"""
        for std_field, aliases in self.mapping.items():
            for alias in aliases:
                self.reverse_mapping[alias.lower()] = std_field

    def normalize_field(self, field_name: str) -> Optional[str]:
        """
        将任意字段名标准化

        Args:
            field_name: 原始字段名

        Returns:
            标准字段名，如无法识别返回 None
        """
        if not field_name:
            return None
        return self.reverse_mapping.get(field_name.lower().strip())


class BaseParser(ABC):
    """解析器基类"""

    def __init__(self, field_mapper: Optional[FieldMapper] = None):
        self.field_mapper = field_mapper or FieldMapper()

    @abstractmethod
    def parse(self, file_path: str) -> List[MedicalRecord]:
        """解析文件并返回病案列表"""
        pass

    @abstractmethod
    def parse_from_string(self, content: str) -> List[MedicalRecord]:
        """从字符串内容解析病案数据"""
        pass

    def _parse_date(self, date_str: Any) -> Optional[date]:
        """
        解析日期字符串

        支持格式：
        - YYYY-MM-DD
        - YYYY/MM/DD
        - YYYYMMDD
        - YYYY年MM月DD日
        """
        if date_str is None or date_str == "":
            return None

        if isinstance(date_str, datetime):
            return date_str.date()
        if isinstance(date_str, date):
            return date_str

        date_str = str(date_str).strip()

        # 尝试各种日期格式
        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y%m%d",
            "%Y年%m月%d日",
            "%d/%m/%Y",
            "%m/%d/%Y",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue

        return None

    def _parse_int(self, value: Any) -> Optional[int]:
        """解析整数"""
        if value is None or value == "":
            return None
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return None

    def _parse_float(self, value: Any) -> Optional[float]:
        """解析浮点数"""
        if value is None or value == "":
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    def _normalize_diagnosis_type(self, type_str: Optional[str]) -> DiagnosisType:
        """
        标准化诊断类型

        Args:
            type_str: 诊断类型字符串

        Returns:
            DiagnosisType 枚举值
        """
        if not type_str:
            return DiagnosisType.SECONDARY

        type_str = str(type_str).strip().lower()

        # 主诊断标识
        if type_str in ["主诊", "主诊断", "primary", "main", "zz", "is_primary", "1", "true"]:
            return DiagnosisType.PRIMARY

        return DiagnosisType.SECONDARY

    def _normalize_operation_type(self, type_str: Optional[str]) -> OperationType:
        """
        标准化手术类型

        Args:
            type_str: 手术类型字符串

        Returns:
            OperationType 枚举值
        """
        if not type_str:
            return OperationType.SURGERY

        type_str = str(type_str).strip().lower()

        if type_str in ["手术", "surgery", "ss"]:
            return OperationType.SURGERY
        elif type_str in ["操作", "procedure", "cz"]:
            return OperationType.PROCEDURE
        elif type_str in ["麻醉", "anesthesia", "mz"]:
            return OperationType.ANESTHESIA

        return OperationType.SURGERY


class CSVParser(BaseParser):
    """
    CSV 格式病案数据解析器

    支持标准 CSV 格式，包含多诊断、多手术的分行或分列表示
    """

    def __init__(self, field_mapper: Optional[FieldMapper] = None):
        super().__init__(field_mapper)

    def parse(self, file_path: str) -> List[MedicalRecord]:
        """解析 CSV 文件"""
        path = Path(file_path)
        if not path.exists():
            raise ParserError(f"文件不存在: {file_path}")

        try:
            with open(path, 'r', encoding='utf-8-sig') as f:
                content = f.read()
            return self.parse_from_string(content)
        except UnicodeDecodeError:
            # 尝试 GBK 编码
            try:
                with open(path, 'r', encoding='gbk') as f:
                    content = f.read()
                return self.parse_from_string(content)
            except Exception as e:
                raise ParserError(f"无法读取文件 {file_path}: {e}")

    def parse_from_string(self, content: str) -> List[MedicalRecord]:
        """从 CSV 字符串解析"""
        lines = content.strip().split('\n')
        if len(lines) < 2:
            raise ParserError("CSV 数据少于两行（需要表头和数据）")

        # 解析表头
        header = self._parse_csv_line(lines[0])
        field_index = self._build_field_index(header)

        # 验证必需字段
        self._validate_required_fields(field_index)

        # 解析数据行
        records: List[MedicalRecord] = []
        for i, line in enumerate(lines[1:], start=2):
            if not line.strip():
                continue

            try:
                values = self._parse_csv_line(line)
                record = self._parse_record(values, field_index, i)
                records.append(record)
            except Exception as e:
                raise ParserError(f"第 {i} 行解析失败: {e}")

        return records

    def _parse_csv_line(self, line: str) -> List[str]:
        """解析 CSV 行（处理引号）"""
        # 使用 csv 模块解析
        import io
        reader = csv.reader(io.StringIO(line))
        return list(reader)[0] if reader else []

    def _build_field_index(self, header: List[str]) -> Dict[str, int]:
        """构建字段名到索引的映射"""
        field_index: Dict[str, int] = {}
        for idx, field_name in enumerate(header):
            std_field = self.field_mapper.normalize_field(field_name)
            if std_field:
                field_index[std_field] = idx
        return field_index

    def _validate_required_fields(self, field_index: Dict[str, int]) -> None:
        """验证必需字段"""
        required = ["patient_id", "admission_date", "discharge_date"]
        missing = [f for f in required if f not in field_index]
        if missing:
            raise ParserError(f"缺少必需字段: {', '.join(missing)}")

    def _parse_record(self, values: List[str], field_index: Dict[str, int], line_num: int) -> MedicalRecord:
        """解析单条病案记录"""
        def get_value(field: str) -> Optional[str]:
            idx = field_index.get(field)
            if idx is not None and idx < len(values):
                return values[idx].strip()
            return None

        # 基本信息
        patient_id = get_value("patient_id")
        if not patient_id:
            raise ValidationError(f"第 {line_num} 行：缺少患者ID")

        admission_date = self._parse_date(get_value("admission_date"))
        discharge_date = self._parse_date(get_value("discharge_date"))

        if not admission_date:
            raise ValidationError(f"第 {line_num} 行：入院日期无效")
        if not discharge_date:
            raise ValidationError(f"第 {line_num} 行：出院日期无效")

        # 可选字段
        gender = get_value("gender")
        age = self._parse_int(get_value("age"))
        department = get_value("department")
        discharge_way = get_value("discharge_way")
        total_cost = self._parse_float(get_value("total_cost"))

        # 解析诊断（支持多种格式）
        diagnoses = self._parse_diagnoses(values, field_index)

        # 解析手术操作
        operations = self._parse_operations(values, field_index)

        return MedicalRecord(
            patient_id=patient_id,
            admission_date=admission_date,
            discharge_date=discharge_date,
            diagnoses=diagnoses,
            operations=operations,
            gender=gender,
            age=age,
            department=department,
            discharge_way=discharge_way,
            total_cost=total_cost
        )

    def _parse_diagnoses(self, values: List[str], field_index: Dict[str, int]) -> List[Diagnosis]:
        """解析诊断列表"""
        diagnoses = []

        # 尝试多种诊断字段格式
        # 格式1: 诊断编码、诊断名称、诊断类型 分列
        diag_code_idx = field_index.get("diagnosis_code")
        diag_name_idx = field_index.get("diagnosis_name")
        diag_type_idx = field_index.get("diagnosis_type")

        if diag_code_idx is not None and diag_code_idx < len(values):
            code = values[diag_code_idx].strip()
            name = values[diag_name_idx].strip() if diag_name_idx is not None and diag_name_idx < len(values) else ""
            diag_type_str = values[diag_type_idx].strip() if diag_type_idx is not None and diag_type_idx < len(values) else ""
            diag_type = self._normalize_diagnosis_type(diag_type_str)

            if code:
                diagnoses.append(Diagnosis(code=code, name=name, type=diag_type))

        # 格式2: 主诊断单独字段
        primary_diag_idx = field_index.get("primary_diagnosis")
        if primary_diag_idx is not None and primary_diag_idx < len(values):
            primary_str = values[primary_diag_idx].strip()
            if primary_str:
                # 尝试解析 "编码-名称" 或 "编码 名称" 格式
                parts = re.split(r'[-\s]+', primary_str, maxsplit=1)
                code = parts[0].strip() if parts else ""
                name = parts[1].strip() if len(parts) > 1 else ""
                if code:
                    diagnoses.insert(0, Diagnosis(code=code, name=name, type=DiagnosisType.PRIMARY))

        # 格式3: 主诊标识字段
        is_primary_idx = field_index.get("is_primary")
        if is_primary_idx is not None:
            for idx, code_value in enumerate(values):
                if idx >= len(values):
                    break
                code = code_value.strip()
                if code and (diag_code_idx is None or idx != diag_code_idx):
                    name = ""
                    if diag_name_idx is not None and idx < len(values):
                        name = values[diag_name_idx].strip()
                    is_primary = idx == is_primary_idx if is_primary_idx < len(values) else False
                    diag_type = DiagnosisType.PRIMARY if is_primary else DiagnosisType.SECONDARY
                    if code:
                        diagnoses.append(Diagnosis(code=code, name=name, type=diag_type))

        return diagnoses

    def _parse_operations(self, values: List[str], field_index: Dict[str, int]) -> List[Operation]:
        """解析手术操作列表"""
        operations = []

        op_code_idx = field_index.get("operation_code")
        op_name_idx = field_index.get("operation_name")
        op_date_idx = field_index.get("operation_date")
        op_type_idx = field_index.get("operation_type")
        op_level_idx = field_index.get("operation_level")

        if op_code_idx is not None and op_code_idx < len(values):
            code = values[op_code_idx].strip()
            name = values[op_name_idx].strip() if op_name_idx is not None and op_name_idx < len(values) else ""
            op_date = self._parse_date(values[op_date_idx]) if op_date_idx is not None and op_date_idx < len(values) else date.today()
            op_type_str = values[op_type_idx].strip() if op_type_idx is not None and op_type_idx < len(values) else ""
            op_type = self._normalize_operation_type(op_type_str)
            op_level = self._parse_int(values[op_level_idx]) if op_level_idx is not None and op_level_idx < len(values) else None

            if code:
                operations.append(Operation(
                    code=code,
                    name=name,
                    date=op_date,
                    type=op_type,
                    level=op_level
                ))

        return operations


class ExcelParser(BaseParser):
    """
    Excel 格式病案数据解析器

    支持 .xlsx 和 .xls 格式
    """

    def __init__(self, field_mapper: Optional[FieldMapper] = None):
        super().__init__(field_mapper)
        if not EXCEL_SUPPORT:
            raise ParserError("openpyxl 未安装，无法解析 Excel 文件。请运行: pip install openpyxl")

    def parse(self, file_path: str, sheet_index: int = 0) -> List[MedicalRecord]:
        """解析 Excel 文件"""
        path = Path(file_path)
        if not path.exists():
            raise ParserError(f"文件不存在: {file_path}")

        try:
            wb = load_workbook(path, data_only=True)
            sheet = wb.worksheets[sheet_index] if sheet_index < len(wb.worksheets) else wb.active

            return self._parse_sheet(sheet)
        except Exception as e:
            raise ParserError(f"解析 Excel 文件失败: {e}")

    def parse_from_string(self, content: str) -> List[MedicalRecord]:
        """Excel 解析器不支持从字符串解析"""
        raise NotImplementedError("Excel 解析器不支持从字符串解析")

    def _parse_sheet(self, sheet) -> List[MedicalRecord]:
        """解析工作表"""
        # 获取表头
        header = [cell.value for cell in sheet[1]]
        field_index = self._build_field_index(header)

        self._validate_required_fields(field_index)

        # 解析数据行
        records: List[MedicalRecord] = []
        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
            if all(cell is None for cell in row):
                continue

            try:
                values = [str(cell) if cell is not None else "" for cell in row]
                record = self._parse_record(values, field_index, row_idx)
                records.append(record)
            except Exception as e:
                raise ParserError(f"第 {row_idx} 行解析失败: {e}")

        return records

    def _build_field_index(self, header: List[Any]) -> Dict[str, int]:
        """构建字段名到索引的映射"""
        field_index: Dict[str, int] = {}
        for idx, field_name in enumerate(header):
            if field_name is None:
                continue
            std_field = self.field_mapper.normalize_field(str(field_name))
            if std_field:
                field_index[std_field] = idx
        return field_index

    def _validate_required_fields(self, field_index: Dict[str, int]) -> None:
        """验证必需字段"""
        required = ["patient_id", "admission_date", "discharge_date"]
        missing = [f for f in required if f not in field_index]
        if missing:
            raise ParserError(f"缺少必需字段: {', '.join(missing)}")

    def _parse_record(self, values: List[str], field_index: Dict[str, int], line_num: int) -> MedicalRecord:
        """解析单条病案记录"""
        def get_value(field: str) -> Optional[str]:
            idx = field_index.get(field)
            if idx is not None and idx < len(values):
                return values[idx].strip()
            return None

        patient_id = get_value("patient_id")
        if not patient_id:
            raise ValidationError(f"第 {line_num} 行：缺少患者ID")

        admission_date = self._parse_date(get_value("admission_date"))
        discharge_date = self._parse_date(get_value("discharge_date"))

        if not admission_date:
            raise ValidationError(f"第 {line_num} 行：入院日期无效")
        if not discharge_date:
            raise ValidationError(f"第 {line_num} 行：出院日期无效")

        gender = get_value("gender")
        age = self._parse_int(get_value("age"))
        department = get_value("department")
        discharge_way = get_value("discharge_way")
        total_cost = self._parse_float(get_value("total_cost"))

        diagnoses = self._parse_diagnoses(values, field_index)
        operations = self._parse_operations(values, field_index)

        return MedicalRecord(
            patient_id=patient_id,
            admission_date=admission_date,
            discharge_date=discharge_date,
            diagnoses=diagnoses,
            operations=operations,
            gender=gender,
            age=age,
            department=department,
            discharge_way=discharge_way,
            total_cost=total_cost
        )

    def _parse_diagnoses(self, values: List[str], field_index: Dict[str, int]) -> List[Diagnosis]:
        """解析诊断列表"""
        diagnoses = []

        diag_code_idx = field_index.get("diagnosis_code")
        diag_name_idx = field_index.get("diagnosis_name")
        diag_type_idx = field_index.get("diagnosis_type")

        if diag_code_idx is not None and diag_code_idx < len(values):
            code = values[diag_code_idx].strip()
            name = values[diag_name_idx].strip() if diag_name_idx is not None and diag_name_idx < len(values) else ""
            diag_type_str = values[diag_type_idx].strip() if diag_type_idx is not None and diag_type_idx < len(values) else ""
            diag_type = self._normalize_diagnosis_type(diag_type_str)

            if code:
                diagnoses.append(Diagnosis(code=code, name=name, type=diag_type))

        primary_diag_idx = field_index.get("primary_diagnosis")
        if primary_diag_idx is not None and primary_diag_idx < len(values):
            primary_str = values[primary_diag_idx].strip()
            if primary_str:
                parts = re.split(r'[-\s]+', primary_str, maxsplit=1)
                code = parts[0].strip() if parts else ""
                name = parts[1].strip() if len(parts) > 1 else ""
                if code:
                    diagnoses.insert(0, Diagnosis(code=code, name=name, type=DiagnosisType.PRIMARY))

        return diagnoses

    def _parse_operations(self, values: List[str], field_index: Dict[str, int]) -> List[Operation]:
        """解析手术操作列表"""
        operations = []

        op_code_idx = field_index.get("operation_code")
        op_name_idx = field_index.get("operation_name")
        op_date_idx = field_index.get("operation_date")
        op_type_idx = field_index.get("operation_type")
        op_level_idx = field_index.get("operation_level")

        if op_code_idx is not None and op_code_idx < len(values):
            code = values[op_code_idx].strip()
            name = values[op_name_idx].strip() if op_name_idx is not None and op_name_idx < len(values) else ""
            op_date = self._parse_date(values[op_date_idx]) if op_date_idx is not None and op_date_idx < len(values) else date.today()
            op_type_str = values[op_type_idx].strip() if op_type_idx is not None and op_type_idx < len(values) else ""
            op_type = self._normalize_operation_type(op_type_str)
            op_level = self._parse_int(values[op_level_idx]) if op_level_idx is not None and op_level_idx < len(values) else None

            if code:
                operations.append(Operation(
                    code=code,
                    name=name,
                    date=op_date,
                    type=op_type,
                    level=op_level
                ))

        return operations


class JSONParser(BaseParser):
    """
    JSON 格式病案数据解析器

    支持标准 JSON 格式，每条记录为单个 JSON 对象或数组
    """

    def __init__(self, field_mapper: Optional[FieldMapper] = None):
        super().__init__(field_mapper)

    def parse(self, file_path: str) -> List[MedicalRecord]:
        """解析 JSON 文件"""
        path = Path(file_path)
        if not path.exists():
            raise ParserError(f"文件不存在: {file_path}")

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return self.parse_from_dict(data)
        except json.JSONDecodeError as e:
            raise ParserError(f"JSON 解析错误: {e}")
        except Exception as e:
            raise ParserError(f"读取文件失败: {e}")

    def parse_from_string(self, content: str) -> List[MedicalRecord]:
        """从 JSON 字符串解析"""
        try:
            data = json.loads(content)
            return self.parse_from_dict(data)
        except json.JSONDecodeError as e:
            raise ParserError(f"JSON 解析错误: {e}")

    def parse_from_dict(self, data: Any) -> List[MedicalRecord]:
        """从字典数据解析"""
        if isinstance(data, list):
            # 数组格式
            return [self._parse_single_record(item) for item in data]
        elif isinstance(data, dict):
            # 单个对象格式
            return [self._parse_single_record(data)]
        else:
            raise ParserError("JSON 数据格式无效，应为对象或数组")

    def _parse_single_record(self, data: Dict[str, Any]) -> MedicalRecord:
        """解析单条病案记录"""
        def get_value(field: str) -> Any:
            # 尝试原始字段名
            if field in data:
                return data[field]

            # 尝试标准化字段名
            std_field = self.field_mapper.normalize_field(field)
            if std_field and std_field in data:
                return data[std_field]

            # 遍历查找（大小写不敏感）
            field_lower = field.lower()
            for key, value in data.items():
                if key.lower() == field_lower:
                    return value

            return None

        patient_id = get_value("patient_id")
        if not patient_id:
            raise ValidationError("缺少患者ID")

        admission_date = self._parse_date(get_value("admission_date"))
        discharge_date = self._parse_date(get_value("discharge_date"))

        if not admission_date:
            raise ValidationError("入院日期无效")
        if not discharge_date:
            raise ValidationError("出院日期无效")

        gender = get_value("gender")
        if gender:
            gender = str(gender)

        age = self._parse_int(get_value("age"))
        department = get_value("department")
        if department:
            department = str(department)
        discharge_way = get_value("discharge_way")
        if discharge_way:
            discharge_way = str(discharge_way)
        total_cost = self._parse_float(get_value("total_cost"))

        # 解析诊断列表
        diagnoses = self._parse_diagnoses(get_value("diagnoses"))

        # 解析手术操作列表
        operations = self._parse_operations(get_value("operations"))

        return MedicalRecord(
            patient_id=str(patient_id),
            admission_date=admission_date,
            discharge_date=discharge_date,
            diagnoses=diagnoses,
            operations=operations,
            gender=gender,
            age=age,
            department=department,
            discharge_way=discharge_way,
            total_cost=total_cost
        )

    def _parse_diagnoses(self, diagnoses_data: Any) -> List[Diagnosis]:
        """解析诊断列表"""
        if not diagnoses_data:
            return []

        diagnoses = []

        if isinstance(diagnoses_data, list):
            for item in diagnoses_data:
                if isinstance(item, dict):
                    code = item.get("code", "")
                    name = item.get("name", "")
                    type_str = item.get("type", "")
                    diag_type = self._normalize_diagnosis_type(type_str)
                    if code:
                        diagnoses.append(Diagnosis(code=code, name=name, type=diag_type))
                elif isinstance(item, str):
                    # 简单字符串格式
                    diagnoses.append(Diagnosis(code=item, name="", type=DiagnosisType.SECONDARY))

        elif isinstance(diagnoses_data, str):
            # 逗号分隔的字符串
            for code in diagnoses_data.split(","):
                code = code.strip()
                if code:
                    diagnoses.append(Diagnosis(code=code, name="", type=DiagnosisType.SECONDARY))

        return diagnoses

    def _parse_operations(self, operations_data: Any) -> List[Operation]:
        """解析手术操作列表"""
        if not operations_data:
            return []

        operations = []

        if isinstance(operations_data, list):
            for item in operations_data:
                if isinstance(item, dict):
                    code = item.get("code", "")
                    name = item.get("name", "")
                    op_date = self._parse_date(item.get("date"))
                    type_str = item.get("type", "")
                    op_type = self._normalize_operation_type(type_str)
                    level = self._parse_int(item.get("level"))

                    if code:
                        operations.append(Operation(
                            code=code,
                            name=name,
                            date=op_date or date.today(),
                            type=op_type,
                            level=level
                        ))
                elif isinstance(item, str):
                    operations.append(Operation(code=item, name="", date=date.today()))

        elif isinstance(operations_data, str):
            for code in operations_data.split(","):
                code = code.strip()
                if code:
                    operations.append(Operation(code=code, name="", date=date.today()))

        return operations


class DataParser:
    """
    统一数据解析器

    根据文件扩展名自动选择合适的解析器
    """

    def __init__(self, field_mapper: Optional[FieldMapper] = None):
        self.field_mapper = field_mapper or FieldMapper()
        self.csv_parser = CSVParser(self.field_mapper)
        self.excel_parser = ExcelParser(self.field_mapper)
        self.json_parser = JSONParser(self.field_mapper)

    def parse(self, file_path: str) -> List[MedicalRecord]:
        """
        自动识别文件格式并解析

        Args:
            file_path: 文件路径

        Returns:
            病案列表

        Raises:
            ParserError: 不支持的文件格式或解析失败
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix in ['.csv']:
            return self.csv_parser.parse(file_path)
        elif suffix in ['.xlsx', '.xls']:
            return self.excel_parser.parse(file_path)
        elif suffix in ['.json']:
            return self.json_parser.parse(file_path)
        else:
            raise ParserError(f"不支持的文件格式: {suffix}。支持的格式: .csv, .xlsx, .xls, .json")

    def parse_from_string(self, content: str, format_hint: Optional[str] = None) -> List[MedicalRecord]:
        """
        从字符串内容解析

        Args:
            content: 文件内容字符串
            format_hint: 格式提示（'csv', 'json'）

        Returns:
            病案列表
        """
        if format_hint:
            format_hint = format_hint.lower()
            if format_hint == 'csv':
                return self.csv_parser.parse_from_string(content)
            elif format_hint == 'json':
                return self.json_parser.parse_from_string(content)
            else:
                raise ParserError(f"不支持的格式提示: {format_hint}")

        # 自动检测格式
        content = content.strip()
        if content.startswith('{') or content.startswith('['):
            return self.json_parser.parse_from_string(content)
        else:
            return self.csv_parser.parse_from_string(content)

    def validate_record(self, record: MedicalRecord) -> List[str]:
        """
        验证病案数据的完整性和有效性

        Args:
            record: 病案对象

        Returns:
            警告信息列表（空列表表示验证通过）
        """
        warnings = []

        # 检查必填字段
        if not record.patient_id:
            warnings.append("缺少患者ID")

        if not record.admission_date:
            warnings.append("缺少入院日期")

        if not record.discharge_date:
            warnings.append("缺少出院日期")

        # 日期逻辑检查
        if record.admission_date and record.discharge_date:
            if record.admission_date > record.discharge_date:
                warnings.append("入院日期晚于出院日期")

        # 检查主诊断
        if not record.primary_diagnosis:
            warnings.append("缺少主诊断")

        # 诊断编码格式检查（简单验证）
        for diag in record.diagnoses:
            if diag.code and not re.match(r'^[A-Z]\d{2}(\.\d)?', diag.code.upper()):
                warnings.append(f"诊断编码格式可能不规范: {diag.code}")

        # 手术日期检查
        for op in record.operations:
            if op.date:
                if record.admission_date and op.date < record.admission_date:
                    warnings.append(f"手术日期 {op.date} 早于入院日期")
                if record.discharge_date and op.date > record.discharge_date:
                    warnings.append(f"手术日期 {op.date} 晚于出院日期")

        return warnings
