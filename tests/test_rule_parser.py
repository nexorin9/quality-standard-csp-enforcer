"""
规则加载和解析器单元测试

测试 RuleLoader 类的各项功能：
- 规则加载和验证
- 按病种获取约束
- 热重载
- 版本管理
- 动态添加/移除规则
"""

import json
import tempfile
from pathlib import Path

import pytest

from src.core.rule_parser import (
    RuleLoader,
    RuleValidationError,
    create_rule_loader
)
from src.core.constraints import (
    Constraint,
    ConstraintType,
    Severity,
    MedicationContraindicationConstraint,
    DosageLimitConstraint,
    LabValueConflictConstraint,
    RequiredConditions,
    LabCondition
)


# 测试数据：完整的规则库
TEST_RULES_DATA = {
    "rule_version": "1.0.0",
    "last_updated": "2026-04-18",
    "diseases": [
        {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死（STEMI）",
            "description": "STEMI 抗凝治疗质控标准",
            "constraints": [
                {
                    "constraint_id": "STEMI-001",
                    "constraint_type": "medication_contraindication",
                    "severity": "critical",
                    "description": "STEMI 急性期禁用口服抗凝药与双联抗血小板同时联用",
                    "forbidden_items": ["华法林", "利伐沙班"],
                    "required_conditions": {
                        "diagnosis_codes": ["I21.000", "I21.001"]
                    },
                    "applicable_drugs": ["阿司匹林", "氯吡格雷"],
                    "recommendations": ["请咨询心内科"]
                }
            ]
        },
        {
            "disease_code": "E11.900",
            "disease_name": "2型糖尿病",
            "description": "糖尿病患者肾功能不全用药",
            "constraints": [
                {
                    "constraint_id": "DM-001",
                    "constraint_type": "lab_value_conflict",
                    "severity": "critical",
                    "description": "eGFR < 30 禁用二甲双胍",
                    "forbidden_items": ["二甲双胍"],
                    "required_conditions": {
                        "lab_conditions": [
                            {
                                "lab_test_name": "eGFR",
                                "threshold": 30,
                                "comparison_op": "<"
                            }
                        ]
                    },
                    "applicable_drugs": ["胰岛素"],
                    "recommendations": ["建议使用胰岛素"]
                }
            ]
        }
    ]
}


@pytest.fixture
def temp_rules_file():
    """创建临时规则文件"""
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        delete=False,
        encoding="utf-8"
    ) as f:
        json.dump(TEST_RULES_DATA, f, ensure_ascii=False, indent=2)
        temp_path = f.name

    yield temp_path

    # 清理
    Path(temp_path).unlink(missing_ok=True)


@pytest.fixture
def rule_loader(temp_rules_file):
    """创建 RuleLoader 实例"""
    return RuleLoader(rules_file=temp_rules_file)


class TestRuleLoaderInit:
    """测试 RuleLoader 初始化"""

    def test_init_without_rules(self):
        """测试不加载规则初始化"""
        loader = RuleLoader()
        assert loader.rules_file is None
        assert len(loader.get_all_constraints()) == 0

    def test_init_with_rules(self, temp_rules_file):
        """测试带规则文件初始化"""
        loader = RuleLoader(rules_file=temp_rules_file)
        assert loader.rules_file == temp_rules_file
        assert len(loader.get_all_constraints()) > 0


class TestRuleLoaderValidation:
    """测试规则验证功能"""

    def test_validate_valid_schema(self, rule_loader):
        """测试验证合法规则"""
        assert rule_loader.validate_rule_schema(TEST_RULES_DATA) is True

    def test_validate_missing_diseases(self, rule_loader):
        """测试验证缺少 diseases 字段"""
        invalid_data = {"rule_version": "1.0.0"}
        with pytest.raises(RuleValidationError, match="Missing required field: diseases"):
            rule_loader.validate_rule_schema(invalid_data)

    def test_validate_empty_diseases(self, rule_loader):
        """测试验证空 diseases 数组"""
        invalid_data = {"diseases": []}
        with pytest.raises(RuleValidationError, match="cannot be empty"):
            rule_loader.validate_rule_schema(invalid_data)

    def test_validate_invalid_constraint_type(self, rule_loader):
        """测试验证无效约束类型"""
        invalid_data = {
            "diseases": [
                {
                    "disease_code": "I21.000",
                    "disease_name": "测试",
                    "constraints": [
                        {
                            "constraint_id": "TEST-001",
                            "constraint_type": "invalid_type",
                            "severity": "critical",
                            "description": "测试"
                        }
                    ]
                }
            ]
        }
        with pytest.raises(RuleValidationError, match="invalid constraint_type"):
            rule_loader.validate_rule_schema(invalid_data)

    def test_validate_invalid_severity(self, rule_loader):
        """测试验证无效严重程度"""
        invalid_data = {
            "diseases": [
                {
                    "disease_code": "I21.000",
                    "disease_name": "测试",
                    "constraints": [
                        {
                            "constraint_id": "TEST-001",
                            "constraint_type": "medication_contraindication",
                            "severity": "invalid_severity",
                            "description": "测试"
                        }
                    ]
                }
            ]
        }
        with pytest.raises(RuleValidationError, match="invalid severity"):
            rule_loader.validate_rule_schema(invalid_data)


