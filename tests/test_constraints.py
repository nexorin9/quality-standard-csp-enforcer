"""
CSP 约束类型类单元测试

测试三种约束类型：
- MedicationContraindicationConstraint: 用药禁忌
- DosageLimitConstraint: 剂量上限
- LabValueConflictConstraint: 检验值冲突
"""

import pytest
from src.core.constraints import (
    Constraint, ConstraintType, Severity,
    LabCondition, RequiredConditions,
    MedicationContraindicationConstraint,
    DosageLimitConstraint,
    LabValueConflictConstraint,
    create_constraint_from_dict
)
from src.core.variables import (
    PatientStateVar, OrderVar, DiagnosisVar,
    VarType, DiagnosisType
)


class TestLabCondition:
    """测试 LabCondition 检验条件类"""

    def test_lab_condition_less_than(self):
        """测试小于比较"""
        lab_var = PatientStateVar("eGFR", 25, VarType.NUMERIC)
        patient_state = {"eGFR": lab_var}

        condition = LabCondition("eGFR", 30, "<")
        assert condition.evaluate(patient_state) is True

        condition = LabCondition("eGFR", 20, "<")
        assert condition.evaluate(patient_state) is False

    def test_lab_condition_greater_than(self):
        """测试大于比较"""
        lab_var = PatientStateVar("血钾", 4.0, VarType.NUMERIC)
        patient_state = {"血钾": lab_var}

        condition = LabCondition("血钾", 3.5, ">")
        assert condition.evaluate(patient_state) is True

    def test_lab_condition_missing_variable(self):
        """测试缺失变量时返回False"""
        patient_state = {}
        condition = LabCondition("eGFR", 30, "<")
        assert condition.evaluate(patient_state) is False

    def test_lab_condition_non_numeric_value(self):
        """测试非数值型变量返回False"""
        lab_var = PatientStateVar("血型", "A", VarType.CATEGORICAL)
        patient_state = {"血型": lab_var}

        condition = LabCondition("血型", 30, "<")
        assert condition.evaluate(patient_state) is False

    def test_lab_condition_serialization(self):
        """测试序列化/反序列化"""
        condition = LabCondition("eGFR", 30, "<")
        data = condition.to_dict()
        restored = LabCondition.from_dict(data)

        assert restored.lab_test_name == "eGFR"
        assert restored.threshold == 30
        assert restored.comparison_op == "<"


class TestRequiredConditions:
    """测试 RequiredConditions 必需条件类"""

    def test_diagnosis_satisfied(self):
        """测试诊断条件满足"""
        conditions = RequiredConditions(
            diagnosis_codes=["I21.000", "I21.001"]
        )
        diagnoses = [
            DiagnosisVar("I21.000", "ST段抬高型心肌梗死", DiagnosisType.PRIMARY)
        ]
        assert conditions.is_diagnosis_satisfied(diagnoses) is True

    def test_diagnosis_not_satisfied(self):
        """测试诊断条件不满足"""
        conditions = RequiredConditions(
            diagnosis_codes=["I21.000", "I21.001"]
        )
        diagnoses = [
            DiagnosisVar("E11.900", "2型糖尿病", DiagnosisType.PRIMARY)
        ]
        assert conditions.is_diagnosis_satisfied(diagnoses) is False

    def test_diagnosis_empty_codes(self):
        """测试无诊断编码时默认满足"""
        conditions = RequiredConditions()
        diagnoses = [
            DiagnosisVar("E11.900", "2型糖尿病", DiagnosisType.PRIMARY)
        ]
        assert conditions.is_diagnosis_satisfied(diagnoses) is True

    def test_lab_satisfied(self):
        """测试检验条件满足"""
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC)
        }
        conditions = RequiredConditions(
            lab_conditions=[LabCondition("eGFR", 30, "<")]
        )
        assert conditions.is_lab_satisfied(patient_state) is True

    def test_lab_not_satisfied(self):
        """测试检验条件不满足"""
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 35, VarType.NUMERIC)
        }
        conditions = RequiredConditions(
            lab_conditions=[LabCondition("eGFR", 30, "<")]
        )
        assert conditions.is_lab_satisfied(patient_state) is False


