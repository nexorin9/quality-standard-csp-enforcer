"""
FHIR 适配器测试

测试 HL7 FHIR R4 MedicationRequest 格式的解析和转换。
"""

import json
import pytest
from pathlib import Path

from src.core.fhir_adapter import (
    FHIRAdapter, FHIRMedicationRequest, FHIRParseError,
    is_fhir_format, convert_fhir_medication_request_to_order
)


# 示例 FHIR MedicationRequest 数据
SAMPLE_FHIR_MEDICATION_REQUEST = {
    "resourceType": "MedicationRequest",
    "id": "medrx001",
    "status": "active",
    "intent": "order",
    "medicationCodeableConcept": {
        "coding": [
            {
                "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                "code": "197361",
                "display": "华法林 3mg 口服片剂"
            }
        ],
        "text": "华法林"
    },
    "subject": {
        "reference": "Patient/P001"
    },
    "authoredOn": "2026-04-18",
    "requester": {
        "reference": "Practitioner/PR001"
    },
    "dosageInstruction": [
        {
            "sequence": 1,
            "text": "华法林 3mg 口服 每日一次",
            "timing": {
                "repeat": {
                    "frequency": 1,
                    "period": 1,
                    "periodUnit": "d"
                }
            },
            "route": {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "26643006",
                        "display": "口服"
                    }
                ]
            },
            "doseAndRate": [
                {
                    "doseQuantity": {
                        "value": 3,
                        "unit": "mg"
                    }
                }
            ]
        }
    ]
}

SAMPLE_FHIR_BUNDLE = {
    "resourceType": "Bundle",
    "id": "bundle001",
    "type": "collection",
    "entry": [
        {"resource": SAMPLE_FHIR_MEDICATION_REQUEST},
        {
            "resource": {
                "resourceType": "MedicationRequest",
                "id": "medrx002",
                "status": "active",
                "intent": "order",
                "medicationCodeableConcept": {
                    "coding": [{"code": "197361", "display": "阿司匹林"}]
                },
                "subject": {"reference": "Patient/P001"},
                "dosageInstruction": [{
                    "text": "阿司匹林 100mg 口服 每日一次",
                    "doseAndRate": [{"doseQuantity": {"value": 100, "unit": "mg"}}]
                }]
            }
        }
    ]
}


