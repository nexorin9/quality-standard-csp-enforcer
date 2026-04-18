"""
CSP 约束变量类模块

定义三类核心变量：
- PatientStateVar: 患者状态变量（检验值、生命体征等）
- OrderVar: 医嘱变量（药品、剂量、途径等）
- DiagnosisVar: 诊断变量（诊断编码、类型等）

支持变量域定义和比较运算。
"""

from typing import Any, List, Optional, Union
from dataclasses import dataclass, field
from enum import Enum


class VarType(Enum):
    """变量类型枚举"""
    NUMERIC = "numeric"       # 数值型（可比较大小）
    CATEGORICAL = "categorical"  # 分类型（相等/不相等比较）


class DiagnosisType(Enum):
    """诊断类型枚举"""
    PRIMARY = "primary"           # 主诊断
    COMPLICATION = "complication" # 并发症
    PAST_HISTORY = "past_history" # 既往史


@dataclass
class VariableDomain:
    """
    变量域定义

    用于定义变量的合法取值范围。
    - numeric类型: 用 (min, max) 元组定义
    - categorical类型: 用列表定义合法取值
    """
    domain_type: VarType
    # 数值型域: (min, max)
    numeric_range: Optional[tuple] = None
    # 分类型域: 合法取值列表
    categorical_values: Optional[List[Any]] = None

    def contains(self, value: Any) -> bool:
        """检查值是否在域内"""
        if self.domain_type == VarType.NUMERIC:
            if self.numeric_range is None:
                return True
            min_val, max_val = self.numeric_range
            try:
                num_val = float(value)
                return min_val <= num_val <= max_val
            except (TypeError, ValueError):
                return False
        else:  # CATEGORICAL
            if self.categorical_values is None:
                return True
            return value in self.categorical_values

    def __repr__(self) -> str:
        if self.domain_type == VarType.NUMERIC:
            return f"Domain({self.domain_type.value}, range={self.numeric_range})"
        return f"Domain({self.domain_type.value}, values={self.categorical_values})"


class PatientStateVar:
    """
    患者状态变量

    表示患者的检验结果、生命体征等状态变量。

    Attributes:
        name: 变量名称（如 "eGFR", "血钾", "血小板计数"）
        value: 变量值
        var_type: 变量类型（numeric/categorical）
        unit: 单位（可选）
        domain: 变量域定义（可选）
    """

    def __init__(
        self,
        name: str,
        value: Any,
        var_type: VarType = VarType.NUMERIC,
        unit: Optional[str] = None,
        domain: Optional[VariableDomain] = None
    ):
        self.name = name
        self.value = value
        self.var_type = var_type
        self.unit = unit
        self.domain = domain

    def get_value(self) -> Any:
        """获取变量值"""
        return self.value

    def set_value(self, value: Any) -> None:
        """设置变量值"""
        self.value = value

    def get_numeric_value(self) -> Optional[float]:
        """尝试将值转换为数值"""
        try:
            return float(self.value)
        except (TypeError, ValueError):
            return None

    def is_numeric(self) -> bool:
        """判断是否为数值型"""
        return self.var_type == VarType.NUMERIC

    def is_categorical(self) -> bool:
        """判断是否为分类型"""
        return self.var_type == VarType.CATEGORICAL

    def is_in_domain(self) -> bool:
        """检查值是否在定义的域内"""
        if self.domain is None:
            return True
        return self.domain.contains(self.value)

    def __repr__(self) -> str:
        unit_str = f" {self.unit}" if self.unit else ""
        return f"PatientStateVar({self.name}={self.value}{unit_str}, type={self.var_type.value})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PatientStateVar):
            return self.value == other.value
        if isinstance(other, (int, float, str)):
            return self.value == other
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        if isinstance(other, PatientStateVar):
            return self.value != other.value
        if isinstance(other, (int, float, str)):
            return self.value != other
        return NotImplemented

    def __ge__(self, threshold: Union[float, int]) -> bool:
        """大于等于比较（用于阈值检查如 eGFR >= 30）"""
        num_val = self.get_numeric_value()
        if num_val is None:
            return False
        return num_val >= float(threshold)

    def __le__(self, threshold: Union[float, int]) -> bool:
        """小于等于比较"""
        num_val = self.get_numeric_value()
        if num_val is None:
            return False
        return num_val <= float(threshold)

    def __gt__(self, threshold: Union[float, int]) -> bool:
        """大于比较"""
        num_val = self.get_numeric_value()
        if num_val is None:
            return False
        return num_val > float(threshold)

    def __lt__(self, threshold: Union[float, int]) -> bool:
        """小于比较"""
        num_val = self.get_numeric_value()
        if num_val is None:
            return False
        return num_val < float(threshold)

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "name": self.name,
            "value": self.value,
            "var_type": self.var_type.value,
            "unit": self.unit,
            "domain": {
                "domain_type": self.domain.domain_type.value if self.domain else None,
                "numeric_range": self.domain.numeric_range if self.domain else None,
                "categorical_values": self.domain.categorical_values if self.domain else None
            } if self.domain else None
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PatientStateVar":
        """从字典反序列化"""
        domain_data = data.get("domain")
        domain = None
        if domain_data:
            domain = VariableDomain(
                domain_type=VarType(domain_data["domain_type"]),
                numeric_range=tuple(domain_data["numeric_range"]) if domain_data.get("numeric_range") else None,
                categorical_values=domain_data.get("categorical_values")
            )
        return cls(
            name=data["name"],
            value=data["value"],
            var_type=VarType(data["var_type"]),
            unit=data.get("unit"),
            domain=domain
        )


