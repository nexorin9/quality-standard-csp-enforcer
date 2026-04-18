"""
CSP 求解器封装模块

将临床变量映射为CSP变量，将质控规则映射为CSP约束，
提供 verify_order() 和 verify_batch() 方法进行医嘱验证。
"""

import hashlib
import json
import time
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from constraint import Problem, Constraint as CSPConstraint

from .variables import (
    PatientStateVar, OrderVar, DiagnosisVar,
    create_patient_state_from_lab, create_order_from_dict, create_diagnosis_from_dict
)
from .constraints import (
    Constraint, ConstraintType, Severity,
    MedicationContraindicationConstraint, DosageLimitConstraint, LabValueConflictConstraint,
    LabCondition, RequiredConditions
)


def _compute_orders_hash(orders: List[OrderVar]) -> str:
    """
    计算医嘱列表的哈希值

    Args:
        orders: 医嘱列表

    Returns:
        哈希值字符串
    """
    if not orders:
        return "empty"
    order_strs = []
    for o in orders:
        order_strs.append(f"{o.drug_name}|{o.dosage}|{o.dosage_unit}|{o.route}")
    order_strs.sort()
    combined = "|".join(order_strs)
    return hashlib.sha256(combined.encode()).hexdigest()[:16]


def _compute_patient_state_hash(patient_state: Dict[str, PatientStateVar]) -> str:
    """
    计算患者状态的哈希值

    Args:
        patient_state: 患者状态字典

    Returns:
        哈希值字符串
    """
    if not patient_state:
        return "empty"
    state_strs = []
    for name, var in sorted(patient_state.items()):
        state_strs.append(f"{name}|{var.value}|{var.var_type}")
    combined = "|".join(state_strs)
    return hashlib.sha256(combined.encode()).hexdigest()[:16]


@dataclass
class ViolationResult:
    """
    违规结果

    包含违规约束的详细信息。
    """
    constraint: Constraint
    violated_items: List[str]
    patient_id: str
    disease_code: Optional[str] = None

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "patient_id": self.patient_id,
            "disease_code": self.disease_code,
            "constraint_id": self.constraint.constraint_id,
            "constraint_type": self.constraint.constraint_type_name(),
            "severity": self.constraint.severity.value,
            "description": self.constraint.description,
            "violated_items": self.violated_items,
            "recommendations": self.constraint.recommendations
        }