class TestMedicationContraindicationConstraint:
    """测试用药禁忌约束"""

    def test_medication_contraindication_violated(self):
        """测试用药禁忌触发"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="eGFR<30时禁用二甲双胍",
            forbidden_items=["二甲双胍"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("eGFR", 30, "<")]
            ),
            recommendations=["使用胰岛素替代"]
        )

        orders = [
            OrderVar("O001", "A001", "二甲双胍", 500, "mg", "口服")
        ]
        diagnoses = []
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC)
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert "二甲双胍" in items

    def test_medication_contraindication_not_violated(self):
        """测试无违规（药品不匹配）"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="eGFR<30时禁用二甲双胍",
            forbidden_items=["二甲双胍"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("eGFR", 30, "<")]
            )
        )

        orders = [
            OrderVar("O001", "A001", "胰岛素", 10, "IU", "皮下")
        ]
        diagnoses = []
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC)
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False
        assert items == []

    def test_medication_contraindication_condition_not_met(self):
        """测试条件不满足时约束未激活"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="eGFR<30时禁用二甲双胍",
            forbidden_items=["二甲双胍"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("eGFR", 30, "<")]
            )
        )

        orders = [
            OrderVar("O001", "A001", "二甲双胍", 500, "mg", "口服")
        ]
        diagnoses = []
        # eGFR = 35，不满足 < 30 的条件
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 35, VarType.NUMERIC)
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False
        assert items == []

    def test_medication_contraindication_no_condition(self):
        """测试无条件约束（始终激活）"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="NSTEMI禁用溶栓",
            forbidden_items=["rt-PA", "阿替普酶", "尿激酶"]
        )

        orders = [
            OrderVar("O001", "A001", "rt-PA", 100, "mg", "静脉")
        ]
        diagnoses = []
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert "rt-PA" in items


class TestDosageLimitConstraint:
    """测试剂量上限约束"""

    def test_dosage_limit_violated(self):
        """测试超过剂量上限"""
        constraint = DosageLimitConstraint(
            constraint_id="TEST-002",
            severity=Severity.MAJOR,
            description="呋塞米最大日剂量200mg",
            forbidden_items=["呋塞米"],
            max_daily_dose=200,
            dose_unit="mg",
            time_window_hours=24
        )

        orders = [
            OrderVar("O001", "A001", "呋塞米", 100, "mg", "静脉"),
            OrderVar("O002", "A001", "呋塞米", 120, "mg", "静脉")  # 总计220mg
        ]
        diagnoses = []
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert len(items) == 1

    def test_dosage_limit_within_limit(self):
        """测试剂量在限制内"""
        constraint = DosageLimitConstraint(
            constraint_id="TEST-002",
            severity=Severity.MAJOR,
            description="呋塞米最大日剂量200mg",
            forbidden_items=["呋塞米"],
            max_daily_dose=200,
            dose_unit="mg",
            time_window_hours=24
        )

        orders = [
            OrderVar("O001", "A001", "呋塞米", 100, "mg", "静脉"),
            OrderVar("O002", "A001", "呋塞米", 80, "mg", "静脉")  # 总计180mg
        ]
        diagnoses = []
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False
        assert items == []

    def test_dosage_limit_different_drug(self):
        """测试不同药品不受同一约束限制"""
        constraint = DosageLimitConstraint(
            constraint_id="TEST-002",
            severity=Severity.MAJOR,
            description="呋塞米最大日剂量200mg",
            forbidden_items=["呋塞米"],
            max_daily_dose=200,
            dose_unit="mg",
            time_window_hours=24
        )

        orders = [
            OrderVar("O001", "A001", "托拉塞米", 100, "mg", "静脉")
        ]
        diagnoses = []
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False

    def test_dosage_limit_at_threshold(self):
        """测试剂量恰好在阈值"""
        constraint = DosageLimitConstraint(
            constraint_id="TEST-002",
            severity=Severity.MAJOR,
            description="呋塞米最大日剂量200mg",
            forbidden_items=["呋塞米"],
            max_daily_dose=200,
            dose_unit="mg",
            time_window_hours=24
        )

        orders = [
            OrderVar("O001", "A001", "呋塞米", 200, "mg", "静脉")  # 恰好200mg
        ]
        diagnoses = []
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False  # 不超过，不违规


