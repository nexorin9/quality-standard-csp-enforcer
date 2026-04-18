"""
CSP 约束类型类模块

定义三类核心约束：
- MedicationContraindicationConstraint: 用药禁忌约束
- DosageLimitConstraint: 剂量上限约束
- LabValueConflictConstraint: 检验值冲突约束

每个约束类实现 apply() 方法评估是否违反约束，
以及 to_dict() 和 from_dict() 序列化方法。
"""

from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

from .variables import (
    PatientStateVar, OrderVar, DiagnosisVar,
    VarType, DiagnosisType
)


class ConstraintType(Enum):
    """约束类型枚举"""
    MEDICATION_CONTRAINDICATION = "medication_contraindication"  # 用药禁忌
    DOSAGE_LIMIT = "dosage_limit"  # 剂量上限
    LAB_VALUE_CONFLICT = "lab_value_conflict"  # 检验值冲突
    TIME_WINDOW = "time_window"  # 时间窗约束


class Severity(Enum):
    """严重程度枚举"""
    CRITICAL = "critical"   # 严重（红色警示）
    MAJOR = "major"         # 主要（橙色警示）
    WARNING = "warning"     # 警告（黄色警示）


@dataclass
class LabCondition:
    """
    检验条件定义

    用于定义触发约束的检验值条件。

    Attributes:
        lab_test_name: 检验项目名称（如 "eGFR", "血钾"）
        threshold: 阈值
        comparison_op: 比较运算符（"<", ">", "<=", ">=", "==", "!="）
    """
    lab_test_name: str
    threshold: float
    comparison_op: str = "<"

    def evaluate(self, patient_state: Dict[str, PatientStateVar]) -> bool:
        """
        评估检验条件是否满足

        Args:
            patient_state: 患者状态变量字典 {变量名: PatientStateVar}

        Returns:
            bool: True 表示条件满足（即阈值条件成立）
        """
        if self.lab_test_name not in patient_state:
            return False

        lab_var = patient_state[self.lab_test_name]
        if not isinstance(lab_var, PatientStateVar):
            return False

        numeric_val = lab_var.get_numeric_value()
        if numeric_val is None:
            return False

        threshold = float(self.threshold)

        if self.comparison_op == "<":
            return numeric_val < threshold
        elif self.comparison_op == ">":
            return numeric_val > threshold
        elif self.comparison_op == "<=":
            return numeric_val <= threshold
        elif self.comparison_op == ">=":
            return numeric_val >= threshold
        elif self.comparison_op == "==":
            return numeric_val == threshold
        elif self.comparison_op == "!=":
            return numeric_val != threshold
        else:
            return False

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "lab_test_name": self.lab_test_name,
            "threshold": self.threshold,
            "comparison_op": self.comparison_op
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LabCondition":
        """从字典反序列化"""
        return cls(
            lab_test_name=data["lab_test_name"],
            threshold=float(data["threshold"]),
            comparison_op=data.get("comparison_op", "<")
        )


@dataclass
class RequiredConditions:
    """
    约束触发所需条件

    包含诊断条件（diagnosis_codes）和/或检验条件（lab_conditions）。
    只有当至少一个诊断条件满足 AND 所有检验条件满足时，约束才被激活。
    """
    diagnosis_codes: List[str] = field(default_factory=list)
    lab_conditions: List[LabCondition] = field(default_factory=list)

    def is_diagnosis_satisfied(self, diagnoses: List[DiagnosisVar]) -> bool:
        """
        检查诊断条件是否满足

        Args:
            diagnoses: 患者诊断列表

        Returns:
            bool: True 表示有至少一个必需诊断被满足
        """
        if not self.diagnosis_codes:
            return True  # 无诊断条件要求，默认满足

        for diag in diagnoses:
            if diag.matches_codes(self.diagnosis_codes):
                return True
        return False

    def is_lab_satisfied(self, patient_state: Dict[str, PatientStateVar]) -> bool:
        """
        检查检验条件是否满足

        Args:
            patient_state: 患者状态变量字典

        Returns:
            bool: True 表示所有检验条件都满足
        """
        if not self.lab_conditions:
            return True  # 无检验条件要求，默认满足

        return all(
            lab_cond.evaluate(patient_state)
            for lab_cond in self.lab_conditions
        )

    def is_satisfied(
        self,
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> bool:
        """
        检查所有条件是否满足

        Args:
            diagnoses: 患者诊断列表
            patient_state: 患者状态变量字典

        Returns:
            bool: True 表示诊断条件满足 AND 所有检验条件满足
        """
        return (self.is_diagnosis_satisfied(diagnoses) and
                self.is_lab_satisfied(patient_state))

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "diagnosis_codes": self.diagnosis_codes,
            "lab_conditions": [lc.to_dict() for lc in self.lab_conditions]
        }

    @classmethod
    def from_dict(cls, data: dict) -> "RequiredConditions":
        """从字典反序列化"""
        lab_conditions = [
            LabCondition.from_dict(lc) if isinstance(lc, dict) else lc
            for lc in data.get("lab_conditions", [])
        ]
        return cls(
            diagnosis_codes=data.get("diagnosis_codes", []),
            lab_conditions=lab_conditions
        )