class Solver:
    """
    CSP 质控约束求解器

    将单病种质控规则转化为 CSP 问题，利用 python-constraint
    求解器验证医嘱是否违反约束。

    Attributes:
        rules_file: 规则库文件路径
        _constraints: 已加载的约束列表
        _disease_constraints: 按病种索引的约束字典
        _problem: CSP 问题实例
        _cache: 验证结果缓存
        _cache_ttl: 缓存有效期（秒）
        _cache_enabled: 是否启用缓存
    """

    def __init__(self, rules_file: Optional[str] = None, cache_ttl: int = 300, cache_enabled: bool = True):
        """
        初始化求解器

        Args:
            rules_file: 规则库 JSON 文件路径
            cache_ttl: 缓存有效期（秒），默认300
            cache_enabled: 是否启用缓存，默认True
        """
        self.rules_file = rules_file
        self._constraints: List[Constraint] = []
        self._disease_constraints: Dict[str, List[Constraint]] = {}
        self._problem: Optional[Problem] = None
        self._cache: Dict[str, Tuple[List[ViolationResult], float]] = {}  # key -> (result, timestamp)
        self._cache_ttl = cache_ttl
        self._cache_enabled = cache_enabled

        if rules_file:
            self.load_rules(rules_file)

    def load_rules(self, rules_file: str) -> None:
        """
        从 JSON 文件加载规则库

        Args:
            rules_file: 规则库文件路径
        """
        self.rules_file = rules_file
        with open(rules_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        self._constraints = []
        self._disease_constraints = {}

        for disease in data.get("diseases", []):
            disease_code = disease["disease_code"]
            disease_constraints = []

            for constraint_data in disease.get("constraints", []):
                constraint = Constraint.from_dict(constraint_data)
                self._constraints.append(constraint)
                disease_constraints.append(constraint)

            self._disease_constraints[disease_code] = disease_constraints

    def get_all_constraints(self) -> List[Constraint]:
        """获取所有已加载的约束"""
        return self._constraints

    def get_constraints_by_disease(self, disease_code: str) -> List[Constraint]:
        """
        根据病种编码获取适用的约束

        Args:
            disease_code: ICD-10 病种编码

        Returns:
            约束列表
        """
        return self._disease_constraints.get(disease_code, [])

    def add_variable(self, name: str, domain: Tuple[Any, ...]) -> None:
        """
        将临床变量加入 CSP 问题

        Args:
            name: 变量名
            domain: 变量定义域（元组）
        """
        if self._problem is None:
            self._problem = Problem()

        self._problem.addVariable(name, domain)

    def add_constraint(self, constraint_func, scope_vars: List[str]) -> None:
        """
        将约束加入 CSP 问题

        Args:
            constraint_func: 约束函数
            scope_vars: 约束涉及的变量名列表
        """
        if self._problem is None:
            self._problem = Problem()

        self._problem.addConstraint(constraint_func, scope_vars)

    def solve(self) -> List[Dict]:
        """
        求解 CSP 问题

        Returns:
            所有满足约束的解
        """
        if self._problem is None:
            return []

        try:
            return self._problem.getSolutions()
        except Exception:
            return []

    def _get_cache_key(
        self,
        patient_id: str,
        disease_code: Optional[str],
        orders_hash: str,
        patient_state_hash: str
    ) -> str:
        """
        生成缓存键

        Args:
            patient_id: 患者ID
            disease_code: 病种编码
            orders_hash: 医嘱列表哈希
            patient_state_hash: 患者状态哈希

        Returns:
            缓存键字符串
        """
        return f"{patient_id}|{disease_code or 'NONE'}|{orders_hash}|{patient_state_hash}"

    def _get_cached_result(self, cache_key: str) -> Optional[List[ViolationResult]]:
        """
        获取缓存结果（如果未过期）

        Args:
            cache_key: 缓存键

        Returns:
            缓存的违规结果列表，如果缓存不存在或已过期则返回None
        """
        if not self._cache_enabled or cache_key not in self._cache:
            return None

        result, timestamp = self._cache[cache_key]
        if time.time() - timestamp > self._cache_ttl:
            # 缓存已过期
            del self._cache[cache_key]
            return None

        return result

    def _set_cached_result(self, cache_key: str, result: List[ViolationResult]) -> None:
        """
        设置缓存结果

        Args:
            cache_key: 缓存键
            result: 违规结果列表
        """
        if self._cache_enabled:
            self._cache[cache_key] = (result, time.time())

    def clear_cache(self) -> None:
        """清空缓存"""
        self._cache.clear()

    def get_cache_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计信息

        Returns:
            缓存统计字典
        """
        total_entries = len(self._cache)
        current_time = time.time()
        expired_entries = sum(
            1 for _, (_, timestamp) in self._cache.items()
            if current_time - timestamp > self._cache_ttl
        )

        return {
            "enabled": self._cache_enabled,
            "ttl": self._cache_ttl,
            "total_entries": total_entries,
            "active_entries": total_entries - expired_entries,
            "expired_entries": expired_entries
        }

    def enable_cache(self) -> None:
        """启用缓存"""
        self._cache_enabled = True

    def disable_cache(self) -> None:
        """禁用缓存"""
        self._cache_enabled = False

    def set_cache_ttl(self, ttl: int) -> None:
        """
        设置缓存TTL

        Args:
            ttl: 缓存有效期（秒）
        """
        self._cache_ttl = max(0, ttl)

    def verify_order(
        self,
        patient_state: Dict[str, PatientStateVar],
        orders: List[OrderVar],
        diagnoses: List[DiagnosisVar],
        disease_code: Optional[str] = None,
        patient_id: str = "UNKNOWN"
    ) -> List[ViolationResult]:
        """
        验证单条医嘱是否违反约束

        Args:
            patient_state: 患者状态变量字典 {变量名: PatientStateVar}
            orders: 医嘱列表
            diagnoses: 诊断列表
            disease_code: 病种编码（用于筛选适用约束）
            patient_id: 患者ID

        Returns:
            违规结果列表
        """
        # 计算缓存键
        orders_hash = _compute_orders_hash(orders)
        patient_state_hash = _compute_patient_state_hash(patient_state)
        cache_key = self._get_cache_key(patient_id, disease_code, orders_hash, patient_state_hash)

        # 尝试从缓存获取
        cached_result = self._get_cached_result(cache_key)
        if cached_result is not None:
            return cached_result

        # 执行验证
        violations: List[ViolationResult] = []

        # 选择要检查的约束
        if disease_code:
            constraints_to_check = self.get_constraints_by_disease(disease_code)
        else:
            constraints_to_check = self._constraints

        # 遍历每个约束进行检查
        for constraint in constraints_to_check:
            is_violated, violated_items = constraint.apply(
                orders, diagnoses, patient_state
            )

            if is_violated:
                violations.append(ViolationResult(
                    constraint=constraint,
                    violated_items=violated_items,
                    patient_id=patient_id,
                    disease_code=disease_code
                ))

        # 缓存结果
        self._set_cached_result(cache_key, violations)

        return violations

    def verify_batch(
        self,
        patient_records: List[Dict],
        disease_code: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        批量验证患者记录

        Args:
            patient_records: 患者记录列表，每条记录包含:
                - patient_id: 患者ID
                - diagnoses: 诊断列表
                - orders: 医嘱列表
                - lab_results: 检验结果字典
                - disease_code: 病种编码（可选）
            disease_code: 病种编码（可选，用于过滤）

        Returns:
            批量验证结果汇总
        """
        results = {
            "total_records": len(patient_records),
            "records_with_violations": 0,
            "total_violations": 0,
            "violations_by_type": {},
            "violations_by_severity": {},
            "violations_by_disease": {},
            "violation_details": []
        }

        for record in patient_records:
            patient_id = record.get("patient_id", "UNKNOWN")

            # 构建患者状态
            patient_state: Dict[str, PatientStateVar] = {}
            for lab_name, lab_value in record.get("lab_results", {}).items():
                if isinstance(lab_value, dict):
                    patient_state[lab_name] = create_patient_state_from_lab(
                        lab_name,
                        lab_value.get("value"),
                        lab_value.get("unit")
                    )
                else:
                    patient_state[lab_name] = create_patient_state_from_lab(
                        lab_name, lab_value
                    )

            # 构建诊断列表
            diagnoses = [
                create_diagnosis_from_dict(d)
                for d in record.get("diagnoses", [])
            ]

            # 构建医嘱列表
            orders = [
                create_order_from_dict(o)
                for o in record.get("orders", [])
            ]

            # 获取病种编码
            rec_disease_code = record.get("disease_code", disease_code)

            # 执行验证
            violations = self.verify_order(
                patient_state=patient_state,
                orders=orders,
                diagnoses=diagnoses,
                disease_code=rec_disease_code,
                patient_id=patient_id
            )

            if violations:
                results["records_with_violations"] += 1
                results["total_violations"] += len(violations)

                # 记录详情
                for v in violations:
                    results["violation_details"].append(v.to_dict())

                    # 按类型统计
                    ctype = v.constraint.constraint_type_name()
                    results["violations_by_type"][ctype] = (
                        results["violations_by_type"].get(ctype, 0) + 1
                    )

                    # 按严重程度统计
                    severity = v.constraint.severity.value
                    results["violations_by_severity"][severity] = (
                        results["violations_by_severity"].get(severity, 0) + 1
                    )

                    # 按病种统计
                    if v.disease_code:
                        results["violations_by_disease"][v.disease_code] = (
                            results["violations_by_disease"].get(v.disease_code, 0) + 1
                        )

        return results

    def get_problem(self) -> Optional[Problem]:
        """获取 CSP 问题实例"""
        return self._problem


def create_solver_from_rules(rules_file: str) -> Solver:
    """
    工厂函数：从规则文件创建求解器

    Args:
        rules_file: 规则库 JSON 文件路径

    Returns:
        Solver 实例
    """
    return Solver(rules_file=rules_file)
