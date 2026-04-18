"""
CSP 求解器单元测试

测试 Solver 类的核心功能：
- 规则加载
- 单条医嘱验证
- 批量验证
"""

import json
import pytest
import os
from pathlib import Path

from src.core.solver import Solver, ViolationResult, create_solver_from_rules
from src.core.variables import (
    PatientStateVar, OrderVar, DiagnosisVar, VarType, DiagnosisType,
    create_patient_state_from_lab, create_order_from_dict, create_diagnosis_from_dict
)
from src.core.constraints import (
    Constraint, ConstraintType, Severity,
    MedicationContraindicationConstraint, DosageLimitConstraint, LabValueConflictConstraint,
    LabCondition, RequiredConditions
)


# 获取测试用规则文件路径
TEST_RULES_FILE = str(Path(__file__).parent.parent / "rules" / "single_disease_qc_rules.json")


class TestSolverInit:
    """Solver 初始化测试"""

    def test_init_empty(self):
        """测试空初始化"""
        solver = Solver()
        assert solver.get_all_constraints() == []
        assert solver._problem is None

    def test_init_with_rules_file(self):
        """测试从文件加载规则"""
        if os.path.exists(TEST_RULES_FILE):
            solver = Solver(TEST_RULES_FILE)
            constraints = solver.get_all_constraints()
            assert len(constraints) > 0


class TestConstraintLoading:
    """约束加载测试"""

    def test_load_rules(self):
        """测试规则文件加载"""
        if not os.path.exists(TEST_RULES_FILE):
            pytest.skip("规则文件不存在")

        solver = Solver()
        solver.load_rules(TEST_RULES_FILE)

        constraints = solver.get_all_constraints()
        assert len(constraints) > 0

        # 验证约束类型
        types_found = set(c.constraint_type for c in constraints)
        assert ConstraintType.MEDICATION_CONTRAINDICATION in types_found
        assert ConstraintType.DOSAGE_LIMIT in types_found
        assert ConstraintType.LAB_VALUE_CONFLICT in types_found

    def test_get_constraints_by_disease(self):
        """测试按病种获取约束"""
        if not os.path.exists(TEST_RULES_FILE):
            pytest.skip("规则文件不存在")

        solver = Solver(TEST_RULES_FILE)

        # STEMI 约束
        stemi_constraints = solver.get_constraints_by_disease("I21.000")
        assert len(stemi_constraints) >= 2

        # 糖尿病约束
        dm_constraints = solver.get_constraints_by_disease("E11.900")
        assert len(dm_constraints) >= 3


