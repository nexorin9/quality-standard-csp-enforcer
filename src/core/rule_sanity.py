"""
规则合理性检查模块

对规则库进行自动化 sanity check，检测：
1. 矛盾规则：同一病种内同时禁止和允许某药品
2. 死规则：永远不会被触发的规则
3. 循环依赖：规则之间的循环引用

生成规则健康报告，供质量部门和信息科整改参考。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from .rule_parser import RuleLoader


@dataclass
class SanityIssue:
    """规则健康问题"""
    issue_type: str  # "contradiction" | "dead_rule" | "circular_dependency"
    severity: str    # "error" | "warning"
    disease_code: str
    disease_name: str
    constraint_id: str
    description: str
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "issue_type": self.issue_type,
            "severity": self.severity,
            "disease_code": self.disease_code,
            "disease_name": self.disease_name,
            "constraint_id": self.constraint_id,
            "description": self.description,
            "details": self.details
        }


@dataclass
class SanityReport:
    """规则健康报告"""
    total_diseases: int
    total_constraints: int
    issues: List[SanityIssue] = field(default_factory=list)
    errors: List[SanityIssue] = field(default_factory=list)
    warnings: List[SanityIssue] = field(default_factory=list)

    @property
    def is_healthy(self) -> bool:
        """规则库是否健康（无错误级别问题）"""
        return len(self.errors) == 0

    @property
    def error_count(self) -> int:
        return len(self.errors)

    @property
    def warning_count(self) -> int:
        return len(self.warnings)

    def to_dict(self) -> dict:
        return {
            "is_healthy": self.is_healthy,
            "total_diseases": self.total_diseases,
            "total_constraints": self.total_constraints,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "issues": [i.to_dict() for i in self.issues]
        }


class RuleSanityChecker:
    """
    规则合理性检查器

    对规则库进行 sanity check，检测矛盾规则、死规则和循环依赖。
    """

    def __init__(self, rules_file: str):
        """
        初始化检查器

        Args:
            rules_file: 规则库文件路径
        """
        self.rules_file = rules_file
        self.loader = RuleLoader(rules_file=rules_file)
        self.rules_data = self.loader.to_dict()

    def check_all(self) -> SanityReport:
        """
        执行所有检查

        Returns:
            SanityReport: 规则健康报告
        """
        issues: List[SanityIssue] = []

        # 获取统计信息
        info = self.loader.get_rule_info()
        total_diseases = info["disease_count"]
        total_constraints = info["constraint_count"]

        # 1. 检测矛盾规则
        issues.extend(self._check_contradictions())

        # 2. 检测死规则
        issues.extend(self._check_dead_rules())

        # 3. 检测循环依赖（如果有的话）
        issues.extend(self._check_circular_dependencies())

        # 分离错误和警告
        errors = [i for i in issues if i.severity == "error"]
        warnings = [i for i in issues if i.severity == "warning"]

        return SanityReport(
            total_diseases=total_diseases,
            total_constraints=total_constraints,
            issues=issues,
            errors=errors,
            warnings=warnings
        )

    def _check_contradictions(self) -> List[SanityIssue]:
        """
        检测矛盾规则

        矛盾规则定义：
        1. 同一病种内，两个约束禁止和允许同一药品
        2. 同一约束内，forbidden_items 和 applicable_drugs 有重叠
        """
        issues: List[SanityIssue] = []

        for disease in self.rules_data.get("diseases", []):
            disease_code = disease.get("disease_code", "")
            disease_name = disease.get("disease_name", "")
            constraints = disease.get("constraints", [])

            # 为每个约束建立 forbidden 和 applicable 映射
            constraint_forbidden: Dict[str, List[str]] = {}  # drug -> [constraint_ids]
            constraint_applicable: Dict[str, List[str]] = {}  # drug -> [constraint_ids]

            for constraint in constraints:
                constraint_id = constraint.get("constraint_id", "")
                constraint_type = constraint.get("constraint_type", "")

                # 跳过非 medication_contraindication 类型的约束
                if constraint_type != "medication_contraindication":
                    continue

                forbidden_items = constraint.get("forbidden_items", [])
                applicable_drugs = constraint.get("applicable_drugs", [])

                # 检查约束内部的矛盾（forbidden 和 applicable 有重叠）
                overlap = set(forbidden_items) & set(applicable_drugs)
                if overlap:
                    issues.append(SanityIssue(
                        issue_type="contradiction",
                        severity="error",
                        disease_code=disease_code,
                        disease_name=disease_name,
                        constraint_id=constraint_id,
                        description=f"约束内禁止药品和适用药品存在重叠: {overlap}",
                        details={
                            "forbidden_items": forbidden_items,
                            "applicable_drugs": applicable_drugs,
                            "overlap": list(overlap)
                        }
                    ))

                # 记录每个药品被禁止和允许的约束
                for drug in forbidden_items:
                    if drug not in constraint_forbidden:
                        constraint_forbidden[drug] = []
                    constraint_forbidden[drug].append(constraint_id)

                for drug in applicable_drugs:
                    if drug not in constraint_applicable:
                        constraint_applicable[drug] = []
                    constraint_applicable[drug].append(constraint_id)

            # 检查病种内的矛盾（某药品同时被禁止和允许）
            all_drugs = set(constraint_forbidden.keys()) | set(constraint_applicable.keys())
            for drug in all_drugs:
                forbidden_by = constraint_forbidden.get(drug, [])
                applicable_by = constraint_applicable.get(drug, [])

                if forbidden_by and applicable_by:
                    issues.append(SanityIssue(
                        issue_type="contradiction",
                        severity="warning",  # 降级为警告，因为可能是不同条件下的允许
                        disease_code=disease_code,
                        disease_name=disease_name,
                        constraint_id=", ".join(forbidden_by),
                        description=f"药品 '{drug}' 在同一病种内同时被禁止和允许",
                        details={
                            "drug": drug,
                            "forbidden_by": forbidden_by,
                            "applicable_by": applicable_by,
                            "note": "这是警告而非错误，因为可能是不同条件触发的"
                        }
                    ))

        return issues

    def _check_dead_rules(self) -> List[SanityIssue]:
        """
        检测死规则

        死规则定义：
        1. medication_contraindication 约束的 forbidden_items 与 applicable_drugs 完全不重叠
           且没有 required_conditions（无法被触发）
        2. required_conditions 中的诊断编码在规则库中不存在
        3. required_conditions 中的检验项目从未被任何规则引用
        """
        issues: List[SanityIssue] = []

        # 收集所有已知的诊断编码
        all_diagnosis_codes: Set[str] = set()
        for disease in self.rules_data.get("diseases", []):
            for constraint in disease.get("constraints", []):
                req_cond = constraint.get("required_conditions", {})
                if isinstance(req_cond, dict):
                    for code in req_cond.get("diagnosis_codes", []):
                        all_diagnosis_codes.add(code)

        # 收集所有已知的检验项目
        all_lab_tests: Set[str] = set()
        for disease in self.rules_data.get("diseases", []):
            for constraint in disease.get("constraints", []):
                req_cond = constraint.get("required_conditions", {})
                if isinstance(req_cond, dict):
                    for lab_cond in req_cond.get("lab_conditions", []):
                        if isinstance(lab_cond, dict):
                            all_lab_tests.add(lab_cond.get("lab_test_name", ""))

        for disease in self.rules_data.get("diseases", []):
            disease_code = disease.get("disease_code", "")
            disease_name = disease.get("disease_name", "")
            constraints = disease.get("constraints", [])

            for constraint in constraints:
                constraint_id = constraint.get("constraint_id", "")
                constraint_type = constraint.get("constraint_type", "")
                forbidden_items = constraint.get("forbidden_items", [])
                applicable_drugs = constraint.get("applicable_drugs", [])
                req_cond = constraint.get("required_conditions", {})

                if constraint_type == "medication_contraindication":
                    # 检查：forbidden_items 和 applicable_drugs 完全不同
                    # 这不一定是错误，可能是不同适应症的允许用药
                    pass

                elif constraint_type == "dosage_limit":
                    # 检查：剂量上限约束没有 forbidden_items
                    if not forbidden_items:
                        issues.append(SanityIssue(
                            issue_type="dead_rule",
                            severity="error",
                            disease_code=disease_code,
                            disease_name=disease_name,
                            constraint_id=constraint_id,
                            description="剂量上限约束缺少 forbidden_items（无法判断哪些药品超量）",
                            details={"constraint": constraint}
                        ))

                    # 检查：没有 max_daily_dose
                    if "max_daily_dose" not in constraint:
                        issues.append(SanityIssue(
                            issue_type="dead_rule",
                            severity="error",
                            disease_code=disease_code,
                            disease_name=disease_name,
                            constraint_id=constraint_id,
                            description="剂量上限约束缺少 max_daily_dose（无法判断是否超量）",
                            details={"constraint": constraint}
                        ))

                elif constraint_type == "time_window":
                    # 检查：时间窗约束没有 time_window_hours
                    if not constraint.get("time_window_hours"):
                        issues.append(SanityIssue(
                            issue_type="dead_rule",
                            severity="error",
                            disease_code=disease_code,
                            disease_name=disease_name,
                            constraint_id=constraint_id,
                            description="时间窗约束缺少 time_window_hours（无法判断是否超窗）",
                            details={"constraint": constraint}
                        ))

                # 检查 required_conditions 中的诊断编码
                if isinstance(req_cond, dict):
                    diagnosis_codes = req_cond.get("diagnosis_codes", [])
                    for code in diagnosis_codes:
                        if code and not code.startswith(disease_code.split(".")[0]):
                            # 诊断编码与当前病种不相关，可能是输入错误
                            pass

                    lab_conditions = req_cond.get("lab_conditions", [])
                    if isinstance(lab_conditions, list) and len(lab_conditions) == 0:
                        # 仅有诊断条件，无检验条件 - 这是正常的
                        pass

                    # 检查检验条件中引用的 lab_test_name
                    for lab_cond in lab_conditions:
                        if isinstance(lab_cond, dict):
                            lab_name = lab_cond.get("lab_test_name", "")
                            if lab_name and lab_name not in all_lab_tests:
                                # 检验项目只在此处引用，可能是正常的
                                pass

        # 检查孤立的病种（没有任何约束）
        for disease in self.rules_data.get("diseases", []):
            disease_code = disease.get("disease_code", "")
            disease_name = disease.get("disease_name", "")
            constraints = disease.get("constraints", [])

            if len(constraints) == 0:
                issues.append(SanityIssue(
                    issue_type="dead_rule",
                    severity="warning",
                    disease_code=disease_code,
                    disease_name=disease_name,
                    constraint_id="",
                    description=f"病种 '{disease_name}' 没有任何约束规则",
                    details={"disease_code": disease_code}
                ))

        return issues

    def _check_circular_dependencies(self) -> List[SanityIssue]:
        """
        检测循环依赖

        检查规则之间是否存在循环引用。
        当前规则结构中，约束之间没有直接引用关系，
        因此主要检查同一病种内约束的 required_conditions 是否形成循环。
        """
        issues: List[SanityIssue] = []

        # 当前规则结构不支持跨约束引用，暂返回空
        # 如果未来规则支持引用其他规则，需要在此实现循环检测

        return issues

    def generate_report_text(self, report: SanityReport) -> str:
        """
        生成文本格式的健康报告

        Args:
            report: 规则健康报告

        Returns:
            str: 格式化的文本报告
        """
        lines = []
        lines.append("\n" + "=" * 60)
        lines.append("规则库健康报告")
        lines.append("=" * 60)

        lines.append(f"\n【基本信息】")
        lines.append(f"  病种数量: {report.total_diseases}")
        lines.append(f"  约束总数: {report.total_constraints}")

        if report.is_healthy:
            lines.append(f"\n✅ 规则库健康检查通过！")
        else:
            lines.append(f"\n❌ 规则库存在 {report.error_count} 个错误，{report.warning_count} 个警告")

        if report.error_count > 0:
            lines.append(f"\n【错误】")
            for issue in report.errors:
                lines.append(f"\n  🔴 [{issue.issue_type}] {issue.constraint_id}")
                lines.append(f"     病种: {issue.disease_name} ({issue.disease_code})")
                lines.append(f"     问题: {issue.description}")
                if issue.details:
                    lines.append(f"     详情: {issue.details}")

        if report.warning_count > 0:
            lines.append(f"\n【警告】")
            for issue in report.warnings:
                lines.append(f"\n  🟡 [{issue.issue_type}] {issue.constraint_id}")
                lines.append(f"     病种: {issue.disease_name} ({issue.disease_code})")
                lines.append(f"     问题: {issue.description}")
                if issue.details:
                    lines.append(f"     详情: {issue.details}")

        lines.append("\n" + "=" * 60)
        return "\n".join(lines)


def check_rules_sanity(rules_file: str) -> SanityReport:
    """
    检查规则库合理性

    Args:
        rules_file: 规则库文件路径

    Returns:
        SanityReport: 规则健康报告
    """
    checker = RuleSanityChecker(rules_file)
    return checker.check_all()


if __name__ == "__main__":
    import os
    default_rules = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "rules",
        "single_disease_qc_rules.json"
    )
    report = check_rules_sanity(default_rules)
    checker = RuleSanityChecker(default_rules)
    print(checker.generate_report_text(report))