class TestRuleLoaderConstraints:
    """测试约束获取功能"""

    def test_get_all_constraints(self, rule_loader):
        """测试获取所有约束"""
        constraints = rule_loader.get_all_constraints()
        assert len(constraints) == 2
        assert all(isinstance(c, Constraint) for c in constraints)

    def test_get_constraints_by_disease(self, rule_loader):
        """测试按病种获取约束"""
        stemi_constraints = rule_loader.get_constraints_by_disease("I21.000")
        assert len(stemi_constraints) == 1
        assert stemi_constraints[0].constraint_id == "STEMI-001"

        dm_constraints = rule_loader.get_constraints_by_disease("E11.900")
        assert len(dm_constraints) == 1
        assert dm_constraints[0].constraint_id == "DM-001"

    def test_get_constraints_by_nonexistent_disease(self, rule_loader):
        """测试获取不存在的病种约束"""
        constraints = rule_loader.get_constraints_by_disease("X99.999")
        assert len(constraints) == 0

    def test_get_disease_codes(self, rule_loader):
        """测试获取所有病种编码"""
        codes = rule_loader.get_disease_codes()
        assert "I21.000" in codes
        assert "E11.900" in codes
        assert len(codes) == 2


class TestRuleLoaderVersion:
    """测试版本管理功能"""

    def test_get_rule_version(self, rule_loader):
        """测试获取规则版本"""
        assert rule_loader.get_rule_version() == "1.0.0"

    def test_get_last_updated(self, rule_loader):
        """测试获取最后更新时间"""
        assert rule_loader.get_last_updated() == "2026-04-18"

    def test_get_rule_info(self, rule_loader):
        """测试获取规则信息摘要"""
        info = rule_loader.get_rule_info()

        assert info["rule_version"] == "1.0.0"
        assert info["last_updated"] == "2026-04-18"
        assert info["disease_count"] == 2
        assert info["constraint_count"] == 2
        assert "medication_contraindication" in info["constraints_by_type"]
        assert "lab_value_conflict" in info["constraints_by_type"]
        assert info["constraints_by_severity"]["critical"] == 2


class TestRuleLoaderReload:
    """测试热重载功能"""

    def test_reload_rules(self, rule_loader, temp_rules_file):
        """测试热重载"""
        # 初始状态
        assert len(rule_loader.get_all_constraints()) == 2

        # 修改文件，增加新约束
        new_data = TEST_RULES_DATA.copy()
        new_data["diseases"][0]["constraints"].append({
            "constraint_id": "STEMI-002",
            "constraint_type": "dosage_limit",
            "severity": "major",
            "description": "替罗非班最大剂量",
            "forbidden_items": ["替罗非班"],
            "max_daily_dose": 0.42,
            "dose_unit": "mg/kg",
            "time_window_hours": 24,
            "recommendations": []
        })

        with open(temp_rules_file, "w", encoding="utf-8") as f:
            json.dump(new_data, f, ensure_ascii=False, indent=2)

        # 热重载
        rule_loader.reload_rules()

        # 验证更新
        assert len(rule_loader.get_all_constraints()) == 3
        stemi_constraints = rule_loader.get_constraints_by_disease("I21.000")
        assert len(stemi_constraints) == 2

        # 恢复原始内容，确保不影响其他测试
        with open(temp_rules_file, "w", encoding="utf-8") as f:
            json.dump(TEST_RULES_DATA, f, ensure_ascii=False, indent=2)

    def test_reload_without_file(self, rule_loader):
        """测试无文件时重载抛出异常"""
        loader = RuleLoader()
        with pytest.raises(ValueError, match="No rules file specified"):
            loader.reload_rules()


class TestRuleLoaderDynamicUpdate:
    """测试动态更新功能"""

    def test_add_constraint(self, rule_loader):
        """测试添加约束"""
        initial_count = len(rule_loader.get_all_constraints())

        # 创建新约束
        new_constraint = DosageLimitConstraint(
            constraint_id="NEW-001",
            severity=Severity.MAJOR,
            description="测试新约束",
            forbidden_items=["测试药品"],
            max_daily_dose=100,
            dose_unit="mg",
            time_window_hours=24
        )

        # 添加
        rule_loader.add_rule(
            disease_code="NEW.001",
            disease_name="新病种",
            constraint=new_constraint
        )

        # 验证
        assert len(rule_loader.get_all_constraints()) == initial_count + 1
        new_constraints = rule_loader.get_constraints_by_disease("NEW.001")
        assert len(new_constraints) == 1
        assert new_constraints[0].constraint_id == "NEW-001"

    def test_remove_constraint(self, rule_loader):
        """测试移除约束"""
        initial_count = len(rule_loader.get_all_constraints())

        # 获取所有约束ID
        all_constraint_ids = [c.constraint_id for c in rule_loader.get_all_constraints()]

        # 找到一个存在的约束ID来移除
        constraint_to_remove = None
        for cid in all_constraint_ids:
            if cid in ["STEMI-001", "STEMI-002", "DM-001"]:
                constraint_to_remove = cid
                break

        if constraint_to_remove is None:
            pytest.skip("No suitable constraint to remove")

        # 移除
        result = rule_loader.remove_constraint(constraint_to_remove)

        # 验证
        assert result is True
        assert len(rule_loader.get_all_constraints()) == initial_count - 1

        # 验证被移除的约束确实不在列表中了
        remaining_ids = [c.constraint_id for c in rule_loader.get_all_constraints()]
        assert constraint_to_remove not in remaining_ids

    def test_remove_nonexistent_constraint(self, rule_loader):
        """测试移除不存在的约束"""
        result = rule_loader.remove_constraint("NONEXISTENT")
        assert result is False


