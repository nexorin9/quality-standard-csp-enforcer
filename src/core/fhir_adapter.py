"""
FHIR 适配器模块

将 HL7 FHIR MedicationRequest 资源解析并转换为内部格式，
便于与主流 HIS 系统对接。

支持 FHIR R4 格式的 MedicationRequest 资源解析。
如 fhir.resources 库不可用，则提供优雅降级。
"""

from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

# 优雅降级：FHIR 库不可用时的处理
FHIR_AVAILABLE = False
try:
    from fhir.resources import FHIRBaseModel
    from fhir.resources.medicationrequest import MedicationRequest
    from fhir.resources.reference import Reference
    from fhir.resources.codeableconcept import CodeableConcept
    from fhir.resources.coding import Coding
    from fhir.resources.quantity import Quantity
    FHIR_AVAILABLE = True
except ImportError:
    FHIR_AVAILABLE = False
    FHIRBaseModel = None


@dataclass
class FHIRPatientInfo:
    """解析后的患者信息"""
    patient_id: str
    patient_name: Optional[str] = None


@dataclass
class FHIRPractitionerInfo:
    """解析后的医护人员信息"""
    practitioner_id: str
    practitioner_name: Optional[str] = None


@dataclass
class FHIRMedicationDosage:
    """解析后的给药剂量信息"""
    dosage: float
    dosage_unit: str
    route: str
    timing_text: Optional[str] = None
    frequency: Optional[int] = None
    period: Optional[float] = None
    period_unit: Optional[str] = None


@dataclass
class FHIRMedicationRequest:
    """
    解析后的 FHIR 医嘱信息

    对应 FHIR MedicationRequest 资源
    """
    request_id: str
    status: str
    intent: str
    medication_code: str
    medication_display: str
    patient_id: str
    practitioner_id: Optional[str] = None
    authored_on: Optional[str] = None
    dosage: Optional[FHIRMedicationDosage] = None


class FHIRParseError(Exception):
    """FHIR 解析错误异常"""
    pass


