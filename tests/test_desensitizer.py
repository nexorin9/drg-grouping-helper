"""
DRG 分组辅助核查工具 - 脱敏处理器测试
"""

import sys
from pathlib import Path
from datetime import date

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))

import pytest
from desensitizer import (
    Desensitizer,
    DesensitizationConfig,
    NameDesensitizer,
    IDCardDesensitizer,
    PhoneDesensitizer,
    AddressDesensitizer,
    DesensitizationError
)
from models import MedicalRecord, Diagnosis, Operation, DiagnosisType


class TestNameDesensitizer:
    """姓名脱敏器测试"""

    def test_desensitize_simple_name(self):
        """测试单字符姓名"""
        assert NameDesensitizer.desensitize("张") == "张"
        assert NameDesensitizer.desensitize("李") == "李"

    def test_desensitize_two_char_name(self):
        """测试两字符姓名"""
        assert NameDesensitizer.desensitize("张三") == "张*"
        assert NameDesensitizer.desensitize("李四") == "李*"

    def test_desensitize_three_char_name(self):
        """测试三字符姓名"""
        # 保留姓氏，其余用*替代，保持原长度
        assert NameDesensitizer.desensitize("张三丰") == "张**"
        assert NameDesensitizer.desensitize("王美玲") == "王**"

    def test_desensitize_compound_surname(self):
        """测试复姓"""
        assert NameDesensitizer.desensitize("欧阳锋") == "欧阳*"
        assert NameDesensitizer.desensitize("司马光") == "司马*"
        assert NameDesensitizer.desensitize("诸葛亮") == "诸葛*"

    def test_desensitize_empty(self):
        """测试空值"""
        assert NameDesensitizer.desensitize(None) is None
        assert NameDesensitizer.desensitize("") == ""


class TestIDCardDesensitizer:
    """身份证号脱敏器测试"""

    def test_desensitize_standard_id_card(self):
        """测试标准18位身份证"""
        id_card = "110101199001011234"
        result = IDCardDesensitizer.desensitize(id_card)
        assert result == "110***********1234"
        assert len(result) == 18

    def test_desensitize_short_id_card(self):
        """测试非标准长度身份证"""
        # 非标准18位时，保留前3后4，中间用*替代
        id_card = "11010119900101"  # 14位
        result = IDCardDesensitizer.desensitize(id_card)
        assert result == "110*******0101"  # 保留前3后4 = 3+7+4 = 14

    def test_desensitize_empty(self):
        """测试空值"""
        assert IDCardDesensitizer.desensitize(None) is None
        assert IDCardDesensitizer.desensitize("") == ""

    def test_validate_valid_id_card(self):
        """测试有效身份证验证"""
        assert IDCardDesensitizer.validate("110101199001011234") is True

    def test_validate_invalid_id_card(self):
        """测试无效身份证验证"""
        assert IDCardDesensitizer.validate("12345") is False
        assert IDCardDesensitizer.validate("") is False
        assert IDCardDesensitizer.validate("11010119900101123X") is True  # 尾号X也有效


class TestPhoneDesensitizer:
    """手机号脱敏器测试"""

    def test_desensitize_standard_phone(self):
        """测试标准11位手机号"""
        phone = "13812345678"
        result = PhoneDesensitizer.desensitize(phone)
        assert result == "138****5678"
        assert len(result) == 11

    def test_desensitize_phone_with_prefix(self):
        """测试带前缀的手机号"""
        # +86前缀应被移除，保留国内手机号部分
        phone = "+8613912345678"
        result = PhoneDesensitizer.desensitize(phone)
        assert result == "139****5678"  # 移除+86后是13912345678

    def test_desensitize_phone_with_spaces(self):
        """测试带空格的手机号"""
        phone = "138 1234 5678"
        result = PhoneDesensitizer.desensitize(phone)
        assert result == "138****5678"

    def test_desensitize_empty(self):
        """测试空值"""
        assert PhoneDesensitizer.desensitize(None) is None
        assert PhoneDesensitizer.desensitize("") == ""

    def test_validate_valid_phone(self):
        """测试有效手机号验证"""
        assert PhoneDesensitizer.validate("13812345678") is True
        assert PhoneDesensitizer.validate("+8613812345678") is True

    def test_validate_invalid_phone(self):
        """测试无效手机号验证"""
        assert PhoneDesensitizer.validate("12345") is False
        assert PhoneDesensitizer.validate("138123456789") is False
        assert PhoneDesensitizer.validate("23812345678") is False  # 不以1开头


class TestAddressDesensitizer:
    """地址脱敏器测试"""

    def test_desensitize_full_address(self):
        """测试完整地址"""
        address = "北京市朝阳区某某街道123号"
        result = AddressDesensitizer.desensitize(address)
        assert result == "北京市朝阳区***"

    def test_desensitize_short_address(self):
        """测试短地址"""
        address = "北京市朝阳区"
        result = AddressDesensitizer.desensitize(address)
        assert result == "北京市朝阳区"

    def test_desensitize_detailed_address(self):
        """测试按长度脱敏"""
        # 按字符长度脱敏，保留前keep_length个字符
        address = "北京市朝阳区某某街道123号"
        result = AddressDesensitizer.desensitize_detailed(address, keep_length=10)
        # 前10个字符是"北京市朝阳区某某街道"，然后加'***'
        assert result == "北京市朝阳区某某街道***"

    def test_desensitize_empty(self):
        """测试空值"""
        assert AddressDesensitizer.desensitize(None) is None
        assert AddressDesensitizer.desensitize("") == ""