class TestFHIRAdapter:
    """FHIR 适配器测试类"""

    def test_is_available(self):
        """测试 FHIR 库可用性检测"""
        adapter = FHIRAdapter()
        # adapter.is_available() 返回 FHIR_AVAILABLE 的值
        assert isinstance(adapter.is_available(), bool)

    def test_parse_medication_request_basic(self):
        """测试解析基本的 FHIR MedicationRequest"""
        adapter = FHIRAdapter()
        result = adapter.parse_medication_request(SAMPLE_FHIR_MEDICATION_REQUEST)

        assert isinstance(result, FHIRMedicationRequest)
        assert result.request_id == "medrx001"
        assert result.status == "active"
        assert result.intent == "order"
        assert result.medication_code == "197361"
        assert result.medication_display == "华法林 3mg 口服片剂"
        assert result.patient_id == "P001"
        assert result.practitioner_id == "PR001"
        assert result.authored_on == "2026-04-18"

    def test_parse_medication_request_dosage(self):
        """测试解析剂量信息"""
        adapter = FHIRAdapter()
        result = adapter.parse_medication_request(SAMPLE_FHIR_MEDICATION_REQUEST)

        assert result.dosage is not None
        assert result.dosage.dosage == 3.0
        assert result.dosage.dosage_unit == "mg"
        assert result.dosage.route == "口服"
        assert result.dosage.timing_text == "华法林 3mg 口服 每日一次"

    def test_parse_medication_request_with_text_only(self):
        """测试仅使用 text 字段的解析"""
        fhir_data = {
            "resourceType": "MedicationRequest",
            "id": "medrx003",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": {
                "text": "阿司匹林"
            },
            "subject": {"reference": "Patient/P002"}
        }

        adapter = FHIRAdapter()
        result = adapter.parse_medication_request(fhir_data)

        assert result.request_id == "medrx003"
        assert result.medication_code == ""
        assert result.medication_display == "阿司匹林"
        assert result.patient_id == "P002"

    def test_parse_medication_request_missing_fields(self):
        """测试解析缺少可选字段的 FHIR 数据"""
        fhir_data = {
            "resourceType": "MedicationRequest",
            "id": "medrx004"
        }

        adapter = FHIRAdapter()
        result = adapter.parse_medication_request(fhir_data)

        assert result.request_id == "medrx004"
        assert result.status == "unknown"
        assert result.intent == "unknown"
        assert result.medication_code == ""
        assert result.patient_id == "unknown"

    def test_to_internal_format(self):
        """测试转换为内部格式"""
        adapter = FHIRAdapter()
        fhir_request = adapter.parse_medication_request(SAMPLE_FHIR_MEDICATION_REQUEST)
        internal = adapter.to_internal_format(fhir_request)

        assert internal["patient_id"] == "P001"
        assert internal["fhir_source"] is True
        assert len(internal["orders"]) == 1

        order = internal["orders"][0]
        assert order["order_id"] == "medrx001"
        assert order["drug_code"] == "197361"
        assert order["drug_name"] == "华法林 3mg 口服片剂"
        assert order["dosage"] == 3.0
        assert order["dosage_unit"] == "mg"
        assert order["route"] == "口服"
        assert order["doctor"] == "PR001"

    def test_parse_bundle(self):
        """测试解析 FHIR Bundle"""
        adapter = FHIRAdapter()
        results = adapter.parse_bundle(SAMPLE_FHIR_BUNDLE)

        assert len(results) == 2
        assert results[0].request_id == "medrx001"
        assert results[1].request_id == "medrx002"

    def test_parse_bundle_empty(self):
        """测试解析空的 FHIR Bundle"""
        bundle = {
            "resourceType": "Bundle",
            "id": "empty-bundle",
            "type": "collection",
            "entry": []
        }

        adapter = FHIRAdapter()
        results = adapter.parse_bundle(bundle)

        assert len(results) == 0

    def test_parse_bundle_non_bundle(self):
        """测试解析非 Bundle 资源"""
        adapter = FHIRAdapter()

        # 非 Bundle 资源应返回空列表
        results = adapter.parse_bundle({"resourceType": "Patient"})
        assert len(results) == 0

    def test_batch_to_internal_format(self):
        """测试批量转换为内部格式"""
        adapter = FHIRAdapter()
        fhir_requests = adapter.parse_bundle(SAMPLE_FHIR_BUNDLE)
        internal_list = adapter.batch_to_internal_format(fhir_requests)

        assert len(internal_list) == 2
        assert internal_list[0]["patient_id"] == "P001"
        assert internal_list[1]["patient_id"] == "P001"

    def test_is_fhir_format_medication_request(self):
        """测试检测 FHIR MedicationRequest 格式"""
        assert is_fhir_format(SAMPLE_FHIR_MEDICATION_REQUEST) is True

    def test_is_fhir_format_bundle(self):
        """测试检测 FHIR Bundle 格式"""
        assert is_fhir_format(SAMPLE_FHIR_BUNDLE) is True

    def test_is_fhir_format_internal(self):
        """测试检测内部 JSON 格式（应返回 False）"""
        internal_data = {
            "patient_id": "P001",
            "diagnosis_code": "I21.000",
            "orders": [{"drug_name": "华法林"}]
        }
        assert is_fhir_format(internal_data) is False

    def test_is_fhir_format_non_dict(self):
        """测试非字典类型输入"""
        assert is_fhir_format("not a dict") is False
        assert is_fhir_format(None) is False
        assert is_fhir_format([1, 2, 3]) is False

    def test_convert_fhir_medication_request_to_order(self):
        """测试便捷转换函数"""
        order = convert_fhir_medication_request_to_order(SAMPLE_FHIR_MEDICATION_REQUEST)

        assert order["order_id"] == "medrx001"
        assert order["drug_code"] == "197361"
        assert order["drug_name"] == "华法林 3mg 口服片剂"
        assert order["dosage"] == 3.0
        assert order["dosage_unit"] == "mg"
        assert order["route"] == "口服"


class TestFHIRAdapterNaiveParsing:
    """朴素解析测试（不依赖 fhir.resources 库）"""

    def test_naive_parse_medication_request(self):
        """测试朴素解析 MedicationRequest"""
        adapter = FHIRAdapter()
        # 强制使用朴素解析（设置 strict=False）
        result = adapter._parse_medication_request_naive(SAMPLE_FHIR_MEDICATION_REQUEST)

        assert result.request_id == "medrx001"
        assert result.status == "active"
        assert result.medication_code == "197361"
        assert result.patient_id == "P001"

    def test_naive_parse_missing_resource_type(self):
        """测试朴素解析缺少 resourceType"""
        data = {"id": "test"}
        adapter = FHIRAdapter()

        # 应该使用朴素解析，返回默认结果
        result = adapter._parse_medication_request_naive(data)
        assert result.request_id == "test"


class TestFHIRMedicationDosage:
    """FHIRMedicationDosage 数据类测试"""

    def test_dosage_attributes(self):
        """测试剂量信息属性"""
        from src.core.fhir_adapter import FHIRMedicationDosage

        dosage = FHIRMedicationDosage(
            dosage=100.0,
            dosage_unit="mg",
            route="口服",
            timing_text="每日一次",
            frequency=1,
            period=1,
            period_unit="d"
        )

        assert dosage.dosage == 100.0
        assert dosage.dosage_unit == "mg"
        assert dosage.route == "口服"
        assert dosage.timing_text == "每日一次"
        assert dosage.frequency == 1
        assert dosage.period == 1
        assert dosage.period_unit == "d"


class TestFHIRPatientInfo:
    """FHIRPatientInfo 数据类测试"""

    def test_patient_info_attributes(self):
        """测试患者信息属性"""
        from src.core.fhir_adapter import FHIRPatientInfo

        patient = FHIRPatientInfo(patient_id="P001", patient_name="张三")
        assert patient.patient_id == "P001"
        assert patient.patient_name == "张三"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