@dataclass
class OrderVar:
    """
    医嘱变量

    表示药品医嘱的各项属性。

    Attributes:
        order_id: 医嘱ID
        drug_code: 药品编码
        drug_name: 药品名称
        dosage: 剂量
        dosage_unit: 剂量单位
        route: 给药途径
        department: 开方科室
        doctor: 开方医生
        order_time: 开方时间
    """

    order_id: str
    drug_code: str
    drug_name: str
    dosage: float
    dosage_unit: str
    route: str
    department: Optional[str] = None
    doctor: Optional[str] = None
    order_time: Optional[str] = None

    def get_drug_name(self) -> str:
        """获取药品名称"""
        return self.drug_name

    def get_dosage(self) -> float:
        """获取剂量数值"""
        return self.dosage

    def get_dosage_with_unit(self) -> str:
        """获取带单位的剂量字符串"""
        return f"{self.dosage}{self.dosage_unit}"

    def get_route(self) -> str:
        """获取给药途径"""
        return self.route

    def get_order_id(self) -> str:
        """获取医嘱ID"""
        return self.order_id

    def matches_drug(self, drug_name: str) -> bool:
        """检查药品名称是否匹配（支持模糊匹配）"""
        return drug_name in self.drug_name or self.drug_name in drug_name

    def dosage_exceeds(self, threshold: float) -> bool:
        """检查剂量是否超过阈值"""
        return self.dosage > threshold

    def dosage_within_limit(self, max_dose: float, time_window_hours: int = 24) -> bool:
        """
        检查剂量是否在限制范围内

        Args:
            max_dose: 最大允许剂量
            time_window_hours: 时间窗口（小时）

        Returns:
            bool: True 表示在限制范围内
        """
        return self.dosage <= max_dose

    def __repr__(self) -> str:
        return f"OrderVar({self.drug_name} {self.dosage}{self.dosage_unit}, route={self.route})"

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "order_id": self.order_id,
            "drug_code": self.drug_code,
            "drug_name": self.drug_name,
            "dosage": self.dosage,
            "dosage_unit": self.dosage_unit,
            "route": self.route,
            "department": self.department,
            "doctor": self.doctor,
            "order_time": self.order_time
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OrderVar":
        """从字典反序列化"""
        return cls(
            order_id=data["order_id"],
            drug_code=data["drug_code"],
            drug_name=data["drug_name"],
            dosage=float(data["dosage"]),
            dosage_unit=data["dosage_unit"],
            route=data["route"],
            department=data.get("department"),
            doctor=data.get("doctor"),
            order_time=data.get("order_time")
        )


