"""
test_data_parser.py - 数据解析器单元测试
"""

import sys
from pathlib import Path
from datetime import date

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
import json
from models import (
    MedicalRecord,
    Diagnosis,
    Operation,
    DiagnosisType,
    OperationType
)
from data_parser import (
    FieldMapper,
    CSVParser,
    JSONParser,
    DataParser,
    ParserError,
    ValidationError
)


class TestFieldMapper:
    """FieldMapper 测试"""

    def test_create_field_mapper(self):
        """测试创建字段映射器"""
        mapper = FieldMapper()
        assert mapper.mapping is not None
        assert "patient_id" in mapper.mapping

    def test_default_mapping(self):
        """测试默认映射"""
        mapper = FieldMapper()
        # patient_id 的别名
        aliases = mapper.mapping["patient_id"]
        assert "patient_id" in aliases
        assert "patient_no" in aliases
        assert "病案号" in aliases

    def test_normalize_field(self):
        """测试字段名标准化"""
        mapper = FieldMapper()
        assert mapper.normalize_field("patient_id") == "patient_id"
        assert mapper.normalize_field("PatientID") == "patient_id"
        assert mapper.normalize_field("病案号") == "patient_id"
        assert mapper.normalize_field("unknown_field") is None

    def test_normalize_field_empty(self):
        """测试空字段名"""
        mapper = FieldMapper()
        assert mapper.normalize_field("") is None
        assert mapper.normalize_field(None) is None

    def test_custom_mapping(self):
        """测试自定义映射"""
        custom = {
            "patient_id": ["custom_id", "患者编号"]
        }
        mapper = FieldMapper(custom_mapping=custom)
        assert mapper.normalize_field("custom_id") == "patient_id"
        assert mapper.normalize_field("患者编号") == "patient_id"


class TestBaseParser:
    """BaseParser 测试"""

    def test_parse_date_formats(self):
        """测试日期解析格式"""
        parser = CSVParser()

        # 标准格式
        assert parser._parse_date("2024-01-15") == date(2024, 1, 15)
        assert parser._parse_date("2024/01/15") == date(2024, 1, 15)
        assert parser._parse_date("20240115") == date(2024, 1, 15)

        # 中文格式
        assert parser._parse_date("2024年01月15日") == date(2024, 1, 15)

        # 其他格式
        assert parser._parse_date("15/01/2024") == date(2024, 1, 15)

    def test_parse_date_invalid(self):
        """测试无效日期"""
        parser = CSVParser()
        assert parser._parse_date("invalid") is None
        assert parser._parse_date("") is None
        assert parser._parse_date(None) is None

    def test_parse_date_datetime_object(self):
        """测试 datetime 对象解析"""
        from datetime import datetime
        parser = CSVParser()
        dt = datetime(2024, 1, 15, 10, 30)
        result = parser._parse_date(dt)
        assert result == date(2024, 1, 15)

    def test_parse_int(self):
        """测试整数解析"""
        parser = CSVParser()
        assert parser._parse_int("123") == 123
        assert parser._parse_int(123) == 123
        assert parser._parse_int("123.45") == 123
        assert parser._parse_int("") is None
        assert parser._parse_int(None) is None

    def test_parse_float(self):
        """测试浮点数解析"""
        parser = CSVParser()
        assert parser._parse_float("123.45") == 123.45
        assert parser._parse_float(123.45) == 123.45
        assert parser._parse_float("") is None
        assert parser._parse_float(None) is None

    def test_normalize_diagnosis_type(self):
        """测试诊断类型标准化"""
        parser = CSVParser()
        assert parser._normalize_diagnosis_type("主诊") == DiagnosisType.PRIMARY
        assert parser._normalize_diagnosis_type("primary") == DiagnosisType.PRIMARY
        assert parser._normalize_diagnosis_type("1") == DiagnosisType.PRIMARY
        assert parser._normalize_diagnosis_type("true") == DiagnosisType.PRIMARY
        assert parser._normalize_diagnosis_type("附诊") == DiagnosisType.SECONDARY
        assert parser._normalize_diagnosis_type("") == DiagnosisType.SECONDARY

    def test_normalize_operation_type(self):
        """测试手术类型标准化"""
        parser = CSVParser()
        assert parser._normalize_operation_type("手术") == OperationType.SURGERY
        assert parser._normalize_operation_type("surgery") == OperationType.SURGERY
        assert parser._normalize_operation_type("操作") == OperationType.PROCEDURE
        assert parser._normalize_operation_type("麻醉") == OperationType.ANESTHESIA


