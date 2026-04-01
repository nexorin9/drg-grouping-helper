"""
DRG 分组辅助核查工具 - 数据脱敏处理器

对导入的病案数据进行自动脱敏处理，保护患者隐私
"""

import re
import yaml
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

from models import MedicalRecord, Diagnosis, Operation


class DesensitizationError(Exception):
    """脱敏处理错误异常"""
    pass


@dataclass
class DesensitizationConfig:
    """
    脱敏配置模型

    Attributes:
        enabled: 是否启用脱敏
        name_enabled: 姓名脱敏
        id_card_enabled: 身份证号脱敏
        phone_enabled: 手机号脱敏
        address_enabled: 地址脱敏
    """
    enabled: bool = False
    name_enabled: bool = True
    id_card_enabled: bool = True
    phone_enabled: bool = True
    address_enabled: bool = True

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DesensitizationConfig":
        """从字典创建配置"""
        desensitization = data.get("desensitization", {})
        rules = desensitization.get("rules", {})
        return cls(
            enabled=desensitization.get("enabled", False),
            name_enabled=rules.get("name", True),
            id_card_enabled=rules.get("id_card", True),
            phone_enabled=rules.get("phone", True),
            address_enabled=rules.get("address", True)
        )

    @classmethod
    def from_yaml(cls, yaml_path: str) -> "DesensitizationConfig":
        """从 YAML 文件加载配置"""
        path = Path(yaml_path)
        if not path.exists():
            return cls()
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
            return cls.from_dict(data)
        except Exception as e:
            raise DesensitizationError(f"加载脱敏配置文件失败: {e}")


class NameDesensitizer:
    """
    姓名脱敏器

    保留姓氏，其余用 * 替代
    例如：张三 -> 张*
         欧阳锋 -> 欧**
    """

    @staticmethod
    def desensitize(name: Optional[str]) -> Optional[str]:
        """
        脱敏姓名

        Args:
            name: 原始姓名

        Returns:
            脱敏后的姓名
        """
        if not name:
            return name

        name = str(name).strip()

        # 如果姓名长度小于等于1位，直接返回
        if len(name) <= 1:
            return name

        # 如果是复姓（欧阳、司马、诸葛等），保留前两位
        compound_surnames = ["欧阳", "司马", "诸葛", "上官", "慕容", "令狐", "公孙", "夏侯", "尉迟", "呼延", "赫连", "澹台", "百里", "东郭", "微生", "漆雕", "公羊", "叔孙", "仲孙", "黄河", "端木", "巫马", "公西", "颛孙", "宗政", "濮阳", "保存", "亓官", "单于", "夹谷", "宰父", "谷利", "脱脱", "爱新觉罗"]
        for compound in compound_surnames:
            if name.startswith(compound):
                # 复姓保留前两位，后面全部脱敏
                return compound + "*" * (len(name) - len(compound))

        # 普通姓氏，保留第一个字符
        return name[0] + "*" * (len(name) - 1)


class IDCardDesensitizer:
    """
    身份证号脱敏器

    保留前三位和后四位
    例如：110101199001011234 -> 110***********1234
    """

    # 身份证号长度
    ID_CARD_LENGTH = 18

    @staticmethod
    def desensitize(id_card: Optional[str]) -> Optional[str]:
        """
        脱敏身份证号

        Args:
            id_card: 原始身份证号

        Returns:
            脱敏后的身份证号
        """
        if not id_card:
            return id_card

        id_card = str(id_card).strip()

        # 移除可能存在的空格或分隔符
        id_card = re.sub(r'[\s\-]', '', id_card)

        # 验证身份证号长度
        if len(id_card) != IDCardDesensitizer.ID_CARD_LENGTH:
            # 如果不是标准18位，尝试简单脱敏（保留前三位和后四位）
            if len(id_card) >= 7:
                return id_card[:3] + "*" * (len(id_card) - 7) + id_card[-4:]
            return "*" * len(id_card)

        # 标准18位身份证：保留前三位和后四位
        return id_card[:3] + "*" * 11 + id_card[-4:]

    @staticmethod
    def validate(id_card: str) -> bool:
        """
        验证身份证号格式是否有效

        Args:
            id_card: 身份证号

        Returns:
            是否有效
        """
        if not id_card:
            return False

        id_card = str(id_card).strip()
        id_card = re.sub(r'[\s\-]', '', id_card)

        # 验证长度
        if len(id_card) != 18:
            return False

        # 验证格式：17位数字 + 最后一位可以是数字或X/x
        if not re.match(r'^\d{17}[\dXx]$', id_card):
            return False

        return True