class TestVerifyOrder:
    """单条医嘱验证测试"""

    def setup_method(self):
        """每个测试方法前的准备工作"""
        if os.path.exists(TEST_RULES_FILE):
            self.solver = Solver(TEST_RULES_FILE)
        else:
            self.solver = Solver()

    def test_verify_no_violation(self):
        """测试无违规情况"""
        # 正常状态患者，无违规医嘱
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 90, VarType.NUMERIC, "ml/min/1.73m²"),
            "血钾": PatientStateVar("血钾", 4.0, VarType.NUMERIC, "mmol/L")
        }

        orders = [
            OrderVar("O001", "D001", "阿司匹林", 100, "mg", "口服",
                     "心内科", "张医生", "2026-04-18 08:00")
        ]

        diagnoses = [
            DiagnosisVar("I21.000", "ST段抬高型心肌梗死", DiagnosisType.PRIMARY)
        ]

        violations = self.solver.verify_order(
            patient_state, orders, diagnoses, "I21.000", "P001"
        )

        # 正常剂量阿司匹林不违反STEMI约束
        assert len(violations) == 0

    def test_verify_medication_contraindication(self):
        """测试用药禁忌检测"""
        # eGFR < 30，糖尿病患者使用二甲双胍
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC, "ml/min/1.73m²")
        }

        orders = [
            OrderVar("O001", "D001", "二甲双胍", 500, "mg", "口服",
                     "内分泌科", "李医生", "2026-04-18 08:00")
        ]

        diagnoses = [
            DiagnosisVar("E11.900", "2型糖尿病", DiagnosisType.PRIMARY)
        ]

        violations = self.solver.verify_order(
            patient_state, orders, diagnoses, "E11.900", "P002"
        )

        assert len(violations) > 0
        # 找到二甲双胍禁忌
        found = False
        for v in violations:
            if v.constraint.constraint_id == "DM-001":
                assert "二甲双胍" in v.violated_items
                found = True
        assert found, "DM-001 约束应被触发"

    def test_verify_dosage_limit(self):
        """测试剂量上限检测"""
        # STEMI 患者使用替罗非班超剂量
        patient_state = {}

        orders = [
            OrderVar("O001", "D001", "替罗非班", 0.5, "mg/kg", "静脉",
                     "心内科", "王医生", "2026-04-18 08:00")
        ]

        diagnoses = [
            DiagnosisVar("I21.000", "ST段抬高型心肌梗死", DiagnosisType.PRIMARY)
        ]

        violations = self.solver.verify_order(
            patient_state, orders, diagnoses, "I21.000", "P003"
        )

        assert len(violations) > 0
        found = False
        for v in violations:
            if v.constraint.constraint_id == "STEMI-002":
                found = True
        assert found, "STEMI-002 剂量上限约束应被触发"

    def test_verify_lab_value_conflict(self):
        """测试检验值冲突检测"""
        # 心衰患者低血钾使用洋地黄
        patient_state = {
            "血钾": PatientStateVar("血钾", 3.0, VarType.NUMERIC, "mmol/L")
        }

        orders = [
            OrderVar("O001", "D001", "地高辛", 0.25, "mg", "口服",
                     "心内科", "赵医生", "2026-04-18 08:00")
        ]

        diagnoses = [
            DiagnosisVar("I50.900", "心力衰竭", DiagnosisType.PRIMARY)
        ]

        violations = self.solver.verify_order(
            patient_state, orders, diagnoses, "I50.900", "P004"
        )

        assert len(violations) > 0
        found = False
        for v in violations:
            if v.constraint.constraint_id == "HF-001":
                assert "地高辛" in v.violated_items
                found = True
        assert found, "HF-001 约束应被触发"

    def test_verify_no_matching_disease(self):
        """测试无匹配病种约束时无违规"""
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 25, VarType.NUMERIC)
        }

        orders = [
            OrderVar("O001", "D001", "二甲双胍", 500, "mg", "口服")
        ]

        diagnoses = [
            DiagnosisVar("J18.900", "肺炎", DiagnosisType.PRIMARY)
        ]

        # 使用不相关病种
        violations = self.solver.verify_order(
            patient_state, orders, diagnoses, "J18.900", "P005"
        )

        assert len(violations) == 0


class TestVerifyBatch:
    """批量验证测试"""

    def setup_method(self):
        """每个测试方法前的准备工作"""
        if os.path.exists(TEST_RULES_FILE):
            self.solver = Solver(TEST_RULES_FILE)
        else:
            self.solver = Solver()

    def test_batch_verify_empty(self):
        """测试空批量验证"""
        results = self.solver.verify_batch([])
        assert results["total_records"] == 0
        assert results["records_with_violations"] == 0

    def test_batch_verify_multiple_records(self):
        """测试多记录批量验证"""
        patient_records = [
            {
                "patient_id": "P001",
                "disease_code": "E11.900",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病",
                     "diagnosis_type": "primary"}
                ],
                "orders": [
                    {"order_id": "O001", "drug_code": "D001", "drug_name": "二甲双胍",
                     "dosage": 500, "dosage_unit": "mg", "route": "口服"}
                ],
                "lab_results": {
                    "eGFR": {"value": 25, "unit": "ml/min/1.73m²"}
                }
            },
            {
                "patient_id": "P002",
                "disease_code": "E11.900",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病",
                     "diagnosis_type": "primary"}
                ],
                "orders": [
                    {"order_id": "O002", "drug_code": "D002", "drug_name": "胰岛素",
                     "dosage": 20, "dosage_unit": "IU", "route": "皮下"}
                ],
                "lab_results": {
                    "eGFR": {"value": 90, "unit": "ml/min/1.73m²"}
                }
            }
        ]

        results = self.solver.verify_batch(patient_records)

        assert results["total_records"] == 2
        assert results["records_with_violations"] == 1  # 只有P001违规
        assert results["total_violations"] >= 1

    def test_batch_verify_statistics(self):
        """测试批量验证统计"""
        patient_records = [
            {
                "patient_id": "P001",
                "disease_code": "E11.900",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病",
                     "diagnosis_type": "primary"}
                ],
                "orders": [
                    {"order_id": "O001", "drug_code": "D001", "drug_name": "二甲双胍",
                     "dosage": 500, "dosage_unit": "mg", "route": "口服"}
                ],
                "lab_results": {"eGFR": {"value": 25}}
            }
        ]

        results = self.solver.verify_batch(patient_records)

        assert "violations_by_type" in results
        assert "violations_by_severity" in results
        assert "violation_details" in results
        assert len(results["violation_details"]) > 0