@dataclass
class DiagnosisVar:
    """
    诊断变量

    表示患者诊断信息。

    Attributes:
        diagnosis_code: 诊断编码（如 ICD-10）
        diagnosis_name: 诊断名称
        diagnosis_type: 诊断类型（主诊/并发症/既往史）
    """

    diagnosis_code: str
    diagnosis_name: str
    diagnosis_type: DiagnosisType = DiagnosisType.PRIMARY

    def get_code(self) -> str:
        """获取诊断编码"""
        return self.diagnosis_code

    def get_name(self) -> str:
        """获取诊断名称"""
        return self.diagnosis_name

    def is_primary(self) -> bool:
        """是否主诊断"""
        return self.diagnosis_type == DiagnosisType.PRIMARY

    def is_complication(self) -> bool:
        """是否并发症"""
        return self.diagnosis_type == DiagnosisType.COMPLICATION

    def is_past_history(self) -> bool:
        """是否既往史"""
        return self.diagnosis_type == DiagnosisType.PAST_HISTORY

    def matches_code(self, code: str) -> bool:
        """检查诊断编码是否匹配"""
        return self.diagnosis_code == code

    def matches_codes(self, codes: List[str]) -> bool:
        """检查诊断编码是否在给定列表中"""
        return self.diagnosis_code in codes

    def __repr__(self) -> str:
        return f"DiagnosisVar({self.diagnosis_code}/{self.diagnosis_name}, type={self.diagnosis_type.value})"

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "diagnosis_code": self.diagnosis_code,
            "diagnosis_name": self.diagnosis_name,
            "diagnosis_type": self.diagnosis_type.value
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DiagnosisVar":
        """从字典反序列化"""
        return cls(
            diagnosis_code=data["diagnosis_code"],
            diagnosis_name=data["diagnosis_name"],
            diagnosis_type=DiagnosisType(data.get("diagnosis_type", "primary"))
        )


def create_patient_state_from_lab(lab_name: str, value: Any, unit: Optional[str] = None) -> PatientStateVar:
    """
    便捷工厂函数：从检验结果创建患者状态变量

    Args:
        lab_name: 检验项目名称
        value: 检验值
        unit: 单位（可选）

    Returns:
        PatientStateVar 实例
    """
    # 根据检验类型判断变量类型
    numeric_labs = [
        "eGFR", "血钾", "血钠", "血氯", "血糖", "血小板计数",
        "白细胞计数", "血红蛋白", "肌酐", "尿素氮", "ALT", "AST",
        "总胆红素", "白蛋白", "凝血酶原时间", "INR"
    ]

    var_type = VarType.NUMERIC
    if lab_name not in numeric_labs:
        # 尝试判断是否为数值
        try:
            float(value)
        except (TypeError, ValueError):
            var_type = VarType.CATEGORICAL

    return PatientStateVar(
        name=lab_name,
        value=value,
        var_type=var_type,
        unit=unit
    )


def create_order_from_dict(data: dict) -> OrderVar:
    """
    便捷工厂函数：从字典创建医嘱变量

    Args:
        data: 包含医嘱信息的字典

    Returns:
        OrderVar 实例
    """
    return OrderVar(
        order_id=data.get("order_id", ""),
        drug_code=data.get("drug_code", ""),
        drug_name=data.get("drug_name", ""),
        dosage=float(data.get("dosage", 0)),
        dosage_unit=data.get("dosage_unit", ""),
        route=data.get("route", ""),
        department=data.get("department"),
        doctor=data.get("doctor"),
        order_time=data.get("order_time")
    )


def create_diagnosis_from_dict(data: dict) -> DiagnosisVar:
    """
    便捷工厂函数：从字典创建诊断变量

    Args:
        data: 包含诊断信息的字典

    Returns:
        DiagnosisVar 实例
    """
    dtype = data.get("diagnosis_type", "primary")
    # 兼容大小写：PRIMARY/Primary/primary
    dtype_lower = dtype.lower() if isinstance(dtype, str) else "primary"
    return DiagnosisVar(
        diagnosis_code=data.get("diagnosis_code", ""),
        diagnosis_name=data.get("diagnosis_name", ""),
        diagnosis_type=DiagnosisType(dtype_lower)
    )
