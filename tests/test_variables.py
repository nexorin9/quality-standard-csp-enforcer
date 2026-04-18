"""
CSP 变量类单元测试

测试 PatientStateVar, OrderVar, DiagnosisVar 的功能。
"""

import pytest
from src.core.variables import (
    PatientStateVar,
    OrderVar,
    DiagnosisVar,
    VariableDomain,
    VarType,
    DiagnosisType,
    create_patient_state_from_lab,
    create_order_from_dict,
    create_diagnosis_from_dict
)


class TestVariableDomain:
    """测试 VariableDomain 类"""

    def test_numeric_domain_contains(self):
        """测试数值型域的值检查"""
        domain = VariableDomain(
            domain_type=VarType.NUMERIC,
            numeric_range=(0, 100)
        )
        assert domain.contains(50) is True
        assert domain.contains(0) is True
        assert domain.contains(100) is True
        assert domain.contains(-1) is False
        assert domain.contains(101) is False

    def test_categorical_domain_contains(self):
        """测试分类型域的值检查"""
        domain = VariableDomain(
            domain_type=VarType.CATEGORICAL,
            categorical_values=["A", "B", "C"]
        )
        assert domain.contains("A") is True
        assert domain.contains("B") is True
        assert domain.contains("D") is False

    def test_numeric_domain_with_non_numeric(self):
        """测试数值型域对非数值类的处理"""
        domain = VariableDomain(
            domain_type=VarType.NUMERIC,
            numeric_range=(0, 100)
        )
        assert domain.contains("invalid") is False


class TestPatientStateVar:
    """测试 PatientStateVar 类"""

    def test_creation_numeric(self):
        """测试创建数值型患者状态变量"""
        var = PatientStateVar(
            name="eGFR",
            value=25.0,
            var_type=VarType.NUMERIC,
            unit="ml/min/1.73m²"
        )
        assert var.name == "eGFR"
        assert var.value == 25.0
        assert var.var_type == VarType.NUMERIC
        assert var.unit == "ml/min/1.73m²"

    def test_get_numeric_value(self):
        """测试获取数值"""
        var = PatientStateVar(name="eGFR", value=30.0, var_type=VarType.NUMERIC)
        assert var.get_numeric_value() == 30.0

        var_str = PatientStateVar(name="eGFR", value="30.0", var_type=VarType.NUMERIC)
        assert var_str.get_numeric_value() == 30.0

        var_invalid = PatientStateVar(name="eGFR", value="invalid", var_type=VarType.NUMERIC)
        assert var_invalid.get_numeric_value() is None

    def test_comparison_operations(self):
        """测试比较运算"""
        var = PatientStateVar(name="eGFR", value=25.0, var_type=VarType.NUMERIC)

        assert (var >= 30) is False  # 25 < 30
        assert (var > 30) is False
        assert (var <= 30) is True
        assert (var < 30) is True
        assert (var < 25) is False
        assert (var >= 25) is True

    def test_categorical_var_operations(self):
        """测试分类型变量"""
        var = PatientStateVar(
            name="血型",
            value="A",
            var_type=VarType.CATEGORICAL
        )
        assert var.is_categorical() is True
        assert var.is_numeric() is False
        # 分类型不支持数值比较
        assert (var >= 30) is False

    def test_equality_operations(self):
        """测试相等性运算"""
        var = PatientStateVar(name="eGFR", value=30.0, var_type=VarType.NUMERIC)
        assert (var == 30.0) is True
        assert (var != 30.0) is False
        assert (var == 25.0) is False

    def test_is_in_domain(self):
        """测试域检查"""
        domain = VariableDomain(domain_type=VarType.NUMERIC, numeric_range=(0, 100))
        var = PatientStateVar(
            name="eGFR",
            value=50.0,
            var_type=VarType.NUMERIC,
            domain=domain
        )
        assert var.is_in_domain() is True

        var.out_of_domain = PatientStateVar(
            name="eGFR",
            value=150.0,
            var_type=VarType.NUMERIC,
            domain=domain
        )
        assert var.out_of_domain.is_in_domain() is False

    def test_serialization(self):
        """测试序列化/反序列化"""
        var = PatientStateVar(
            name="eGFR",
            value=30.0,
            var_type=VarType.NUMERIC,
            unit="ml/min/1.73m²"
        )
        data = var.to_dict()
        assert data["name"] == "eGFR"
        assert data["value"] == 30.0

        restored = PatientStateVar.from_dict(data)
        assert restored.name == var.name
        assert restored.value == var.value