class PhoneDesensitizer:
    """
    手机号脱敏器

    保留前三位和后四位
    例如：13812345678 -> 138****5678
    """

    # 手机号长度
    PHONE_LENGTH = 11

    @staticmethod
    def desensitize(phone: Optional[str]) -> Optional[str]:
        """
        脱敏手机号

        Args:
            phone: 原始手机号

        Returns:
            脱敏后的手机号
        """
        if not phone:
            return phone

        phone = str(phone).strip()

        # 先移除+86国家码前缀
        phone = re.sub(r'^\+86', '', phone)

        # 移除空格和分隔符
        phone = re.sub(r'[\s\-]', '', phone)

        # 验证手机号长度
        if len(phone) != PhoneDesensitizer.PHONE_LENGTH:
            # 如果不是标准11位，尝试简单脱敏
            if len(phone) >= 7:
                return phone[:3] + "*" * (len(phone) - 7) + phone[-4:]
            return "*" * len(phone)

        # 标准11位手机号：保留前三位和后四位
        return phone[:3] + "*" * 4 + phone[-4:]

    @staticmethod
    def validate(phone: str) -> bool:
        """
        验证手机号格式是否有效

        Args:
            phone: 手机号

        Returns:
            是否有效
        """
        if not phone:
            return False

        phone = str(phone).strip()

        # 先移除+86国家码前缀
        phone = re.sub(r'^\+86', '', phone)

        # 移除空格和分隔符
        phone = re.sub(r'[\s\-]', '', phone)

        # 验证长度
        if len(phone) != 11:
            return False

        # 验证格式：必须以1开头
        if not re.match(r'^1\d{10}$', phone):
            return False

        return True


class AddressDesensitizer:
    """
    地址脱敏器

    保留省市区
    例如：北京市朝阳区某某街道123号 -> 北京市朝阳区***
    """

    # 一级行政区划标识（省、市、自治区、盟、旗）
    LEVEL1_MARKERS = ['省', '市', '自治区', '盟', '旗']
    # 二级行政区划标识（区、县、旗、县级市、市辖区、城区）
    LEVEL2_MARKERS = ['区', '县', '旗', '县级市', '市辖区', '城区', '自治县']

    @staticmethod
    def desensitize(address: Optional[str]) -> Optional[str]:
        """
        脱敏地址

        保留省市区（直辖市保留市辖区）
        例如：北京市朝阳区某某街道123号 -> 北京市朝阳区***

        Args:
            address: 原始地址

        Returns:
            脱敏后的地址
        """
        if not address:
            return address

        address = str(address).strip()

        # 尝试找到一级区划边界（省/市/自治区/盟/旗）
        level1_end = -1
        for marker in AddressDesensitizer.LEVEL1_MARKERS:
            idx = address.find(marker)
            if idx > level1_end:
                level1_end = idx

        # 如果找到一级区划，尝试找二级区划
        result_end = -1
        if level1_end >= 0:
            # 二级区划标记，从一级区划之后开始查找
            search_start = level1_end + 1
            for marker in AddressDesensitizer.LEVEL2_MARKERS:
                idx = address.find(marker, search_start)
                if idx > result_end:
                    result_end = idx

            # 如果找到二级区划，结果到二级区划之后
            if result_end >= 0:
                result_end = result_end + 1
            else:
                # 没有二级区划，但有一级区划，到一级区划之后
                result_end = level1_end + 1
        else:
            # 没有找到标准区划，尝试用空格或逗号分割
            parts = re.split(r'[\s,，]', address)
            if len(parts) >= 3:
                # 保留前两个完整部分
                result_end = len(parts[0]) + len(parts[1])
                for i in range(2, len(parts)):
                    if result_end <= 15:  # 尽量保留到15个字符左右
                        result_end += len(parts[i])
                    else:
                        break
            else:
                result_end = len(address)

        if result_end <= 0 or result_end >= len(address):
            return address[:12] + '***' if len(address) > 12 else address

        return address[:result_end] + '***'

    @staticmethod
    def desensitize_detailed(address: Optional[str], keep_length: int = 15) -> Optional[str]:
        """
        详细地址脱敏（按字符长度保留）

        Args:
            address: 原始地址
            keep_length: 保留的字符长度

        Returns:
            脱敏后的地址
        """
        if not address:
            return address

        address = str(address).strip()

        if len(address) <= keep_length:
            return address

        return address[:keep_length] + '***'