class FHIRAdapter:
    """
    FHIR 适配器

    将 FHIR MedicationRequest 资源解析为内部格式，
    支持 FHIR JSON 格式输入。
    """

    def __init__(self, strict: bool = False):
        """
        初始化 FHIR 适配器

        Args:
            strict: 是否启用严格模式（严格模式下缺少必需字段会抛出异常）
        """
        self.strict = strict
        self.fhir_available = FHIR_AVAILABLE

    def is_available(self) -> bool:
        """检查 FHIR 库是否可用"""
        return self.fhir_available

    def parse_medication_request(
        self, fhir_data: Dict[str, Any]
    ) -> FHIRMedicationRequest:
        """
        解析 FHIR MedicationRequest 资源

        Args:
            fhir_data: FHIR MedicationRequest JSON 字典

        Returns:
            FHIRMedicationRequest 解析后的医嘱对象

        Raises:
            FHIRParseError: 解析失败时
        """
        if not self.fhir_available:
            return self._parse_medication_request_naive(fhir_data)

        try:
            resource = MedicationRequest.parse_obj(fhir_data)
            return self._parse_fhir_object(resource)
        except Exception as e:
            if self.strict:
                raise FHIRParseError(f"FHIR 解析失败: {str(e)}")
            # 降级到朴素解析
            return self._parse_medication_request_naive(fhir_data)

    def _parse_fhir_object(
        self, resource: "MedicationRequest"
    ) -> FHIRMedicationRequest:
        """从 fhir.resources 对象解析"""
        # 提取资源ID
        request_id = resource.id or "unknown"

        # 提取状态和意图
        status = resource.status or "unknown"
        intent = resource.intent or "unknown"

        # 提取药品信息
        medication_code = ""
        medication_display = ""
        if resource.medicationCodeableConcept:
            # 优先使用 coding
            if resource.medicationCodeableConcept.coding:
                for coding in resource.medicationCodeableConcept.coding:
                    if coding.code:
                        medication_code = coding.code
                    if coding.display:
                        medication_display = coding.display
                    if medication_code:
                        break
            # 退而使用 text
            if not medication_code and resource.medicationCodeableConcept.text:
                medication_display = resource.medicationCodeableConcept.text

        # 提取患者ID
        patient_id = "unknown"
        if resource.subject and resource.subject.reference:
            # reference 格式: "Patient/pat1"
            ref = resource.subject.reference
            if "/" in ref:
                patient_id = ref.split("/")[-1]
            else:
                patient_id = ref

        # 提取开方医生ID
        practitioner_id = None
        if resource.requester and resource.requester.reference:
            ref = resource.requester.reference
            if "/" in ref:
                practitioner_id = ref.split("/")[-1]
            else:
                practitioner_id = ref

        # 提取开方时间
        authored_on = resource.authoredOn

        # 提取剂量信息
        dosage = None
        if resource.dosageInstruction and len(resource.dosageInstruction) > 0:
            dosage_inst = resource.dosageInstruction[0]
            dosage = self._parse_dosage(dosage_inst)

        return FHIRMedicationRequest(
            request_id=request_id,
            status=status,
            intent=intent,
            medication_code=medication_code,
            medication_display=medication_display,
            patient_id=patient_id,
            practitioner_id=practitioner_id,
            authored_on=authored_on,
            dosage=dosage
        )

    def _parse_dosage(self, dosage_inst: Any) -> Optional[FHIRMedicationDosage]:
        """解析剂量信息"""
        dosage_text = None
        route = "unknown"
        frequency = None
        period = None
        period_unit = None
        dose_value = 0.0
        dose_unit = ""

        if hasattr(dosage_inst, "text") and dosage_inst.text:
            dosage_text = dosage_inst.text

        if hasattr(dosage_inst, "route") and dosage_inst.route:
            if hasattr(dosage_inst.route, "coding") and dosage_inst.route.coding:
                for coding in dosage_inst.route.coding:
                    if coding.display:
                        route = coding.display
                    elif coding.code:
                        route = coding.code
                    if route != "unknown":
                        break

        if hasattr(dosage_inst, "timing") and dosage_inst.timing:
            timing = dosage_inst.timing
            if hasattr(timing, "repeat") and timing.repeat:
                repeat = timing.repeat
                if hasattr(repeat, "frequency") and repeat.frequency is not None:
                    frequency = repeat.frequency
                if hasattr(repeat, "period") and repeat.period is not None:
                    period = repeat.period
                if hasattr(repeat, "periodUnit") and repeat.periodUnit:
                    period_unit = repeat.periodUnit

        if hasattr(dosage_inst, "doseAndRate") and dosage_inst.doseAndRate:
            for dose_rate in dosage_inst.doseAndRate:
                if hasattr(dose_rate, "doseQuantity") and dose_rate.doseQuantity:
                    quantity = dose_rate.doseQuantity
                    if hasattr(quantity, "value") and quantity.value is not None:
                        dose_value = float(quantity.value)
                    if hasattr(quantity, "unit") and quantity.unit:
                        dose_unit = quantity.unit
                    break

        if dose_value == 0.0 and not dosage_text:
            return None

        return FHIRMedicationDosage(
            dosage=dose_value,
            dosage_unit=dose_unit,
            route=route,
            timing_text=dosage_text,
            frequency=frequency,
            period=period,
            period_unit=period_unit
        )

    def _parse_medication_request_naive(
        self, fhir_data: Dict[str, Any]
    ) -> FHIRMedicationRequest:
        """
        朴素解析 FHIR MedicationRequest（不依赖 fhir.resources 库）

        Args:
            fhir_data: FHIR MedicationRequest JSON 字典

        Returns:
            FHIRMedicationRequest 解析后的医嘱对象
        """
        # 提取资源类型验证
        resource_type = fhir_data.get("resourceType", "")
        if resource_type != "MedicationRequest":
            if self.strict:
                raise FHIRParseError(
                    f"期望 resourceType 为 'MedicationRequest'，实际为 '{resource_type}'"
                )

        request_id = fhir_data.get("id", "unknown")
        status = fhir_data.get("status", "unknown")
        intent = fhir_data.get("intent", "unknown")

        # 解析药品信息
        medication = fhir_data.get("medicationCodeableConcept", {})
        medication_code = ""
        medication_display = ""

        if "coding" in medication:
            for coding in medication["coding"]:
                if "code" in coding:
                    medication_code = coding["code"]
                if "display" in coding:
                    medication_display = coding["display"]
                if medication_code:
                    break

        if not medication_code and "text" in medication:
            medication_display = medication["text"]

        # 解析患者ID
        patient_id = "unknown"
        subject = fhir_data.get("subject", {})
        if isinstance(subject, dict):
            ref = subject.get("reference", "")
            if ref:
                patient_id = ref.split("/")[-1] if "/" in ref else ref

        # 解析开方医生ID
        practitioner_id = None
        requester = fhir_data.get("requester", {})
        if isinstance(requester, dict):
            ref = requester.get("reference", "")
            if ref:
                practitioner_id = ref.split("/")[-1] if "/" in ref else ref

        # 解析开方时间
        authored_on = fhir_data.get("authoredOn")

        # 解析剂量信息
        dosage = None
        dosage_instructions = fhir_data.get("dosageInstruction", [])
        if dosage_instructions and isinstance(dosage_instructions, list):
            di = dosage_instructions[0]
            dosage_text = di.get("text")

            # 解析给药途径
            route = "unknown"
            route_data = di.get("route", {})
            if "coding" in route_data:
                for coding in route_data["coding"]:
                    if "display" in coding:
                        route = coding["display"]
                    elif "code" in coding:
                        route = coding["code"]
                    if route != "unknown":
                        break

            # 解析频率
            frequency = None
            period = None
            period_unit = None
            timing = di.get("timing", {})
            if "repeat" in timing:
                repeat = timing["repeat"]
                frequency = repeat.get("frequency")
                period = repeat.get("period")
                period_unit = repeat.get("periodUnit")

            # 解析剂量
            dose_value = 0.0
            dose_unit = ""
            dose_and_rates = di.get("doseAndRate", [])
            if dose_and_rates:
                dr = dose_and_rates[0]
                dose_quantity = dr.get("doseQuantity", {})
                if "value" in dose_quantity:
                    dose_value = float(dose_quantity["value"])
                if "unit" in dose_quantity:
                    dose_unit = dose_quantity["unit"]

            if dose_value > 0 or dosage_text:
                dosage = FHIRMedicationDosage(
                    dosage=dose_value,
                    dosage_unit=dose_unit,
                    route=route,
                    timing_text=dosage_text,
                    frequency=frequency,
                    period=period,
                    period_unit=period_unit
                )

        return FHIRMedicationRequest(
            request_id=request_id,
            status=status,
            intent=intent,
            medication_code=medication_code,
            medication_display=medication_display,
            patient_id=patient_id,
            practitioner_id=practitioner_id,
            authored_on=authored_on,
            dosage=dosage
        )

    def to_internal_format(
        self, fhir_request: FHIRMedicationRequest
    ) -> Dict[str, Any]:
        """
        将 FHIR 医嘱转换为内部格式

        Args:
            fhir_request: FHIRMedicationRequest 对象

        Returns:
            内部格式字典，可用于 Solver.verify_order()
        """
        # 构建医嘱字典
        order_dict = {
            "order_id": fhir_request.request_id,
            "drug_code": fhir_request.medication_code,
            "drug_name": fhir_request.medication_display or fhir_request.medication_code,
            "department": None,
            "doctor": fhir_request.practitioner_id,
            "order_time": fhir_request.authored_on
        }

        # 添加剂量信息
        if fhir_request.dosage:
            order_dict["dosage"] = fhir_request.dosage.dosage
            order_dict["dosage_unit"] = fhir_request.dosage.dosage_unit
            order_dict["route"] = fhir_request.dosage.route
        else:
            order_dict["dosage"] = 0.0
            order_dict["dosage_unit"] = ""
            order_dict["route"] = "unknown"

        # 构建诊断字典（从 FHIR 中通常需要单独查询，这里用占位）
        diagnosis_dict = {
            "diagnosis_code": "",
            "diagnosis_name": "",
            "diagnosis_type": "primary"
        }

        # 构建患者状态字典
        patient_state_dict: Dict[str, Any] = {}

        # 构建返回结果
        result = {
            "patient_id": fhir_request.patient_id,
            "orders": [order_dict],
            "diagnoses": [diagnosis_dict],
            "patient_state": patient_state_dict,
            "fhir_source": True
        }

        return result

    def parse_bundle(
        self, bundle: Dict[str, Any]
    ) -> List[FHIRMedicationRequest]:
        """
        解析 FHIR Bundle 中的所有 MedicationRequest

        Args:
            bundle: FHIR Bundle JSON 字典

        Returns:
            FHIRMedicationRequest 列表
        """
        if bundle.get("resourceType") != "Bundle":
            if self.strict:
                raise FHIRParseError("期望 resourceType 为 'Bundle'")
            return []

        results = []
        entries = bundle.get("entry", [])

        for entry in entries:
            if not isinstance(entry, dict):
                continue

            resource = entry.get("resource", {})
            if resource.get("resourceType") == "MedicationRequest":
                try:
                    parsed = self.parse_medication_request(resource)
                    results.append(parsed)
                except FHIRParseError:
                    if self.strict:
                        raise
                    continue

        return results

    def batch_to_internal_format(
        self, fhir_requests: List[FHIRMedicationRequest]
    ) -> List[Dict[str, Any]]:
        """
        将多个 FHIR 医嘱转换为内部格式列表

        Args:
            fhir_requests: FHIRMedicationRequest 列表

        Returns:
            内部格式字典列表
        """
        return [self.to_internal_format(fr) for fr in fhir_requests]


def convert_fhir_medication_request_to_order(
    fhir_data: Dict[str, Any]
) -> Dict[str, Any]:
    """
    便捷函数：将 FHIR MedicationRequest JSON 转换为内部医嘱格式

    Args:
        fhir_data: FHIR MedicationRequest JSON 字典

    Returns:
        内部格式医嘱字典
    """
    adapter = FHIRAdapter()
    fhir_request = adapter.parse_medication_request(fhir_data)
    internal = adapter.to_internal_format(fhir_request)
    return internal["orders"][0]


def is_fhir_format(data: Dict[str, Any]) -> bool:
    """
    判断输入数据是否为 FHIR 格式

    Args:
        data: 输入数据字典

    Returns:
        bool: True 表示是 FHIR 格式
    """
    if not isinstance(data, dict):
        return False

    resource_type = data.get("resourceType", "")
    if resource_type == "MedicationRequest":
        return True

    if resource_type == "Bundle":
        entries = data.get("entry", [])
        for entry in entries:
            if isinstance(entry, dict):
                resource = entry.get("resource", {})
                if resource.get("resourceType") == "MedicationRequest":
                    return True

    return False