class TestCSVParser:
    """CSVParser 测试"""

    def test_parse_simple_csv(self, tmp_path):
        """测试解析简单 CSV"""
        csv_content = """patient_id,admission_date,discharge_date,gender,age
MR001,2024-01-01,2024-01-10,男,65
MR002,2024-01-02,2024-01-12,女,50"""

        file_path = tmp_path / "test.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        parser = CSVParser()
        records = parser.parse(str(file_path))

        assert len(records) == 2
        assert records[0].patient_id == "MR001"
        assert records[0].gender == "男"
        assert records[0].age == 65

    def test_parse_csv_with_diagnoses(self, tmp_path):
        """测试解析带诊断的 CSV"""
        csv_content = """patient_id,admission_date,discharge_date,diagnosis_code,diagnosis_name,diagnosis_type
MR001,2024-01-01,2024-01-10,J18.9,肺炎,主诊
MR001,2024-01-01,2024-01-10,I10,高血压,附诊"""

        file_path = tmp_path / "test.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        parser = CSVParser()
        records = parser.parse(str(file_path))

        assert len(records) == 2
        assert records[0].diagnoses[0].code == "J18.9"
        assert records[0].diagnoses[0].type == DiagnosisType.PRIMARY

    def test_parse_csv_missing_required_field(self, tmp_path):
        """测试解析缺少必需字段的 CSV"""
        csv_content = """patient_id,admission_date
MR001,2024-01-01"""

        file_path = tmp_path / "test.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        parser = CSVParser()
        with pytest.raises(ParserError) as exc_info:
            parser.parse(str(file_path))
        assert "缺少必需字段" in str(exc_info.value)

    def test_parse_csv_from_string(self):
        """测试从字符串解析 CSV"""
        csv_content = """patient_id,admission_date,discharge_date
MR001,2024-01-01,2024-01-10"""

        parser = CSVParser()
        records = parser.parse_from_string(csv_content)

        assert len(records) == 1
        assert records[0].patient_id == "MR001"

    def test_parse_csv_file_not_found(self):
        """测试文件不存在"""
        parser = CSVParser()
        with pytest.raises(ParserError) as exc_info:
            parser.parse("nonexistent.csv")
        assert "文件不存在" in str(exc_info.value)

    def test_parse_csv_chinese_header(self, tmp_path):
        """测试中文表头解析"""
        csv_content = """病案号,入院日期,出院日期,性别,年龄
MR001,2024-01-01,2024-01-10,男,65"""

        file_path = tmp_path / "test.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        parser = CSVParser()
        records = parser.parse(str(file_path))

        assert len(records) == 1
        assert records[0].patient_id == "MR001"
        assert records[0].gender == "男"


class TestJSONParser:
    """JSONParser 测试"""

    def test_parse_json_list(self, tmp_path):
        """测试解析 JSON 数组"""
        json_content = [
            {
                "patient_id": "MR001",
                "admission_date": "2024-01-01",
                "discharge_date": "2024-01-10",
                "gender": "男",
                "age": 65,
                "diagnoses": [
                    {"code": "J18.9", "name": "肺炎", "type": "主诊"}
                ],
                "operations": []
            }
        ]

        file_path = tmp_path / "test.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(json_content, f, ensure_ascii=False)

        parser = JSONParser()
        records = parser.parse(str(file_path))

        assert len(records) == 1
        assert records[0].patient_id == "MR001"
        assert len(records[0].diagnoses) == 1

    def test_parse_json_single_object(self, tmp_path):
        """测试解析单个 JSON 对象"""
        json_content = {
            "patient_id": "MR001",
            "admission_date": "2024-01-01",
            "discharge_date": "2024-01-10",
            "gender": "男",
            "diagnoses": [],
            "operations": []
        }

        file_path = tmp_path / "test.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(json_content, f, ensure_ascii=False)

        parser = JSONParser()
        records = parser.parse(str(file_path))

        assert len(records) == 1
        assert records[0].patient_id == "MR001"

    def test_parse_json_string(self):
        """测试从字符串解析 JSON"""
        json_str = '''{
            "patient_id": "MR001",
            "admission_date": "2024-01-01",
            "discharge_date": "2024-01-10",
            "diagnoses": [],
            "operations": []
        }'''

        parser = JSONParser()
        records = parser.parse_from_string(json_str)

        assert len(records) == 1
        assert records[0].patient_id == "MR001"

    def test_parse_json_with_operations(self, tmp_path):
        """测试解析带手术的 JSON"""
        json_content = {
            "patient_id": "MR001",
            "admission_date": "2024-01-01",
            "discharge_date": "2024-01-10",
            "diagnoses": [
                {"code": "J18.9", "name": "肺炎", "type": "主诊"}
            ],
            "operations": [
                {"code": "31.1", "name": "支气管镜", "date": "2024-01-05", "type": "操作"}
            ]
        }

        file_path = tmp_path / "test.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(json_content, f, ensure_ascii=False)

        parser = JSONParser()
        records = parser.parse(str(file_path))

        assert len(records[0].operations) == 1
        assert records[0].operations[0].code == "31.1"

    def test_parse_json_invalid(self, tmp_path):
        """测试解析无效 JSON"""
        file_path = tmp_path / "test.json"
        file_path.write_text("invalid json", encoding="utf-8")

        parser = JSONParser()
        with pytest.raises(ParserError) as exc_info:
            parser.parse(str(file_path))
        assert "JSON" in str(exc_info.value)