class TestViolationResult:
    """违规结果测试"""

    def test_violation_result_to_dict(self):
        """测试 ViolationResult 序列化"""
        constraint = MedicationContraindicationConstraint(
            constraint_id="TEST-001",
            severity=Severity.CRITICAL,
            description="测试禁忌",
            forbidden_items=["药物A"],
            recommendations=["建议使用药物B"]
        )

        violation = ViolationResult(
            constraint=constraint,
            violated_items=["药物A"],
            patient_id="P001",
            disease_code="E11.900"
        )

        result = violation.to_dict()

        assert result["patient_id"] == "P001"
        assert result["constraint_id"] == "TEST-001"
        assert result["severity"] == "critical"
        assert "药物A" in result["violated_items"]
        assert "建议使用药物B" in result["recommendations"]


class TestCSPProblem:
    """CSP 问题构建测试"""

    def test_add_variable(self):
        """测试添加变量"""
        solver = Solver()
        solver.add_variable("eGFR", list(range(0, 151)))

        problem = solver.get_problem()
        assert problem is not None
        solutions = problem.getSolutions()
        assert len(solutions) > 0

    def test_add_constraint(self):
        """测试添加约束"""
        solver = Solver()
        solver.add_variable("eGFR", list(range(0, 151)))

        def eGFR_below_30(eGFR):
            return eGFR < 30

        solver.add_constraint(eGFR_below_30, ["eGFR"])

        problem = solver.get_problem()
        solutions = problem.getSolutions()

        for sol in solutions:
            assert sol["eGFR"] < 30


class TestFactoryFunction:
    """工厂函数测试"""

    def test_create_solver_from_rules(self):
        """测试工厂函数"""
        if not os.path.exists(TEST_RULES_FILE):
            pytest.skip("规则文件不存在")

        solver = create_solver_from_rules(TEST_RULES_FILE)
        assert solver is not None
        assert len(solver.get_all_constraints()) > 0


class TestInActiveConstraint:
    """非激活约束测试"""

    def test_constraint_not_active_no_violation(self):
        """测试约束未激活时不报违规"""
        # eGFR > 30，糖尿病患者使用二甲双胍不违反DM-001
        patient_state = {
            "eGFR": PatientStateVar("eGFR", 50, VarType.NUMERIC, "ml/min/1.73m²")
        }

        orders = [
            OrderVar("O001", "D001", "二甲双胍", 500, "mg", "口服")
        ]

        diagnoses = [
            DiagnosisVar("E11.900", "2型糖尿病", DiagnosisType.PRIMARY)
        ]

        solver = Solver()
        solver.load_rules(TEST_RULES_FILE)

        violations = solver.verify_order(
            patient_state, orders, diagnoses, "E11.900", "P006"
        )

        # DM-001 的条件是 eGFR < 30，当前 eGFR = 50，约束未激活
        dm001_violations = [v for v in violations if v.constraint.constraint_id == "DM-001"]
        assert len(dm001_violations) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