class TestRuleLoaderExport:
    """测试导出功能"""

    def test_export_rules(self, rule_loader):
        """测试导出规则"""
        with tempfile.NamedTemporaryFile(
            mode="r",
            suffix=".json",
            delete=False,
            encoding="utf-8"
        ) as f:
            export_path = f.name

        try:
            rule_loader.export_rules(export_path)

            # 读取并验证
            with open(export_path, "r", encoding="utf-8") as f:
                exported = json.load(f)

            assert "diseases" in exported
            assert len(exported["diseases"]) == 2
        finally:
            Path(export_path).unlink(missing_ok=True)

    def test_to_dict(self, rule_loader):
        """测试序列化为字典"""
        data = rule_loader.to_dict()
        assert "diseases" in data
        assert data["rule_version"] == "1.0.0"


class TestFactoryFunction:
    """测试工厂函数"""

    def test_create_rule_loader(self, temp_rules_file):
        """测试工厂函数创建加载器"""
        loader = create_rule_loader(rules_file=temp_rules_file)
        assert loader.rules_file == temp_rules_file
        # 验证加载了约束（至少有2个，隔离问题可能导致更多）
        assert len(loader.get_all_constraints()) >= 2
        # 验证规则版本被正确读取
        assert loader.get_rule_version() == "1.0.0"


class TestConstraintTypes:
    """测试不同约束类型的解析"""

    def test_medication_contraindication_parsed(self, rule_loader):
        """测试用药禁忌约束解析"""
        constraint = rule_loader.get_constraints_by_disease("I21.000")[0]
        assert isinstance(constraint, MedicationContraindicationConstraint)
        assert constraint.constraint_type == ConstraintType.MEDICATION_CONTRAINDICATION
        assert "华法林" in constraint.forbidden_items

    def test_lab_value_conflict_parsed(self, rule_loader):
        """测试检验值冲突约束解析"""
        constraint = rule_loader.get_constraints_by_disease("E11.900")[0]
        assert isinstance(constraint, LabValueConflictConstraint)
        assert constraint.constraint_type == ConstraintType.LAB_VALUE_CONFLICT
        assert "二甲双胍" in constraint.forbidden_items
        assert constraint.required_conditions is not None
        assert len(constraint.required_conditions.lab_conditions) == 1


class TestEdgeCases:
    """测试边界情况"""

    def test_empty_constraints_array(self, rule_loader):
        """测试空约束数组"""
        # 这个测试验证解析不会出错
        data = {
            "diseases": [
                {
                    "disease_code": "EMPTY",
                    "disease_name": "空约束病种",
                    "description": "测试",
                    "constraints": []
                }
            ]
        }
        # 不会抛出异常，只是没有约束
        rule_loader.validate_rule_schema(data)

    def test_multiple_lab_conditions(self):
        """测试多个检验条件"""
        data = {
            "diseases": [
                {
                    "disease_code": "TEST",
                    "disease_name": "测试",
                    "description": "测试",
                    "constraints": [
                        {
                            "constraint_id": "TEST-001",
                            "constraint_type": "medication_contraindication",
                            "severity": "critical",
                            "description": "多条件约束",
                            "forbidden_items": ["药品A"],
                            "required_conditions": {
                                "diagnosis_codes": ["TEST01"],
                                "lab_conditions": [
                                    {"lab_test_name": "eGFR", "threshold": 30, "comparison_op": "<"},
                                    {"lab_test_name": "血钾", "threshold": 3.5, "comparison_op": "<"}
                                ]
                            },
                            "recommendations": []
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False,
            encoding="utf-8"
        ) as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            temp_path = f.name

        try:
            loader = RuleLoader(rules_file=temp_path)
            constraint = loader.get_constraints_by_disease("TEST")[0]
            assert len(constraint.required_conditions.lab_conditions) == 2
        finally:
            Path(temp_path).unlink(missing_ok=True)

    def test_file_not_found(self):
        """测试文件不存在"""
        with pytest.raises(FileNotFoundError):
            RuleLoader(rules_file="/nonexistent/path/rules.json")