class TestDataParser:
    """DataParser 测试"""

    def test_parse_csv_auto_detection(self, tmp_path):
        """测试自动识别 CSV 格式"""
        csv_content = """patient_id,admission_date,discharge_date
MR001,2024-01-01,2024-01-10"""

        file_path = tmp_path / "test.csv"
        file_path.write_text(csv_content, encoding="utf-8")

        parser = DataParser()
        records = parser.parse(str(file_path))

        assert len(records) == 1

    def test_parse_json_auto_detection(self, tmp_path):
        """测试自动识别 JSON 格式"""
        json_content = [
            {
                "patient_id": "MR001",
                "admission_date": "2024-01-01",
                "discharge_date": "2024-01-10",
                "diagnoses": [],
                "operations": []
            }
        ]

        file_path = tmp_path / "test.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(json_content, f)

        parser = DataParser()
        records = parser.parse(str(file_path))

        assert len(records) == 1

    def test_parse_from_string_csv_hint(self):
        """测试带格式提示的字符串解析"""
        csv_str = """patient_id,admission_date,discharge_date
MR001,2024-01-01,2024-01-10"""

        parser = DataParser()
        records = parser.parse_from_string(csv_str, format_hint="csv")

        assert len(records) == 1

    def test_parse_from_string_json_hint(self):
        """测试带格式提示的 JSON 解析"""
        json_str = '''[{"patient_id": "MR001", "admission_date": "2024-01-01", "discharge_date": "2024-01-10", "diagnoses": [], "operations": []}]'''

        parser = DataParser()
        records = parser.parse_from_string(json_str, format_hint="json")

        assert len(records) == 1

    def test_parse_unsupported_format(self, tmp_path):
        """测试不支持的格式"""
        file_path = tmp_path / "test.txt"
        file_path.write_text("some content", encoding="utf-8")

        parser = DataParser()
        with pytest.raises(ParserError) as exc_info:
            parser.parse(str(file_path))
        assert "不支持" in str(exc_info.value)

    def test_validate_record_valid(self):
        """测试验证有效病案"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
        )

        parser = DataParser()
        warnings = parser.validate_record(mr)

        assert len(warnings) == 0

    def test_validate_record_missing_patient_id(self):
        """测试验证缺少患者 ID"""
        mr = MedicalRecord(
            patient_id="",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )

        parser = DataParser()
        warnings = parser.validate_record(mr)

        assert "缺少患者ID" in warnings

    def test_validate_record_invalid_date_range(self):
        """测试验证无效日期范围"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 10),
            discharge_date=date(2024, 1, 1)
        )

        parser = DataParser()
        warnings = parser.validate_record(mr)

        assert "入院日期晚于出院日期" in warnings

    def test_validate_record_missing_primary_diagnosis(self):
        """测试验证缺少主诊断"""
        mr = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 10)
        )

        parser = DataParser()
        warnings = parser.validate_record(mr)

        assert "缺少主诊断" in warnings


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