class Desensitizer:
    """
    统一脱敏处理器

    整合所有脱敏功能，提供一键脱敏能力
    """

    def __init__(self, config: Optional[DesensitizationConfig] = None):
        """
        初始化脱敏处理器

        Args:
            config: 脱敏配置，如果为None则使用默认配置
        """
        self.config = config or DesensitizationConfig()
        self.name_desensitizer = NameDesensitizer()
        self.id_card_desensitizer = IDCardDesensitizer()
        self.phone_desensitizer = PhoneDesensitizer()
        self.address_desensitizer = AddressDesensitizer()

    @classmethod
    def from_config(cls, config_path: str = "config.yaml") -> "Desensitizer":
        """
        从配置文件创建脱敏处理器

        Args:
            config_path: 配置文件路径

        Returns:
            Desensitizer 实例
        """
        config = DesensitizationConfig.from_yaml(config_path)
        return cls(config)

    def is_enabled(self) -> bool:
        """检查脱敏功能是否启用"""
        return self.config.enabled

    def desensitize_record(self, record: MedicalRecord) -> MedicalRecord:
        """
        脱敏单条病案记录

        Args:
            record: 原始病案记录

        Returns:
            脱敏后的病案记录
        """
        if not self.is_enabled():
            return record

        # 创建脱敏后的诊断列表
        desensitized_diagnoses = []
        for diag in record.diagnoses:
            # 诊断名称可能包含患者信息，脱敏后保留编码
            desensitized_diag = Diagnosis(
                code=diag.code,
                name=diag.name,  # 诊断名称通常不需要脱敏
                type=diag.type,
                description=diag.description
            )
            desensitized_diagnoses.append(desensitized_diag)

        # 创建脱敏后的手术列表
        desensitized_operations = []
        for op in record.operations:
            # 手术名称通常不需要脱敏
            desensitized_op = Operation(
                code=op.code,
                name=op.name,
                date=op.date,
                type=op.type,
                level=op.level
            )
            desensitized_operations.append(desensitized_op)

        # 构建脱敏后的病案
        # patient_id 本身是病案号，通常不需要脱敏
        # 但如果有其他标识符字段需要脱敏，可以在这里扩展
        return MedicalRecord(
            patient_id=record.patient_id,
            admission_date=record.admission_date,
            discharge_date=record.discharge_date,
            diagnoses=desensitized_diagnoses,
            operations=desensitized_operations,
            gender=record.gender,
            age=record.age,
            department=record.department,
            discharge_way=record.discharge_way,
            total_cost=record.total_cost
        )

    def desensitize_records(self, records: List[MedicalRecord]) -> List[MedicalRecord]:
        """
        批量脱敏病案记录

        Args:
            records: 原始病案列表

        Returns:
            脱敏后的病案列表
        """
        return [self.desensitize_record(record) for record in records]

    def desensitize_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        脱敏字典数据

        支持对包含敏感信息的字典进行脱敏

        Args:
            data: 原始字典数据

        Returns:
            脱敏后的字典
        """
        if not self.is_enabled():
            return data

        result = data.copy()

        # 脱敏姓名（如果存在）
        if "name" in result and self.config.name_enabled:
            result["name"] = self.name_desensitizer.desensitize(result["name"])

        # 脱敏身份证号
        if "id_card" in result and self.config.id_card_enabled:
            result["id_card"] = self.id_card_desensitizer.desensitize(result["id_card"])
        if "id_number" in result and self.config.id_card_enabled:
            result["id_number"] = self.id_card_desensitizer.desensitize(result["id_number"])
        if "identity_card" in result and self.config.id_card_enabled:
            result["identity_card"] = self.id_card_desensitizer.desensitize(result["identity_card"])

        # 脱敏手机号
        if "phone" in result and self.config.phone_enabled:
            result["phone"] = self.phone_desensitizer.desensitize(result["phone"])
        if "mobile" in result and self.config.phone_enabled:
            result["mobile"] = self.phone_desensitizer.desensitize(result["mobile"])
        if "telephone" in result and self.config.phone_enabled:
            result["telephone"] = self.phone_desensitizer.desensitize(result["telephone"])

        # 脱敏地址
        if "address" in result and self.config.address_enabled:
            result["address"] = self.address_desensitizer.desensitize(result["address"])
        if "home_address" in result and self.config.address_enabled:
            result["home_address"] = self.address_desensitizer.desensitize(result["home_address"])

        # 递归处理嵌套字典
        for key, value in result.items():
            if isinstance(value, dict) and key not in ["diagnoses", "operations"]:
                result[key] = self.desensitize_dict(value)

        # 处理诊断列表中的敏感字段
        if "diagnoses" in result and isinstance(result["diagnoses"], list):
            for i, diag in enumerate(result["diagnoses"]):
                if isinstance(diag, dict):
                    result["diagnoses"][i] = self.desensitize_dict(diag)

        # 处理手术列表中的敏感字段
        if "operations" in result and isinstance(result["operations"], list):
            for i, op in enumerate(result["operations"]):
                if isinstance(op, dict):
                    result["operations"][i] = self.desensitize_dict(op)

        return result

    def desensitize_csv_row(self, row: Dict[str, str], sensitive_fields: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """
        脱敏 CSV 行数据

        Args:
            row: CSV 行数据（字段名 -> 值）
            sensitive_fields: 敏感字段配置，格式为 {字段名: 类型}，类型包括 name/id_card/phone/address

        Returns:
            脱敏后的行数据
        """
        if not self.is_enabled():
            return row

        if sensitive_fields is None:
            # 默认敏感字段配置
            sensitive_fields = {
                "name": "name",
                "patient_name": "name",
                "id_card": "id_card",
                "identity_card": "id_card",
                "phone": "phone",
                "mobile": "phone",
                "address": "address",
                "home_address": "address"
            }

        result = row.copy()

        for field_name, field_type in sensitive_fields.items():
            if field_name in result and result[field_name]:
                if field_type == "name" and self.config.name_enabled:
                    result[field_name] = self.name_desensitizer.desensitize(result[field_name])
                elif field_type in ("id_card", "identity_card") and self.config.id_card_enabled:
                    result[field_name] = self.id_card_desensitizer.desensitize(result[field_name])
                elif field_type in ("phone", "mobile", "telephone") and self.config.phone_enabled:
                    result[field_name] = self.phone_desensitizer.desensitize(result[field_name])
                elif field_type in ("address", "home_address") and self.config.address_enabled:
                    result[field_name] = self.address_desensitizer.desensitize(result[field_name])

        return result


# 便捷函数
def create_desensitizer(config_path: str = "config.yaml") -> Desensitizer:
    """
    创建脱敏处理器

    Args:
        config_path: 配置文件路径

    Returns:
        Desensitizer 实例
    """
    return Desensitizer.from_config(config_path)


def desensitize_record(record: MedicalRecord, config_path: str = "config.yaml") -> MedicalRecord:
    """
    便捷函数：脱敏单条病案记录

    Args:
        record: 原始病案记录
        config_path: 配置文件路径

    Returns:
        脱敏后的病案记录
    """
    desensitizer = create_desensitizer(config_path)
    return desensitizer.desensitize_record(record)


def desensitize_records(records: List[MedicalRecord], config_path: str = "config.yaml") -> List[MedicalRecord]:
    """
    便捷函数：批量脱敏病案记录

    Args:
        records: 原始病案列表
        config_path: 配置文件路径

    Returns:
        脱敏后的病案列表
    """
    desensitizer = create_desensitizer(config_path)
    return desensitizer.desensitize_records(records)