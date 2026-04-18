"""
规则加载和解析器模块

负责加载、验证和管理单病种质控规则库。
支持热重载、规则版本管理和动态更新。

Attributes:
    rules_file: 规则库文件路径
    _rules_data: 已加载的原始规则数据
    _constraints: 已解析的约束列表
    _disease_constraints: 按病种索引的约束字典
    _rule_version: 规则版本
    _last_updated: 最后更新时间
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import jsonschema

from .constraints import Constraint


class RuleValidationError(Exception):
    """规则验证错误异常"""
    pass


class RuleLoader:
    """
    规则加载器

    负责从 JSON 文件加载质控规则，支持热重载和版本管理。

    Attributes:
        rules_file: 规则库文件路径
        schema_file: 规则格式 Schema 文件路径
        _rules_data: 已加载的原始规则数据
        _constraints: 已解析的约束列表
        _disease_constraints: 按病种索引的约束字典
        _rule_version: 规则版本
        _last_updated: 最后更新时间
    """

    def __init__(
        self,
        rules_file: Optional[str] = None,
        schema_file: Optional[str] = None
    ):
        """
        初始化规则加载器

        Args:
            rules_file: 规则库 JSON 文件路径
            schema_file: 规则格式 Schema 文件路径（可选）
        """
        self.rules_file = rules_file
        self.schema_file = schema_file
        self._rules_data: Dict[str, Any] = {}
        self._constraints: List[Constraint] = []
        self._disease_constraints: Dict[str, List[Constraint]] = {}
        self._rule_version: Optional[str] = None
        self._last_updated: Optional[str] = None
        self._schema: Optional[Dict[str, Any]] = None

        # 如果提供了 schema 文件，加载它
        if schema_file:
            self._load_schema()

        # 如果提供了规则文件，加载它
        if rules_file:
            self.load_rules(rules_file)

    def _load_schema(self) -> None:
        """从 Schema 文件加载规则格式定义"""
        if not self.schema_file:
            return

        schema_path = Path(self.schema_file)
        if not schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {self.schema_file}")

        with open(schema_path, "r", encoding="utf-8") as f:
            self._schema = json.load(f)

    def validate_rule_schema(self, data: Dict[str, Any]) -> bool:
        """
        验证规则数据是否符合 Schema 格式

        Args:
            data: 要验证的规则数据

        Returns:
            bool: True 表示验证通过

        Raises:
            RuleValidationError: 验证失败时抛出
        """
        if self._schema is None:
            # 如果没有加载 schema，尝试使用内置验证
            # 验证顶层必需字段
            required_fields = ["diseases"]
            for field in required_fields:
                if field not in data:
                    raise RuleValidationError(f"Missing required field: {field}")

            # 验证 diseases 是非空数组
            if not isinstance(data.get("diseases"), list):
                raise RuleValidationError("'diseases' must be an array")
            if len(data["diseases"]) == 0:
                raise RuleValidationError("'diseases' array cannot be empty")

            # 验证每个病种
            for i, disease in enumerate(data["diseases"]):
                disease_required = ["disease_code", "disease_name", "constraints"]
                for field in disease_required:
                    if field not in disease:
                        raise RuleValidationError(
                            f"Disease[{i}] missing required field: {field}"
                        )

                # 验证 constraints 是数组
                if not isinstance(disease.get("constraints"), list):
                    raise RuleValidationError(
                        f"Disease[{i}] 'constraints' must be an array"
                    )

                # 验证每个约束
                for j, constraint in enumerate(disease["constraints"]):
                    constraint_required = [
                        "constraint_id", "constraint_type", "severity", "description"
                    ]
                    for field in constraint_required:
                        if field not in constraint:
                            raise RuleValidationError(
                                f"Disease[{i}] Constraint[{j}] missing required field: {field}"
                            )

                    # 验证约束类型
                    valid_types = [
                        "medication_contraindication",
                        "dosage_limit",
                        "lab_value_conflict",
                        "time_window"
                    ]
                    if constraint["constraint_type"] not in valid_types:
                        raise RuleValidationError(
                            f"Disease[{i}] Constraint[{j}] invalid constraint_type: "
                            f"{constraint['constraint_type']}"
                        )

                    # 验证严重程度
                    valid_severities = ["critical", "major", "warning"]
                    if constraint["severity"] not in valid_severities:
                        raise RuleValidationError(
                            f"Disease[{i}] Constraint[{j}] invalid severity: "
                            f"{constraint['severity']}"
                        )

            return True

        # 使用 jsonschema 验证
        try:
            jsonschema.validate(instance=data, schema=self._schema)
            return True
        except jsonschema.ValidationError as e:
            raise RuleValidationError(f"Schema validation failed: {e.message}")

    def load_rules(self, rules_file: str) -> None:
        """
        从 JSON 文件加载规则库

        Args:
            rules_file: 规则库文件路径

        Raises:
            FileNotFoundError: 规则文件不存在
            RuleValidationError: 规则格式验证失败
        """
        rules_path = Path(rules_file)
        if not rules_path.exists():
            raise FileNotFoundError(f"Rules file not found: {rules_file}")

        self.rules_file = rules_file

        with open(rules_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 验证规则格式
        self.validate_rule_schema(data)

        # 保存原始数据
        self._rules_data = data

        # 提取版本信息
        self._rule_version = data.get("rule_version")
        self._last_updated = data.get("last_updated")

        # 解析约束
        self._parse_constraints()

    def reload_rules(self) -> None:
        """
        热重载规则库

        从磁盘重新读取规则文件，更新内存中的规则数据。

        Raises:
            FileNotFoundError: 规则文件不存在
            RuleValidationError: 规则格式验证失败
        """
        if not self.rules_file:
            raise ValueError("No rules file specified")

        self.load_rules(self.rules_file)

    def _parse_constraints(self) -> None:
        """解析规则数据，构建约束列表和病种索引"""
        self._constraints = []
        self._disease_constraints = {}

        for disease in self._rules_data.get("diseases", []):
            disease_code = disease["disease_code"]
            disease_name = disease.get("disease_name", "")
            disease_constraints = []

            for constraint_data in disease.get("constraints", []):
                try:
                    constraint = Constraint.from_dict(constraint_data)
                    constraint.disease_code = disease_code
                    constraint.disease_name = disease_name
                    self._constraints.append(constraint)
                    disease_constraints.append(constraint)
                except Exception as e:
                    # 跳过无法解析的约束，但记录错误
                    continue

            self._disease_constraints[disease_code] = disease_constraints

    def get_all_constraints(self) -> List[Constraint]:
        """
        获取所有已加载的约束

        Returns:
            约束列表
        """
        return self._constraints

    def get_constraints_by_disease(self, disease_code: str) -> List[Constraint]:
        """
        根据病种编码获取适用的约束

        Args:
            disease_code: ICD-10 病种编码

        Returns:
            约束列表，如果病种不存在则返回空列表
        """
        return self._disease_constraints.get(disease_code, [])

    def get_rule_version(self) -> Optional[str]:
        """
        获取规则版本号

        Returns:
            规则版本号字符串，如 "1.0.0"，如果未设置则返回 None
        """
        return self._rule_version

    def get_last_updated(self) -> Optional[str]:
        """
        获取规则最后更新时间

        Returns:
            时间字符串，格式如 "2026-04-18"，如果未设置则返回 None
        """
        return self._last_updated

    def get_rule_info(self) -> Dict[str, Any]:
        """
        获取规则库信息摘要

        Returns:
            包含规则库统计信息的字典
        """
        disease_count = len(self._rules_data.get("diseases", []))
        constraint_count = len(self._constraints)

        # 按约束类型统计
        type_stats: Dict[str, int] = {}
        for constraint in self._constraints:
            ctype = constraint.constraint_type_name()
            type_stats[ctype] = type_stats.get(ctype, 0) + 1

        # 按严重程度统计
        severity_stats: Dict[str, int] = {}
        for constraint in self._constraints:
            severity = constraint.severity.value
            severity_stats[severity] = severity_stats.get(severity, 0) + 1

        # 按病种统计
        disease_stats: Dict[str, int] = {}
        for disease_code, constraints in self._disease_constraints.items():
            disease_stats[disease_code] = len(constraints)

        return {
            "rule_version": self._rule_version,
            "last_updated": self._last_updated,
            "disease_count": disease_count,
            "constraint_count": constraint_count,
            "constraints_by_type": type_stats,
            "constraints_by_severity": severity_stats,
            "constraints_by_disease": disease_stats
        }

    def get_disease_codes(self) -> List[str]:
        """
        获取所有已加载的病种编码列表

        Returns:
            病种编码列表
        """
        return list(self._disease_constraints.keys())

    def add_rule(self, disease_code: str, disease_name: str, constraint: Constraint) -> None:
        """
        动态添加规则到指定病种

        Args:
            disease_code: 病种编码
            disease_name: 病种名称
            constraint: 要添加的约束对象
        """
        # 查找或创建病种
        diseases = self._rules_data.get("diseases", [])
        target_disease = None

        for disease in diseases:
            if disease["disease_code"] == disease_code:
                target_disease = disease
                break

        if target_disease is None:
            # 创建新病种
            target_disease = {
                "disease_code": disease_code,
                "disease_name": disease_name,
                "description": f"{disease_name} 质控规则",
                "constraints": []
            }
            self._rules_data["diseases"].append(target_disease)
            self._disease_constraints[disease_code] = []

        # 添加约束
        target_disease["constraints"].append(constraint.to_dict())
        constraint.disease_code = disease_code
        constraint.disease_name = disease_name
        self._constraints.append(constraint)
        self._disease_constraints[disease_code].append(constraint)

        # 更新最后时间
        self._last_updated = datetime.now().strftime("%Y-%m-%d")
        self._rules_data["last_updated"] = self._last_updated

    def remove_constraint(self, constraint_id: str) -> bool:
        """
        移除指定ID的约束

        Args:
            constraint_id: 约束ID

        Returns:
            bool: True 表示成功移除，False 表示未找到
        """
        removed = False

        # 检查约束是否存在
        initial_constraint_count = len(self._constraints)

        # 从原始数据中移除
        for disease in self._rules_data.get("diseases", []):
            disease["constraints"] = [
                c for c in disease["constraints"]
                if c.get("constraint_id") != constraint_id
            ]

        # 从约束列表中移除
        self._constraints = [
            c for c in self._constraints
            if c.constraint_id != constraint_id
        ]

        # 从病种索引中移除
        for disease_code in self._disease_constraints:
            self._disease_constraints[disease_code] = [
                c for c in self._disease_constraints[disease_code]
                if c.constraint_id != constraint_id
            ]

        # 检查是否成功移除（数量减少表示移除了）
        removed = len(self._constraints) < initial_constraint_count

        # 更新最后时间
        if removed:
            self._last_updated = datetime.now().strftime("%Y-%m-%d")
            self._rules_data["last_updated"] = self._last_updated

        return removed

    def export_rules(self, output_file: str) -> None:
        """
        导出规则到文件

        Args:
            output_file: 输出文件路径
        """
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(self._rules_data, f, ensure_ascii=False, indent=2)

    def to_dict(self) -> Dict[str, Any]:
        """
        将规则数据序列化为字典

        Returns:
            规则数据字典
        """
        return self._rules_data


def create_rule_loader(
    rules_file: str,
    schema_file: Optional[str] = None
) -> RuleLoader:
    """
    工厂函数：创建规则加载器

    Args:
        rules_file: 规则库文件路径
        schema_file: 规则格式 Schema 文件路径（可选）

    Returns:
        RuleLoader 实例
    """
    return RuleLoader(rules_file=rules_file, schema_file=schema_file)