class TestDesensitizationConfig:
    """脱敏配置测试"""

    def test_default_config(self):
        """测试默认配置"""
        config = DesensitizationConfig()
        assert config.enabled is False
        assert config.name_enabled is True
        assert config.id_card_enabled is True
        assert config.phone_enabled is True
        assert config.address_enabled is True

    def test_config_from_dict(self):
        """测试从字典创建配置"""
        data = {
            "desensitization": {
                "enabled": True,
                "rules": {
                    "name": True,
                    "id_card": False,
                    "phone": True,
                    "address": False
                }
            }
        }
        config = DesensitizationConfig.from_dict(data)
        assert config.enabled is True
        assert config.name_enabled is True
        assert config.id_card_enabled is False
        assert config.phone_enabled is True
        assert config.address_enabled is False


class TestDesensitizer:
    """统一脱敏处理器测试"""

    def test_desensitize_disabled(self):
        """测试禁用脱敏"""
        config = DesensitizationConfig(enabled=False)
        desensitizer = Desensitizer(config)

        record = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 5),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[Operation(code="31.1", name="气管切开", date=date(2024, 1, 2))]
        )

        result = desensitizer.desensitize_record(record)
        assert result.patient_id == "MR001"

    def test_desensitize_enabled(self):
        """测试启用脱敏"""
        config = DesensitizationConfig(enabled=True)
        desensitizer = Desensitizer(config)

        record = MedicalRecord(
            patient_id="MR001",
            admission_date=date(2024, 1, 1),
            discharge_date=date(2024, 1, 5),
            diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)],
            operations=[Operation(code="31.1", name="气管切开", date=date(2024, 1, 2))]
        )

        result = desensitizer.desensitize_record(record)
        assert result.patient_id == "MR001"
        assert result.admission_date == date(2024, 1, 1)

    def test_desensitize_dict(self):
        """测试字典脱敏"""
        config = DesensitizationConfig(enabled=True)
        desensitizer = Desensitizer(config)

        data = {
            "name": "张三",
            "id_card": "110101199001011234",
            "phone": "13812345678",
            "address": "北京市朝阳区某某街道123号"
        }

        result = desensitizer.desensitize_dict(data)
        assert result["name"] == "张*"
        assert result["id_card"] == "110***********1234"
        assert result["phone"] == "138****5678"
        assert result["address"] == "北京市朝阳区***"

    def test_desensitize_records_batch(self):
        """测试批量脱敏"""
        config = DesensitizationConfig(enabled=True)
        desensitizer = Desensitizer(config)

        records = [
            MedicalRecord(
                patient_id=f"MR00{i}",
                admission_date=date(2024, 1, i),
                discharge_date=date(2024, 1, i + 5),
                diagnoses=[Diagnosis(code="J18.9", name="肺炎", type=DiagnosisType.PRIMARY)]
            )
            for i in range(1, 4)
        ]

        results = desensitizer.desensitize_records(records)
        assert len(results) == 3
        for result in results:
            assert result.patient_id.startswith("MR00")

    def test_is_enabled(self):
        """测试启用状态检查"""
        config_disabled = DesensitizationConfig(enabled=False)
        desensitizer_disabled = Desensitizer(config_disabled)
        assert desensitizer_disabled.is_enabled() is False

        config_enabled = DesensitizationConfig(enabled=True)
        desensitizer_enabled = Desensitizer(config_enabled)
        assert desensitizer_enabled.is_enabled() is True


class TestDesensitizeCSVRow:
    """CSV行脱敏测试"""

    def test_desensitize_csv_row(self):
        """测试CSV行脱敏"""
        config = DesensitizationConfig(enabled=True)
        desensitizer = Desensitizer(config)

        row = {
            "patient_id": "MR001",
            "name": "张三",
            "id_card": "110101199001011234",
            "phone": "13812345678",
            "address": "北京市朝阳区某某街道123号"
        }

        sensitive_fields = {
            "name": "name",
            "id_card": "id_card",
            "phone": "phone",
            "address": "address"
        }

        result = desensitizer.desensitize_csv_row(row, sensitive_fields)

        assert result["patient_id"] == "MR001"
        assert result["name"] == "张*"
        assert result["id_card"] == "110***********1234"
        assert result["phone"] == "138****5678"
        assert result["address"] == "北京市朝阳区***"

    def test_desensitize_csv_row_disabled(self):
        """测试禁用时CSV行脱敏"""
        config = DesensitizationConfig(enabled=False)
        desensitizer = Desensitizer(config)

        row = {
            "name": "张三",
            "id_card": "110101199001011234"
        }

        result = desensitizer.desensitize_csv_row(row)
        assert result["name"] == "张三"
        assert result["id_card"] == "110101199001011234"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])