@dataclass
class Constraint:
    """
    约束基类

    所有具体约束类型的父类。

    Attributes:
        constraint_id: 约束唯一标识
        constraint_type: 约束类型
        severity: 严重程度
        description: 约束描述
        forbidden_items: 禁忌项目列表
        required_conditions: 触发约束所需条件
        applicable_drugs: 适用药品列表
        recommendations: 违规后的建议
        disease_code: 所属病种编码（动态设置）
        disease_name: 所属病种名称（动态设置）
    """
    constraint_id: str
    constraint_type: ConstraintType
    severity: Severity
    description: str
    forbidden_items: List[str] = field(default_factory=list)
    required_conditions: Optional[RequiredConditions] = None
    applicable_drugs: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    disease_code: Optional[str] = None
    disease_name: Optional[str] = None

    def constraint_type_name(self) -> str:
        """返回约束类型标识字符串"""
        return self.constraint_type.value

    def is_active(
        self,
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> bool:
        """
        检查约束是否处于激活状态

        当且仅当 required_conditions 满足时，约束被激活。

        Args:
            diagnoses: 患者诊断列表
            patient_state: 患者状态变量字典

        Returns:
            bool: True 表示约束处于激活状态
        """
        if self.required_conditions is None:
            return True
        return self.required_conditions.is_satisfied(diagnoses, patient_state)

    def apply(
        self,
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> Tuple[bool, List[str]]:
        """
        应用约束检查

        评估约束是否被违反。子类的 apply() 方法应首先调用
        super().apply() 来检查约束是否处于激活状态。

        Args:
            orders: 医嘱列表
            diagnoses: 诊断列表
            patient_state: 患者状态变量字典

        Returns:
            Tuple[bool, List[str]]: (是否违反, 违反的禁忌项目列表)
        """
        if not self.is_active(diagnoses, patient_state):
            return False, []  # 约束未激活，不违反
        return False, []

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "constraint_id": self.constraint_id,
            "constraint_type": self.constraint_type.value,
            "severity": self.severity.value,
            "description": self.description,
            "forbidden_items": self.forbidden_items,
            "required_conditions": (
                self.required_conditions.to_dict()
                if self.required_conditions else None
            ),
            "applicable_drugs": self.applicable_drugs,
            "recommendations": self.recommendations,
            "disease_code": self.disease_code,
            "disease_name": self.disease_name
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Constraint":
        """从字典反序列化（工厂方法，子类应重写）"""
        constraint_type = ConstraintType(data["constraint_type"])

        if constraint_type == ConstraintType.MEDICATION_CONTRAINDICATION:
            return MedicationContraindicationConstraint.from_dict(data)
        elif constraint_type == ConstraintType.DOSAGE_LIMIT:
            return DosageLimitConstraint.from_dict(data)
        elif constraint_type == ConstraintType.LAB_VALUE_CONFLICT:
            return LabValueConflictConstraint.from_dict(data)
        elif constraint_type == ConstraintType.TIME_WINDOW:
            return TimeWindowConstraint.from_dict(data)
        else:
            raise ValueError(f"Unknown constraint type: {constraint_type}")


class MedicationContraindicationConstraint(Constraint):
    """
    用药禁忌约束

    当患者存在特定诊断或检验异常时，禁止使用某些药品。

    Example:
        eGFR < 30 时，禁用二甲双胍
        STEMI 急性期，禁用口服抗凝药与双联抗血小板同时联用
    """

    def __init__(
        self,
        constraint_id: str,
        severity: Severity,
        description: str,
        forbidden_items: List[str],
        required_conditions: Optional[RequiredConditions] = None,
        applicable_drugs: List[str] = None,
        recommendations: List[str] = None
    ):
        super().__init__(
            constraint_id=constraint_id,
            constraint_type=ConstraintType.MEDICATION_CONTRAINDICATION,
            severity=severity,
            description=description,
            forbidden_items=forbidden_items,
            required_conditions=required_conditions,
            applicable_drugs=applicable_drugs or [],
            recommendations=recommendations or []
        )

    def apply(
        self,
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> Tuple[bool, List[str]]:
        """
        检查是否有用药禁忌

        Args:
            orders: 医嘱列表
            diagnoses: 诊断列表
            patient_state: 患者状态变量字典

        Returns:
            Tuple[bool, List[str]]: (是否违反, 被禁止的药品列表)
        """
        # 首先检查约束是否激活
        if not self.is_active(diagnoses, patient_state):
            return False, []

        # 检查是否有禁忌药品被开具
        violated_items = []
        for order in orders:
            for forbidden in self.forbidden_items:
                if order.matches_drug(forbidden):
                    violated_items.append(forbidden)

        if violated_items:
            return True, violated_items
        return False, []

    @classmethod
    def from_dict(cls, data: dict) -> "MedicationContraindicationConstraint":
        """从字典反序列化"""
        required_conditions = None
        if data.get("required_conditions"):
            required_conditions = RequiredConditions.from_dict(
                data["required_conditions"]
            )

        return cls(
            constraint_id=data["constraint_id"],
            severity=Severity(data.get("severity", "major")),
            description=data["description"],
            forbidden_items=data.get("forbidden_items", []),
            required_conditions=required_conditions,
            applicable_drugs=data.get("applicable_drugs", []),
            recommendations=data.get("recommendations", [])
        )


class DosageLimitConstraint(Constraint):
    """
    剂量上限约束

    限制特定药品在特定时间窗口内的最大剂量。

    Example:
        替罗非班最大日剂量不得超过 0.42 mg/kg
        呋塞米单次最大剂量不超过 200mg
    """

    def __init__(
        self,
        constraint_id: str,
        severity: Severity,
        description: str,
        forbidden_items: List[str],
        max_daily_dose: float,
        dose_unit: str,
        time_window_hours: int = 24,
        required_conditions: Optional[RequiredConditions] = None,
        applicable_drugs: List[str] = None,
        recommendations: List[str] = None
    ):
        super().__init__(
            constraint_id=constraint_id,
            constraint_type=ConstraintType.DOSAGE_LIMIT,
            severity=severity,
            description=description,
            forbidden_items=forbidden_items,
            required_conditions=required_conditions,
            applicable_drugs=applicable_drugs or [],
            recommendations=recommendations or []
        )
        self.max_daily_dose = max_daily_dose
        self.dose_unit = dose_unit
        self.time_window_hours = time_window_hours

    def apply(
        self,
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> Tuple[bool, List[str]]:
        """
        检查是否超过剂量上限

        Args:
            orders: 医嘱列表
            diagnoses: 诊断列表
            patient_state: 患者状态变量字典

        Returns:
            Tuple[bool, List[str]]: (是否违反, 超剂量药品列表)
        """
        # 首先检查约束是否激活
        if not self.is_active(diagnoses, patient_state):
            return False, []

        # 按药品汇总剂量
        drug_dosages: Dict[str, float] = {}
        for order in orders:
            for forbidden in self.forbidden_items:
                if order.matches_drug(forbidden):
                    drug_name = order.drug_name
                    drug_dosages[drug_name] = (
                        drug_dosages.get(drug_name, 0) + order.dosage
                    )

        # 检查是否超过上限
        violated_items = []
        for drug_name, total_dosage in drug_dosages.items():
            if total_dosage > self.max_daily_dose:
                violated_items.append(
                    f"{drug_name}({total_dosage}{self.dose_unit} "
                    f"> 限{self.max_daily_dose}{self.dose_unit})"
                )

        if violated_items:
            return True, violated_items
        return False, []

    def to_dict(self) -> dict:
        """序列化为字典"""
        base_dict = super().to_dict()
        base_dict.update({
            "max_daily_dose": self.max_daily_dose,
            "dose_unit": self.dose_unit,
            "time_window_hours": self.time_window_hours
        })
        return base_dict

    @classmethod
    def from_dict(cls, data: dict) -> "DosageLimitConstraint":
        """从字典反序列化"""
        required_conditions = None
        if data.get("required_conditions"):
            required_conditions = RequiredConditions.from_dict(
                data["required_conditions"]
            )

        return cls(
            constraint_id=data["constraint_id"],
            severity=Severity(data.get("severity", "major")),
            description=data["description"],
            forbidden_items=data.get("forbidden_items", []),
            max_daily_dose=float(data["max_daily_dose"]),
            dose_unit=data.get("dose_unit", ""),
            time_window_hours=int(data.get("time_window_hours", 24)),
            required_conditions=required_conditions,
            applicable_drugs=data.get("applicable_drugs", []),
            recommendations=data.get("recommendations", [])
        )


class LabValueConflictConstraint(Constraint):
    """
    检验值冲突约束

    当检验结果满足特定条件时，某些药品禁用或需特别关注。

    Example:
        eGFR < 25 时，禁用 SGLT-2 抑制剂
        血钾 < 3.5 mmol/L 时，禁用洋地黄类药物
    """

    def __init__(
        self,
        constraint_id: str,
        severity: Severity,
        description: str,
        forbidden_items: List[str],
        required_conditions: Optional[RequiredConditions] = None,
        applicable_drugs: List[str] = None,
        recommendations: List[str] = None
    ):
        super().__init__(
            constraint_id=constraint_id,
            constraint_type=ConstraintType.LAB_VALUE_CONFLICT,
            severity=severity,
            description=description,
            forbidden_items=forbidden_items,
            required_conditions=required_conditions,
            applicable_drugs=applicable_drugs or [],
            recommendations=recommendations or []
        )

    def apply(
        self,
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> Tuple[bool, List[str]]:
        """
        检查检验值冲突

        当检验条件满足且有禁忌药品时，触发冲突。

        Args:
            orders: 医嘱列表
            diagnoses: 诊断列表
            patient_state: 患者状态变量字典

        Returns:
            Tuple[bool, List[str]]: (是否违反, 冲突的药品列表)
        """
        # 首先检查约束是否激活（检验条件是否满足）
        if not self.is_active(diagnoses, patient_state):
            return False, []

        # 检查是否有禁忌药品被开具
        violated_items = []
        for order in orders:
            for forbidden in self.forbidden_items:
                if order.matches_drug(forbidden):
                    violated_items.append(forbidden)

        if violated_items:
            return True, violated_items
        return False, []

    @classmethod
    def from_dict(cls, data: dict) -> "LabValueConflictConstraint":
        """从字典反序列化"""
        required_conditions = None
        if data.get("required_conditions"):
            required_conditions = RequiredConditions.from_dict(
                data["required_conditions"]
            )

        return cls(
            constraint_id=data["constraint_id"],
            severity=Severity(data.get("severity", "major")),
            description=data["description"],
            forbidden_items=data.get("forbidden_items", []),
            required_conditions=required_conditions,
            applicable_drugs=data.get("applicable_drugs", []),
            recommendations=data.get("recommendations", [])
        )


@dataclass
class TimeWindowConstraint(Constraint):
    """
    时间窗约束

    用于约束特定药品/治疗在特定疾病下的使用时间窗。
    例如：急性脑梗死rt-PA溶栓须在发病6小时内使用。

    Attributes:
        time_window_hours: 允许使用的时间窗（小时）
    """
    time_window_hours: Optional[int] = None

    def __init__(
        self,
        constraint_id: str,
        severity: Severity,
        description: str,
        forbidden_items: List[str],
        required_conditions: Optional[RequiredConditions] = None,
        applicable_drugs: List[str] = None,
        recommendations: List[str] = None,
        time_window_hours: Optional[int] = None
    ):
        super().__init__(
            constraint_id=constraint_id,
            constraint_type=ConstraintType.TIME_WINDOW,
            severity=severity,
            description=description,
            forbidden_items=forbidden_items,
            required_conditions=required_conditions,
            applicable_drugs=applicable_drugs or [],
            recommendations=recommendations or []
        )
        self.time_window_hours = time_window_hours

    def apply(
        self,
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        patient_state: Dict[str, PatientStateVar]
    ) -> Tuple[bool, List[str]]:
        """
        检查时间窗约束

        当疾病诊断存在且开具了禁忌药品时，触发约束。
        时间窗超窗判定需要患者提供发病时间信息。

        Args:
            orders: 医嘱列表
            diagnoses: 诊断列表
            patient_state: 患者状态变量字典（可包含 onset_time 字段）

        Returns:
            Tuple[bool, List[str]]: (是否违反, 违规的药品列表)
        """
        # 检查约束是否激活（诊断条件是否满足）
        if not self.is_active(diagnoses, patient_state):
            return False, []

        # 检查是否有禁忌药品被开具
        violated_items = []
        for order in orders:
            for forbidden in self.forbidden_items:
                if order.matches_drug(forbidden):
                    violated_items.append(forbidden)

        if violated_items:
            return True, violated_items
        return False, []

    def to_dict(self) -> dict:
        """序列化为字典"""
        data = super().to_dict()
        data["time_window_hours"] = self.time_window_hours
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "TimeWindowConstraint":
        """从字典反序列化"""
        required_conditions = None
        if data.get("required_conditions"):
            required_conditions = RequiredConditions.from_dict(
                data["required_conditions"]
            )

        return cls(
            constraint_id=data["constraint_id"],
            severity=Severity(data.get("severity", "major")),
            description=data["description"],
            forbidden_items=data.get("forbidden_items", []),
            required_conditions=required_conditions,
            applicable_drugs=data.get("applicable_drugs", []),
            recommendations=data.get("recommendations", []),
            time_window_hours=data.get("time_window_hours")
        )


def create_constraint_from_dict(data: dict) -> Constraint:
    """
    工厂函数：从字典创建约束对象

    Args:
        data: 包含约束信息的字典

    Returns:
        Constraint 子类实例
    """
    return Constraint.from_dict(data)