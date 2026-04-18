"""
Ledger 格式化器单元测试

测试 ViolationLedgerItem 和 LedgerFormatter 类的功能。
"""

import pytest
from src.core.ledger_formatter import (
    ViolationLedgerItem,
    LedgerFormatter,
    format_violations_as_table,
    format_violations_as_dict,
    format_violations_as_csv,
    format_violations_summary
)
from src.core.solver import ViolationResult
from src.core.constraints import (
    MedicationContraindicationConstraint,
    DosageLimitConstraint,
    LabValueConflictConstraint,
    Severity,
    ConstraintType
)


@pytest.fixture
def sample_violations():
    """创建示例违规结果"""
    # 用药禁忌违规
    contra_constraint = MedicationContraindicationConstraint(
        constraint_id="DM-001",
        severity=Severity.CRITICAL,
        description="eGFR<30ml/min/1.73m²的糖尿病患者禁用二甲双胍",
        forbidden_items=["二甲双胍"],
        recommendations=["eGFR<30禁用二甲双胍", "建议换用胰岛素"]
    )

    dosage_constraint = DosageLimitConstraint(
        constraint_id="STEMI-002",
        severity=Severity.MAJOR,
        description="替罗非班最大日剂量不得超过推荐上限",
        forbidden_items=["替罗非班"],
        max_daily_dose=0.42,
        dose_unit="mg/kg",
        recommendations=["滴定剂量需监测血小板计数"]
    )

    lab_constraint = LabValueConflictConstraint(
        constraint_id="HF-001",
        severity=Severity.CRITICAL,
        description="心力衰竭患者急性加重期合并低钾血症时禁用洋地黄",
        forbidden_items=["地高辛"],
        recommendations=["先纠正低钾血症", "再评估是否使用洋地黄"]
    )

    violations = [
        ViolationResult(
            constraint=contra_constraint,
            violated_items=["二甲双胍"],
            patient_id="P001",
            disease_code="E11.900"
        ),
        ViolationResult(
            constraint=dosage_constraint,
            violated_items=["替罗非班(0.5mg/kg > 限0.42mg/kg)"],
            patient_id="P001",
            disease_code="I21.000"
        ),
        ViolationResult(
            constraint=lab_constraint,
            violated_items=["地高辛"],
            patient_id="P002",
            disease_code="I50.900"
        ),
    ]

    return violations


@pytest.fixture
def disease_names():
    """病种名称映射"""
    return {
        "E11.900": "2型糖尿病",
        "I21.000": "ST段抬高型心肌梗死（STEMI）",
        "I50.900": "心力衰竭"
    }


class TestViolationLedgerItem:
    """ViolationLedgerItem 单元测试"""

    def test_from_violation_result(self, sample_violations):
        """测试从 ViolationResult 创建 Ledger 条目"""
        violation = sample_violations[0]
        item = ViolationLedgerItem.from_violation_result(violation)

        assert item.patient_id == "P001"
        assert item.constraint_id == "DM-001"
        assert item.constraint_type == "medication_contraindication"
        assert item.severity == "critical"
        assert item.violated_items == ["二甲双胍"]
        assert "eGFR<30" in item.description

    def test_to_dict(self, sample_violations):
        """测试序列化为字典"""
        item = ViolationLedgerItem.from_violation_result(sample_violations[0])
        item_dict = item.to_dict()

        assert item_dict["patient_id"] == "P001"
        assert item_dict["constraint_id"] == "DM-001"
        assert item_dict["constraint_type"] == "medication_contraindication"
        assert item_dict["severity"] == "critical"
        assert "timestamp" in item_dict

    def test_with_disease_name(self, sample_violations, disease_names):
        """测试带病种名称的转换"""
        violation = sample_violations[0]
        item = ViolationLedgerItem.from_violation_result(
            violation,
            disease_names.get(violation.disease_code)
        )

        assert item.disease_name == "2型糖尿病"


