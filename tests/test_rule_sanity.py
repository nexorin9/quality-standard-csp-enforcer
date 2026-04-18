"""
规则合理性检查测试

测试规则库的 sanity check 功能，包括：
- 矛盾规则检测
- 死规则检测
- 循环依赖检测
"""

import json
import os
import pytest
import tempfile
from pathlib import Path

# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_RULES_FILE = os.path.join(PROJECT_ROOT, "rules", "single_disease_qc_rules.json")


class TestRuleSanityChecker:
    """规则合理性检查器测试"""

    def test_checker_initialization(self):
        """测试检查器初始化"""
        from src.core.rule_sanity import RuleSanityChecker

        checker = RuleSanityChecker(DEFAULT_RULES_FILE)
        assert checker.rules_file == DEFAULT_RULES_FILE
        assert checker.loader is not None

    def test_check_all_returns_report(self):
        """测试检查返回完整报告"""
        from src.core.rule_sanity import RuleSanityChecker

        checker = RuleSanityChecker(DEFAULT_RULES_FILE)
        report = checker.check_all()

        assert report.total_diseases > 0
        assert report.total_constraints > 0
        assert isinstance(report.issues, list)
        assert isinstance(report.errors, list)
        assert isinstance(report.warnings, list)

    def test_no_errors_in_default_rules(self):
        """测试默认规则库无错误"""
        from src.core.rule_sanity import RuleSanityChecker

        checker = RuleSanityChecker(DEFAULT_RULES_FILE)
        report = checker.check_all()

        # 规则库应该是健康的（无 error 级别问题）
        assert report.is_healthy is True
        # 不应有错误级别的矛盾规则
        contradiction_errors = [
            i for i in report.errors
            if i.issue_type == "contradiction"
        ]
        assert len(contradiction_errors) == 0

    def test_detect_contradiction_inside_constraint(self):
        """测试检测约束内部的矛盾"""
        from src.core.rule_sanity import RuleSanityChecker, SanityIssue

        # 创建一个有矛盾的临时规则文件
        temp_rules = {
            "rule_version": "1.0.0",
            "last_updated": "2026-04-18",
            "diseases": [
                {
                    "disease_code": "TEST.001",
                    "disease_name": "测试病种",
                    "description": "测试用病种",
                    "constraints": [
                        {
                            "constraint_id": "TEST-001",
                            "constraint_type": "medication_contraindication",
                            "severity": "critical",
                            "description": "矛盾测试",
                            "forbidden_items": ["阿司匹林", "华法林"],
                            "applicable_drugs": ["华法林", "阿哌沙班"],  # 华法林同时在禁止和适用列表中
                            "recommendations": []
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(temp_rules, f)
            temp_file = f.name

        try:
            checker = RuleSanityChecker(temp_file)
            report = checker.check_all()

            # 应该检测到矛盾
            contradiction_issues = [
                i for i in report.issues
                if i.issue_type == "contradiction"
                and "华法林" in str(i.details.get("overlap", []))
            ]
            assert len(contradiction_issues) >= 1
            assert contradiction_issues[0].severity == "error"
        finally:
            os.unlink(temp_file)

    def test_detect_contradiction_between_constraints(self):
        """测试检测同一病种内不同约束间的矛盾"""
        from src.core.rule_sanity import RuleSanityChecker

        temp_rules = {
            "rule_version": "1.0.0",
            "last_updated": "2026-04-18",
            "diseases": [
                {
                    "disease_code": "TEST.002",
                    "disease_name": "测试病种2",
                    "description": "测试用病种",
                    "constraints": [
                        {
                            "constraint_id": "TEST-002A",
                            "constraint_type": "medication_contraindication",
                            "severity": "critical",
                            "description": "禁止某药",
                            "forbidden_items": ["华法林"],
                            "applicable_drugs": [],
                            "recommendations": []
                        },
                        {
                            "constraint_id": "TEST-002B",
                            "constraint_type": "medication_contraindication",
                            "severity": "major",
                            "description": "允许某药",
                            "forbidden_items": [],
                            "applicable_drugs": ["华法林"],  # 同一个病种内允许
                            "recommendations": []
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(temp_rules, f)
            temp_file = f.name

        try:
            checker = RuleSanityChecker(temp_file)
            report = checker.check_all()

            # 应该检测到矛盾（警告级别）
            contradiction_issues = [
                i for i in report.issues
                if i.issue_type == "contradiction"
                and "华法林" in i.description
            ]
            assert len(contradiction_issues) >= 1
            assert contradiction_issues[0].severity == "warning"
        finally:
            os.unlink(temp_file)

    def test_detect_dead_rule_missing_max_daily_dose(self):
        """测试检测缺少剂量上限的 DosageLimit 约束"""
        from src.core.rule_sanity import RuleSanityChecker

        temp_rules = {
            "rule_version": "1.0.0",
            "last_updated": "2026-04-18",
            "diseases": [
                {
                    "disease_code": "TEST.003",
                    "disease_name": "测试病种3",
                    "description": "测试用病种",
                    "constraints": [
                        {
                            "constraint_id": "TEST-003",
                            "constraint_type": "dosage_limit",
                            "severity": "major",
                            "description": "剂量约束缺少最大值",
                            "forbidden_items": ["地高辛"],  # 有 forbidden_items 但...
                            # 缺少 max_daily_dose
                            "dose_unit": "mg",
                            "recommendations": []
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(temp_rules, f)
            temp_file = f.name

        try:
            checker = RuleSanityChecker(temp_file)
            report = checker.check_all()

            # 应该检测到死规则错误
            dead_rule_errors = [
                i for i in report.errors
                if i.issue_type == "dead_rule"
                and "max_daily_dose" in i.description
            ]
            assert len(dead_rule_errors) >= 1
        finally:
            os.unlink(temp_file)

    def test_detect_dead_rule_missing_time_window_hours(self):
        """测试检测缺少时间窗的时间窗约束"""
        from src.core.rule_sanity import RuleSanityChecker

        temp_rules = {
            "rule_version": "1.0.0",
            "last_updated": "2026-04-18",
            "diseases": [
                {
                    "disease_code": "TEST.004",
                    "disease_name": "测试病种4",
                    "description": "测试用病种",
                    "constraints": [
                        {
                            "constraint_id": "TEST-004",
                            "constraint_type": "time_window",
                            "severity": "critical",
                            "description": "时间窗约束缺少时间窗值",
                            "forbidden_items": ["rt-PA"],
                            # 缺少 time_window_hours
                            "recommendations": []
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(temp_rules, f)
            temp_file = f.name

        try:
            checker = RuleSanityChecker(temp_file)
            report = checker.check_all()

            # 应该检测到死规则错误
            dead_rule_errors = [
                i for i in report.errors
                if i.issue_type == "dead_rule"
                and "time_window_hours" in i.description
            ]
            assert len(dead_rule_errors) >= 1
        finally:
            os.unlink(temp_file)

    def test_detect_dead_rule_empty_disease(self):
        """测试检测空病种（无任何约束）"""
        from src.core.rule_sanity import RuleSanityChecker

        temp_rules = {
            "rule_version": "1.0.0",
            "last_updated": "2026-04-18",
            "diseases": [
                {
                    "disease_code": "TEST.005",
                    "disease_name": "空测试病种",
                    "description": "没有任何约束的病种",
                    "constraints": []  # 空约束列表
                }
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(temp_rules, f)
            temp_file = f.name

        try:
            checker = RuleSanityChecker(temp_file)
            report = checker.check_all()

            # 应该检测到警告
            dead_rule_warnings = [
                i for i in report.warnings
                if i.issue_type == "dead_rule"
                and "空测试病种" in i.disease_name
            ]
            assert len(dead_rule_warnings) >= 1
        finally:
            os.unlink(temp_file)

    def test_generate_report_text(self):
        """测试生成文本格式报告"""
        from src.core.rule_sanity import RuleSanityChecker

        checker = RuleSanityChecker(DEFAULT_RULES_FILE)
        report = checker.check_all()
        report_text = checker.generate_report_text(report)

        assert "规则库健康报告" in report_text
        assert "病种数量" in report_text
        assert "约束总数" in report_text
        # 默认规则库应该健康
        assert "✅" in report_text or "通过" in report_text

    def test_report_to_dict(self):
        """测试报告序列化为字典"""
        from src.core.rule_sanity import RuleSanityChecker

        checker = RuleSanityChecker(DEFAULT_RULES_FILE)
        report = checker.check_all()
        report_dict = report.to_dict()

        assert "is_healthy" in report_dict
        assert "total_diseases" in report_dict
        assert "total_constraints" in report_dict
        assert "error_count" in report_dict
        assert "warning_count" in report_dict
        assert "issues" in report_dict

    def test_sanity_issue_to_dict(self):
        """测试问题项序列化为字典"""
        from src.core.rule_sanity import SanityIssue

        issue = SanityIssue(
            issue_type="contradiction",
            severity="error",
            disease_code="I21.000",
            disease_name="ST段抬高型心肌梗死",
            constraint_id="TEST-001",
            description="测试矛盾",
            details={"drug": "华法林"}
        )

        issue_dict = issue.to_dict()
        assert issue_dict["issue_type"] == "contradiction"
        assert issue_dict["severity"] == "error"
        assert issue_dict["disease_code"] == "I21.000"
        assert issue_dict["details"]["drug"] == "华法林"


class TestRuleInspectCLI:
    """rule-inspect CLI 命令测试"""

    def test_rule_inspect_help(self):
        """测试 rule-inspect 命令帮助"""
        import subprocess
        result = subprocess.run(
            ["python", "-m", "src.cli", "rule-management", "rule-inspect", "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=PROJECT_ROOT
        )
        assert result.returncode == 0
        stdout = result.stdout or ""
        assert "inspect" in stdout.lower() or "检查" in stdout

    def test_rule_inspect_default_rules(self):
        """测试检查默认规则库"""
        import subprocess
        result = subprocess.run(
            ["python", "-m", "src.cli", "rule-management", "rule-inspect"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=PROJECT_ROOT
        )
        # 默认规则库应该健康，返回码应为 0
        assert result.returncode == 0
        stdout = result.stdout or ""
        assert "健康" in stdout or "healthy" in stdout.lower() or "✅" in stdout

    def test_rule_inspect_json_format(self):
        """测试 JSON 格式输出"""
        import subprocess
        result = subprocess.run(
            ["python", "-m", "src.cli", "rule-management", "rule-inspect", "--format", "json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=PROJECT_ROOT
        )
        assert result.returncode == 0
        stdout = result.stdout or ""
        # 验证是有效的 JSON
        output = json.loads(stdout)
        assert "is_healthy" in output
        assert "issues" in output

    def test_rule_inspect_with_nonexistent_file(self):
        """测试检查不存在的规则文件"""
        import subprocess
        result = subprocess.run(
            ["python", "-m", "src.cli", "rule-management", "rule-inspect", "--rules-file", "/nonexistent/rules.json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=PROJECT_ROOT
        )
        # 应该失败（返回码非0）
        assert result.returncode != 0


class TestCheckRulesSanityFunction:
    """check_rules_sanity 便捷函数测试"""

    def test_check_rules_sanity_function(self):
        """测试便捷函数"""
        from src.core.rule_sanity import check_rules_sanity

        report = check_rules_sanity(DEFAULT_RULES_FILE)
        assert report is not None
        assert report.total_diseases > 0
        assert report.total_constraints > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])