class TestLabValueConflictConstraint:
    """测试检验值冲突约束"""

    def test_lab_conflict_violated(self):
        """测试检验值冲突触发"""
        constraint = LabValueConflictConstraint(
            constraint_id="TEST-003",
            severity=Severity.MAJOR,
            description="血钾<3.5时禁用洋地黄",
            forbidden_items=["地高辛", "毛花苷C"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("血钾", 3.5, "<")]
            )
        )

        orders = [
            OrderVar("O001", "A001", "地高辛", 0.125, "mg", "口服")
        ]
        diagnoses = []
        patient_state = {
            "血钾": PatientStateVar("血钾", 3.0, VarType.NUMERIC, "mmol/L")
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert "地高辛" in items

    def test_lab_conflict_not_violated(self):
        """测试检验值正常时不冲突"""
        constraint = LabValueConflictConstraint(
            constraint_id="TEST-003",
            severity=Severity.MAJOR,
            description="血钾<3.5时禁用洋地黄",
            forbidden_items=["地高辛", "毛花苷C"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("血钾", 3.5, "<")]
            )
        )

        orders = [
            OrderVar("O001", "A001", "地高辛", 0.125, "mg", "口服")
        ]
        diagnoses = []
        # 血钾正常 = 4.5
        patient_state = {
            "血钾": PatientStateVar("血钾", 4.5, VarType.NUMERIC, "mmol/L")
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is False


class TestConstraintSerialization:
    """测试约束序列化"""

    def test_medication_constraint_serialization(self):
        """测试用药禁忌约束序列化"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="测试约束",
            forbidden_items=["二甲双胍"],
            required_conditions=RequiredConditions(
                diagnosis_codes=["E11.900"]
            ),
            applicable_drugs=["胰岛素"],
            recommendations=["使用胰岛素"]
        )

        data = constraint.to_dict()
        restored = create_constraint_from_dict(data)

        assert restored.constraint_id == "TEST-001"
        assert restored.constraint_type == ConstraintType.MEDICATION_CONTRAINDICATION
        assert restored.severity == Severity.CRITICAL
        assert "二甲双胍" in restored.forbidden_items

    def test_dosage_constraint_serialization(self):
        """测试剂量限制约束序列化"""
        constraint = DosageLimitConstraint(
            constraint_id="TEST-002",
            severity=Severity.MAJOR,
            description="呋塞米最大剂量",
            forbidden_items=["呋塞米"],
            max_daily_dose=200,
            dose_unit="mg",
            time_window_hours=24
        )

        data = constraint.to_dict()
        restored = create_constraint_from_dict(data)

        assert restored.constraint_id == "TEST-002"
        assert restored.constraint_type == ConstraintType.DOSAGE_LIMIT
        assert restored.max_daily_dose == 200
        assert restored.dose_unit == "mg"

    def test_lab_conflict_constraint_serialization(self):
        """测试检验值冲突约束序列化"""
        constraint = LabValueConflictConstraint(
            constraint_id="TEST-003",
            severity=Severity.WARNING,
            description="SGLT-2与低eGFR冲突",
            forbidden_items=["恩格列净"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("eGFR", 25, "<")]
            )
        )

        data = constraint.to_dict()
        restored = create_constraint_from_dict(data)

        assert restored.constraint_id == "TEST-003"
        assert restored.constraint_type == ConstraintType.LAB_VALUE_CONFLICT
        assert restored.severity == Severity.WARNING


class TestConstraintIntegration:
    """测试约束集成场景"""

    def test_stemi_anticoagulation_contraindication(self):
        """
        测试 STEMI 急性期禁用口服抗凝药与双联抗血小板同时联用

        场景：STEMI 患者同时开具了华法林和阿司匹林+氯吡格雷
        """
        constraint = MedicationContraindicationConstraint(
            constraint_id="STEMI-001",
            severity=Severity.CRITICAL,
            description="STEMI急性期禁用口服抗凝药与双联抗血小板同时联用",
            forbidden_items=["华法林", "利伐沙班", "达比加群", "阿哌沙班", "艾多沙班"],
            required_conditions=RequiredConditions(
                diagnosis_codes=["I21.000", "I21.001", "I21.002", "I21.003"]
            ),
            applicable_drugs=["阿司匹林", "氯吡格雷", "替格瑞洛"],
            recommendations=["STEMI急性期优选双联抗血小板治疗"]
        )

        orders = [
            OrderVar("O001", "A001", "华法林", 3, "mg", "口服"),
            OrderVar("O002", "A002", "阿司匹林", 100, "mg", "口服"),
            OrderVar("O003", "A003", "氯吡格雷", 75, "mg", "口服")
        ]
        diagnoses = [
            DiagnosisVar("I21.000", "ST段抬高型心肌梗死", DiagnosisType.PRIMARY)
        ]
        patient_state = {}

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert "华法林" in items

    def test_dm_metformin_contraindication(self):
        """
        测试 eGFR<30时禁用二甲双胍

        场景：糖尿病患者 eGFR=25，开具了二甲双胍
        """
        constraint = MedicationContraindicationConstraint(
            constraint_id="DM-001",
            severity=Severity.CRITICAL,
            description="eGFR<30ml/min/1.73m²的糖尿病患者禁用二甲双胍",
            forbidden_items=["二甲双胍", "二甲双胍格列本脲", "吡格列酮二甲双胍"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("eGFR", 30, "<")]
            ),
            applicable_drugs=["胰岛素", "利格列汀"],
            recommendations=["eGFR<30禁用二甲双胍"]
        )

        orders = [
            OrderVar("O001", "A001", "二甲双胍", 500, "mg", "口服")
        ]
        diagnoses = [
            DiagnosisVar("E11.900", "2型糖尿病", DiagnosisType.PRIMARY)
        ]
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC, "ml/min/1.73m²")
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True

    def test_hf_digoxin_hypokalemia_contraindication(self):
        """
        测试 心衰患者低钾时禁用洋地黄

        场景：心衰患者血钾=3.0，开具了地高辛
        """
        constraint = MedicationContraindicationConstraint(
            constraint_id="HF-001",
            severity=Severity.CRITICAL,
            description="心力衰竭患者急性加重期合并低钾血症时禁用洋地黄",
            forbidden_items=["地高辛", "毛花苷C", "去乙酰毛花苷"],
            required_conditions=RequiredConditions(
                lab_conditions=[LabCondition("血钾", 3.5, "<")]
            ),
            applicable_drugs=["多巴酚丁胺", "米力农", "左西孟旦"],
            recommendations=["先纠正低钾血症"]
        )

        orders = [
            OrderVar("O001", "A001", "地高辛", 0.125, "mg", "口服")
        ]
        diagnoses = [
            DiagnosisVar("I50.900", "心力衰竭", DiagnosisType.PRIMARY)
        ]
        patient_state = {
            "血钾": PatientStateVar("血钾", 3.0, VarType.NUMERIC, "mmol/L")
        }

        violated, items = constraint.apply(orders, diagnoses, patient_state)
        assert violated is True
        assert "地高辛" in items


if __name__ == "__main__":
    pytest.main([__file__, "-v"])