class TestLedgerFormatter:
    """LedgerFormatter 单元测试"""

    def test_init(self, sample_violations):
        """测试初始化"""
        formatter = LedgerFormatter(sample_violations)
        assert len(formatter.items) == 3

    def test_init_with_disease_names(self, sample_violations, disease_names):
        """测试带病种名称映射的初始化"""
        formatter = LedgerFormatter(sample_violations, disease_names)
        assert len(formatter.items) == 3
        assert formatter.items[0].disease_name == "2型糖尿病"

    def test_format_as_table(self, sample_violations):
        """测试表格格式化"""
        formatter = LedgerFormatter(sample_violations)
        table = formatter.format_as_table()

        assert "P001" in table
        assert "P002" in table
        assert "DM-001" in table
        assert "STEMI-002" in table
        assert "HF-001" in table

    def test_format_as_table_empty(self):
        """测试空列表的表格格式化"""
        formatter = LedgerFormatter([])
        table = formatter.format_as_table()
        assert "台账为空" in table

    def test_format_as_dict(self, sample_violations):
        """测试 JSON 格式化"""
        formatter = LedgerFormatter(sample_violations)
        result = formatter.format_as_dict()

        assert result["success"] is True
        assert result["total_violations"] == 3
        assert len(result["violations"]) == 3
        assert "summary" in result

    def test_format_as_csv(self, sample_violations):
        """测试 CSV 格式化"""
        formatter = LedgerFormatter(sample_violations)
        csv_str = formatter.format_as_csv()

        assert "patient_id" in csv_str
        assert "constraint_id" in csv_str
        assert "P001" in csv_str
        assert "P002" in csv_str
        assert "二甲双胍" in csv_str

    def test_format_summary(self, sample_violations):
        """测试汇总统计格式化"""
        formatter = LedgerFormatter(sample_violations)
        summary = formatter.format_summary()

        assert "汇总统计" in summary
        assert "违规总数: 3" in summary
        assert "🔴 严重: 2" in summary  # severity displayed with emoji
        assert "🟠 主要: 1" in summary
        assert "用药禁忌" in summary  # Chinese label for constraint type
        assert "剂量上限" in summary
        assert "检验值冲突" in summary
        assert "P001" in summary
        assert "P002" in summary

    def test_format_summary_empty(self):
        """测试空列表的汇总统计"""
        formatter = LedgerFormatter([])
        summary = formatter.format_summary()
        assert "无违规记录" in summary

    def test_severity_display(self, sample_violations):
        """测试严重程度显示"""
        formatter = LedgerFormatter(sample_violations)

        assert "🔴" in formatter._severity_display("critical")
        assert "🟠" in formatter._severity_display("major")
        assert "🟡" in formatter._severity_display("warning")

    def test_constraint_type_display(self, sample_violations):
        """测试约束类型显示"""
        formatter = LedgerFormatter(sample_violations)

        assert "用药禁忌" in formatter._constraint_type_display("medication_contraindication")
        assert "剂量上限" in formatter._constraint_type_display("dosage_limit")
        assert "检验值冲突" in formatter._constraint_type_display("lab_value_conflict")

    def test_get_summary(self, sample_violations):
        """测试汇总统计数据结构"""
        formatter = LedgerFormatter(sample_violations)
        summary = formatter._get_summary()

        assert summary["total"] == 3
        assert "by_severity" in summary
        assert "by_type" in summary
        assert "by_patient" in summary
        assert summary["by_severity"]["critical"] == 2
        assert summary["by_severity"]["major"] == 1

    def test_format_as_html(self, sample_violations):
        """测试 HTML 格式化"""
        formatter = LedgerFormatter(sample_violations)
        html = formatter.format_as_html()

        assert "<html" in html
        assert "<table>" in html
        assert "P001" in html
        assert "二甲双胍" in html

    def test_format_as_html_with_nonexistent_template(self, sample_violations):
        """测试使用不存在的模板文件时降级到简单HTML"""
        formatter = LedgerFormatter(sample_violations)
        html = formatter.format_as_html("nonexistent_template.html")

        assert "<html" in html
        assert "质控违规台账" in html


class TestConvenienceFunctions:
    """便捷函数测试"""

    def test_format_violations_as_table(self, sample_violations):
        """测试便捷表格函数"""
        result = format_violations_as_table(sample_violations)
        assert "P001" in result
        assert "DM-001" in result

    def test_format_violations_as_dict(self, sample_violations):
        """测试便捷 JSON 函数"""
        result = format_violations_as_dict(sample_violations)
        assert result["success"] is True
        assert result["total_violations"] == 3

    def test_format_violations_as_csv(self, sample_violations):
        """测试便捷 CSV 函数"""
        result = format_violations_as_csv(sample_violations)
        assert "patient_id" in result
        assert "P001" in result

    def test_format_violations_summary(self, sample_violations):
        """测试便捷汇总函数"""
        result = format_violations_summary(sample_violations)
        assert "汇总统计" in result
        assert "违规总数: 3" in result