class TestOrderVar:
    """测试 OrderVar 类"""

    def test_creation(self):
        """测试创建医嘱变量"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="二甲双胍",
            dosage=500.0,
            dosage_unit="mg",
            route="口服",
            department="内分泌科",
            doctor="张三",
            order_time="2026-04-18 10:00:00"
        )
        assert order.order_id == "ORD001"
        assert order.drug_name == "二甲双胍"
        assert order.dosage == 500.0

    def test_get_methods(self):
        """测试获取方法"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="二甲双胍",
            dosage=500.0,
            dosage_unit="mg",
            route="口服"
        )
        assert order.get_drug_name() == "二甲双胍"
        assert order.get_dosage() == 500.0
        assert order.get_dosage_with_unit() == "500.0mg"
        assert order.get_route() == "口服"

    def test_matches_drug(self):
        """测试药品匹配"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="盐酸二甲双胍片",
            dosage=500.0,
            dosage_unit="mg",
            route="口服"
        )
        assert order.matches_drug("二甲双胍") is True
        assert order.matches_drug("格列本脲") is False

    def test_dosage_exceeds(self):
        """测试剂量超限检查"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="呋塞米",
            dosage=100.0,
            dosage_unit="mg",
            route="静脉"
        )
        assert order.dosage_exceeds(200) is False
        assert order.dosage_exceeds(50) is True

    def test_dosage_within_limit(self):
        """测试剂量限制检查"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="呋塞米",
            dosage=100.0,
            dosage_unit="mg",
            route="静脉"
        )
        assert order.dosage_within_limit(200) is True
        assert order.dosage_within_limit(50) is False

    def test_serialization(self):
        """测试序列化/反序列化"""
        order = OrderVar(
            order_id="ORD001",
            drug_code="D001",
            drug_name="二甲双胍",
            dosage=500.0,
            dosage_unit="mg",
            route="口服"
        )
        data = order.to_dict()
        assert data["order_id"] == "ORD001"
        assert data["drug_name"] == "二甲双胍"

        restored = OrderVar.from_dict(data)
        assert restored.order_id == order.order_id
        assert restored.drug_name == order.drug_name


class TestDiagnosisVar:
    """测试 DiagnosisVar 类"""

    def test_creation(self):
        """测试创建诊断变量"""
        diag = DiagnosisVar(
            diagnosis_code="I21.000",
            diagnosis_name="ST段抬高型心肌梗死",
            diagnosis_type=DiagnosisType.PRIMARY
        )
        assert diag.diagnosis_code == "I21.000"
        assert diag.diagnosis_type == DiagnosisType.PRIMARY

    def test_type_checks(self):
        """测试诊断类型检查"""
        diag = DiagnosisVar(
            diagnosis_code="I21.000",
            diagnosis_name="ST段抬高型心肌梗死",
            diagnosis_type=DiagnosisType.PRIMARY
        )
        assert diag.is_primary() is True
        assert diag.is_complication() is False
        assert diag.is_past_history() is False

        diag_comp = DiagnosisVar(
            diagnosis_code="I50.900",
            diagnosis_name="心力衰竭",
            diagnosis_type=DiagnosisType.COMPLICATION
        )
        assert diag_comp.is_complication() is True

    def test_matches_code(self):
        """测试编码匹配"""
        diag = DiagnosisVar(
            diagnosis_code="I21.000",
            diagnosis_name="ST段抬高型心肌梗死"
        )
        assert diag.matches_code("I21.000") is True
        assert diag.matches_code("I21.001") is False

    def test_matches_codes(self):
        """测试多编码匹配"""
        diag = DiagnosisVar(
            diagnosis_code="I21.000",
            diagnosis_name="ST段抬高型心肌梗死"
        )
        codes = ["I21.000", "I21.001", "I21.002", "I21.003"]
        assert diag.matches_codes(codes) is True
        assert diag.matches_codes(["I21.100", "I21.200"]) is False

    def test_serialization(self):
        """测试序列化/反序列化"""
        diag = DiagnosisVar(
            diagnosis_code="I21.000",
            diagnosis_name="ST段抬高型心肌梗死",
            diagnosis_type=DiagnosisType.PRIMARY
        )
        data = diag.to_dict()
        assert data["diagnosis_code"] == "I21.000"
        assert data["diagnosis_type"] == "primary"

        restored = DiagnosisVar.from_dict(data)
        assert restored.diagnosis_code == diag.diagnosis_code
        assert restored.diagnosis_type == diag.diagnosis_type


class TestFactoryFunctions:
    """测试工厂函数"""

    def test_create_patient_state_from_lab_numeric(self):
        """测试从检验结果创建数值型变量"""
        var = create_patient_state_from_lab("eGFR", 30.0, "ml/min/1.73m²")
        assert var.name == "eGFR"
        assert var.value == 30.0
        assert var.var_type == VarType.NUMERIC
        assert var.unit == "ml/min/1.73m²"

    def test_create_patient_state_from_lab_string_numeric(self):
        """测试从字符串数值创建变量"""
        var = create_patient_state_from_lab("eGFR", "30.0", "ml/min/1.73m²")
        assert var.var_type == VarType.NUMERIC

    def test_create_patient_state_from_lab_categorical(self):
        """测试从非数值创建分类型变量"""
        var = create_patient_state_from_lab("血型", "A")
        assert var.var_type == VarType.CATEGORICAL

    def test_create_order_from_dict(self):
        """测试从字典创建医嘱"""
        data = {
            "order_id": "ORD001",
            "drug_code": "D001",
            "drug_name": "二甲双胍",
            "dosage": "500.0",
            "dosage_unit": "mg",
            "route": "口服"
        }
        order = create_order_from_dict(data)
        assert order.order_id == "ORD001"
        assert order.dosage == 500.0

    def test_create_diagnosis_from_dict(self):
        """测试从字典创建诊断"""
        data = {
            "diagnosis_code": "I21.000",
            "diagnosis_name": "ST段抬高型心肌梗死",
            "diagnosis_type": "primary"
        }
        diag = create_diagnosis_from_dict(data)
        assert diag.diagnosis_code == "I21.000"
        assert diag.diagnosis_type == DiagnosisType.PRIMARY


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
