"""
CLI命令：规则库管理

提供规则库的查看、添加、验证、导出和统计功能。
"""

import json
import os
import sys
from pathlib import Path
from typing import Optional

import click

from ..core.rule_parser import RuleLoader, RuleValidationError
from ..core.rule_sanity import RuleSanityChecker


# 默认规则文件路径
DEFAULT_RULES_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "rules",
    "single_disease_qc_rules.json"
)


def get_rule_loader(rules_file: str) -> RuleLoader:
    """
    获取规则加载器实例

    Args:
        rules_file: 规则文件路径

    Returns:
        RuleLoader实例

    Raises:
        click.Abort: 如果规则文件不存在或加载失败
    """
    try:
        return RuleLoader(rules_file=rules_file)
    except FileNotFoundError:
        click.echo(f"错误：规则文件不存在: {rules_file}", err=True)
        raise click.Abort()
    except json.JSONDecodeError as e:
        click.echo(f"错误：规则文件格式错误: {e}", err=True)
        raise click.Abort()


@click.group()
def rule_management():
    """
    规则库管理命令组

    提供规则库的查看、添加、验证、导出和统计功能。
    """
    pass


@rule_management.command("rule-list")
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--disease-code",
    "-d",
    "disease_filter",
    default=None,
    help="仅显示指定病种的规则"
)
def rule_list(rules_file: str, disease_filter: Optional[str]) -> None:
    """
    列出所有规则

    显示规则库中所有规则的基本信息，包括规则ID、病种、约束数量等。
    """
    loader = get_rule_loader(rules_file)

    # 获取原始规则数据（包含disease_code和disease_name）
    rules_data = loader.to_dict()
    diseases_list = rules_data.get("diseases", [])

    # 按病种组织输出
    has_output = False
    for disease in diseases_list:
        disease_code = disease.get("disease_code", "unknown")
        disease_name = disease.get("disease_name", "")

        if disease_filter and disease_code != disease_filter:
            continue

        has_output = True
        constraints = disease.get("constraints", [])

        click.echo(f"\n{'='*60}")
        click.echo(f"病种编码: {disease_code}")
        click.echo(f"病种名称: {disease_name}")
        click.echo(f"约束数量: {len(constraints)}")
        click.echo(f"{'='*60}")

        # 输出每个约束
        click.echo(f"{'约束ID':<20} {'类型':<25} {'严重程度':<10} {'描述'}")
        click.echo("-" * 80)
        for constraint_data in constraints:
            constraint_id = constraint_data.get("constraint_id", "")[:18]
            constraint_type = constraint_data.get("constraint_type", "")[:23]
            severity = constraint_data.get("severity", "")[:8]
            description = constraint_data.get("description", "")[:40]
            click.echo(f"{constraint_id:<20} {constraint_type:<25} {severity:<10} {description}")

    if not has_output:
        click.echo("未找到匹配的规则")


@rule_management.command("rule-add")
@click.option(
    "--rules-file",
    type=click.Path(),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--constraint-file",
    "-f",
    type=click.Path(exists=True),
    default=None,
    help="从JSON文件添加约束"
)
@click.option(
    "--stdin",
    is_flag=True,
    default=False,
    help="从标准输入读取JSON约束数据"
)
@click.option(
    "--disease-code",
    "-d",
    required=True,
    help="病种编码（如 I21.000）"
)
@click.option(
    "--disease-name",
    "-n",
    required=True,
    help="病种名称（如 ST段抬高型心肌梗死）"
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="仅预览，不保存"
)
def rule_add(
    rules_file: str,
    constraint_file: Optional[str],
    stdin: bool,
    disease_code: str,
    disease_name: str,
    dry_run: bool
) -> None:
    """
    添加新规则到规则库

    可以从JSON文件或标准输入读取约束数据，添加到规则库中。
    """
    constraint_data = None

    # 从文件或STDIN读取约束数据
    if constraint_file:
        with open(constraint_file, "r", encoding="utf-8") as f:
            constraint_data = json.load(f)
    elif stdin:
        try:
            constraint_data = json.load(sys.stdin)
        except json.JSONDecodeError as e:
            click.echo(f"错误：无效的JSON格式: {e}", err=True)
            raise click.Abort()
    else:
        click.echo("错误：必须指定 --constraint-file 或 --stdin", err=True)
        raise click.Abort()

    if not isinstance(constraint_data, dict):
        click.echo("错误：约束数据必须是JSON对象", err=True)
        raise click.Abort()

    # 预览约束
    click.echo("\n=== 约束预览 ===")
    click.echo(f"病种编码: {disease_code}")
    click.echo(f"病种名称: {disease_name}")
    click.echo(f"约束ID: {constraint_data.get('constraint_id', 'N/A')}")
    click.echo(f"约束类型: {constraint_data.get('constraint_type', 'N/A')}")
    click.echo(f"严重程度: {constraint_data.get('severity', 'N/A')}")
    click.echo(f"描述: {constraint_data.get('description', 'N/A')}")
    click.echo("=" * 40)

    if dry_run:
        click.echo("\n[DRY-RUN] 预览完成，未保存")
        return

    # 验证约束格式
    try:
        loader = get_rule_loader(rules_file)
        loader.validate_rule_schema({"diseases": [{"disease_code": disease_code, "disease_name": disease_name, "constraints": [constraint_data]}]})
    except RuleValidationError as e:
        click.echo(f"错误：约束格式验证失败: {e}", err=True)
        raise click.Abort()

    # 添加约束到规则文件
    try:
        rules_path = Path(rules_file)
        if rules_path.exists():
            with open(rules_path, "r", encoding="utf-8") as f:
                rules_data = json.load(f)
        else:
            rules_data = {"diseases": []}

        # 查找或创建病种
        target_disease = None
        for disease in rules_data.get("diseases", []):
            if disease["disease_code"] == disease_code:
                target_disease = disease
                break

        if target_disease is None:
            target_disease = {
                "disease_code": disease_code,
                "disease_name": disease_name,
                "description": f"{disease_name} 质控规则",
                "constraints": []
            }
            rules_data["diseases"].append(target_disease)

        # 添加约束
        target_disease["constraints"].append(constraint_data)

        # 保存
        with open(rules_path, "w", encoding="utf-8") as f:
            json.dump(rules_data, f, ensure_ascii=False, indent=2)

        click.echo(f"\n约束已成功添加到规则库: {rules_file}")

    except Exception as e:
        click.echo(f"错误：保存规则失败: {e}", err=True)
        raise click.Abort()


@rule_management.command("rule-validate")
@click.option(
    "--rules-file",
    "-f",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    default=False,
    help="显示详细验证信息"
)
def rule_validate(rules_file: str, verbose: bool) -> None:
    """
    验证规则文件格式是否合法

    检查规则JSON文件是否符合规定的格式和结构。
    """
    if verbose:
        click.echo(f"正在验证规则文件: {rules_file}")

    try:
        loader = RuleLoader(rules_file=rules_file)

        # 执行验证
        with open(rules_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        loader.validate_rule_schema(data)

        # 获取统计信息
        info = loader.get_rule_info()

        click.echo("\n✅ 规则文件格式验证通过！")
        click.echo(f"\n规则库信息:")
        click.echo(f"  病种数量: {info['disease_count']}")
        click.echo(f"  约束总数: {info['constraint_count']}")

        if verbose:
            click.echo(f"\n按类型分布:")
            for ctype, count in info["constraints_by_type"].items():
                click.echo(f"  {ctype}: {count}")

            click.echo(f"\n按严重程度分布:")
            for severity, count in info["constraints_by_severity"].items():
                click.echo(f"  {severity}: {count}")

    except FileNotFoundError:
        click.echo(f"错误：规则文件不存在: {rules_file}", err=True)
        raise click.Abort()
    except json.JSONDecodeError as e:
        click.echo(f"错误：JSON格式错误: {e}", err=True)
        raise click.Abort()
    except RuleValidationError as e:
        click.echo(f"\n❌ 规则文件验证失败: {e}", err=True)
        raise click.Abort()


@rule_management.command("rule-export")
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="源规则库JSON文件路径"
)
@click.option(
    "--output",
    "-o",
    required=True,
    type=click.Path(),
    help="导出目标文件路径"
)
@click.option(
    "--pretty",
    is_flag=True,
    default=True,
    help="格式化输出（缩进2空格）"
)
def rule_export(rules_file: str, output: str, pretty: bool) -> None:
    """
    导出规则到指定文件

    将规则库复制到指定位置，支持格式化输出。
    """
    try:
        loader = get_rule_loader(rules_file)
        loader.export_rules(output)

        indent = 2 if pretty else None
        with open(output, "r", encoding="utf-8") as f:
            data = json.load(f)

        with open(output, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)

        click.echo(f"规则已导出到: {output}")

        # 显示导出统计
        info = loader.get_rule_info()
        click.echo(f"导出内容: {info['disease_count']} 个病种, {info['constraint_count']} 条约束")

    except Exception as e:
        click.echo(f"错误：导出失败: {e}", err=True)
        raise click.Abort()


@rule_management.command("rule-stats")
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["table", "json"]),
    default="table",
    help="输出格式：table（表格）、json（JSON）"
)
def rule_stats(rules_file: str, output_format: str) -> None:
    """
    显示规则库统计信息

    展示规则库的统计摘要，包括病种数量、约束数量、按类型和严重程度分布等。
    """
    loader = get_rule_loader(rules_file)
    info = loader.get_rule_info()

    if output_format == "json":
        output = json.dumps(info, ensure_ascii=False, indent=2)
        click.echo(output)
        return

    # 表格格式输出
    click.echo("\n" + "=" * 50)
    click.echo("规则库统计报告")
    click.echo("=" * 50)

    click.echo(f"\n【基本信息】")
    click.echo(f"  规则版本: {info.get('rule_version', 'N/A')}")
    click.echo(f"  最后更新: {info.get('last_updated', 'N/A')}")
    click.echo(f"  病种数量: {info['disease_count']}")
    click.echo(f"  约束总数: {info['constraint_count']}")

    click.echo(f"\n【按约束类型分布】")
    type_names = {
        "medication_contraindication": "用药禁忌",
        "dosage_limit": "剂量上限",
        "lab_value_conflict": "检验值冲突"
    }
    for ctype, count in info["constraints_by_type"].items():
        type_name = type_names.get(ctype, ctype)
        click.echo(f"  {type_name} ({ctype}): {count}")

    click.echo(f"\n【按严重程度分布】")
    severity_names = {
        "critical": "严重",
        "major": "重要",
        "warning": "警告"
    }
    for severity, count in info["constraints_by_severity"].items():
        severity_name = severity_names.get(severity, severity)
        emoji = "🔴" if severity == "critical" else ("🟡" if severity == "major" else "⚪")
        click.echo(f"  {emoji} {severity_name}: {count}")

    click.echo(f"\n【按病种分布】")
    disease_codes = loader.get_disease_codes()
    for code in disease_codes:
        constraints = loader.get_constraints_by_disease(code)
        count = len(constraints)
        # 尝试获取病种名称
        disease_name = code
        for c in constraints:
            c_dict = c.to_dict()
            if "disease_name" in c_dict:
                disease_name = c_dict.get("disease_name", code)
                break
        click.echo(f"  {code}: {disease_name} ({count}条约束)")

    click.echo("\n" + "=" * 50)


@rule_management.command("rule-inspect")
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["table", "json"]),
    default="table",
    help="输出格式：table（表格）、json（JSON）"
)
@click.option(
    "--severity",
    "-s",
    "severity_filter",
    type=click.Choice(["all", "error", "warning"]),
    default="all",
    help="仅显示指定严重程度的问题"
)
def rule_inspect(rules_file: str, output_format: str, severity_filter: str) -> None:
    """
    运行规则合理性检查

    检测规则库中的矛盾规则、死规则和循环依赖，生成健康报告。
    """
    try:
        checker = RuleSanityChecker(rules_file)
        report = checker.check_all()

        if output_format == "json":
            # JSON 格式输出
            output = report.to_dict()
            if severity_filter == "error":
                output["issues"] = [i for i in output["issues"] if i.get("severity") == "error"]
            elif severity_filter == "warning":
                output["issues"] = [i for i in output["issues"] if i.get("severity") == "warning"]
            click.echo(json.dumps(output, ensure_ascii=False, indent=2))
            return

        # 表格格式输出
        report_text = checker.generate_report_text(report)
        click.echo(report_text)

        # 显示过滤信息
        if severity_filter != "all":
            click.echo(f"\n（已过滤，仅显示 {severity_filter} 级别问题）")

        # 返回码指示健康状态
        if not report.is_healthy:
            raise SystemExit(1)

    except FileNotFoundError:
        click.echo(f"错误：规则文件不存在: {rules_file}", err=True)
        raise click.Abort()
    except Exception as e:
        click.echo(f"错误：检查失败: {e}", err=True)
        raise click.Abort()


if __name__ == "__main__":
    rule_management()


@rule_management.command("rule-add-interactive")
@click.option(
    "--rules-file",
    type=click.Path(),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="仅预览，不保存"
)
def rule_add_interactive(rules_file: str, dry_run: bool) -> None:
    """
    交互式添加新规则

    通过引导式问答收集规则参数，无须手动编写JSON。
    """
    click.echo("\n=== 交互式规则添加 ===")
    click.echo("按提示输入规则信息，完成后可预览确认。\n")

    # 收集基础信息
    disease_code = click.prompt("病种编码（如 I21.000）", type=str)
    disease_name = click.prompt("病种名称（如 ST段抬高型心肌梗死）", type=str)
    constraint_id = click.prompt("约束ID（如 STEMI-NEW-001）", type=str)
    constraint_type = click.prompt(
        "约束类型",
        type=click.Choice(["medication_contraindication", "dosage_limit", "lab_value_conflict", "time_window"]),
    )
    severity = click.prompt(
        "严重程度",
        type=click.Choice(["critical", "major", "warning"]),
    )
    description = click.prompt("约束描述", type=str)

    # 收集约束类型特定信息
    forbidden_items = []
    applicable_drugs = []
    max_daily_dose = None
    dose_unit = None
    time_window_hours = None
    recommendations = []

    if constraint_type == "medication_contraindication":
        click.echo("\n--- 用药禁忌信息 ---")
        forbidden_input = click.prompt("禁忌药品列表（用逗号分隔，如 华法林,阿司匹林）", default="", type=str)
        if forbidden_input:
            forbidden_items = [item.strip() for item in forbidden_input.split(",")]

        applicable_input = click.prompt("适用药品（与禁忌配合使用，用逗号分隔）", default="", type=str)
        if applicable_input:
            applicable_drugs = [item.strip() for item in applicable_input.split(",")]

        rec_input = click.prompt("整改建议（用逗号分隔）", default="", type=str)
        if rec_input:
            recommendations = [item.strip() for item in rec_input.split(",")]

    elif constraint_type == "dosage_limit":
        click.echo("\n--- 剂量上限信息 ---")
        drug_name = click.prompt("药品名称", type=str)
        forbidden_items = [drug_name]

        max_daily_dose = click.prompt("最大日剂量", type=float)
        dose_unit = click.prompt("剂量单位（如 mg）", default="mg", type=str)

        rec_input = click.prompt("整改建议（用逗号分隔）", default="", type=str)
        if rec_input:
            recommendations = [item.strip() for item in rec_input.split(",")]

    elif constraint_type == "time_window":
        click.echo("\n--- 时间窗信息 ---")
        time_window_hours = click.prompt("时间窗口（小时）", type=float)

        rec_input = click.prompt("整改建议（用逗号分隔）", default="", type=str)
        if rec_input:
            recommendations = [item.strip() for item in rec_input.split(",")]

    # 构建约束数据
    constraint_data = {
        "constraint_id": constraint_id,
        "constraint_type": constraint_type,
        "severity": severity,
        "description": description,
    }

    if forbidden_items:
        constraint_data["forbidden_items"] = forbidden_items
    if applicable_drugs:
        constraint_data["applicable_drugs"] = applicable_drugs
    if max_daily_dose is not None:
        constraint_data["max_daily_dose"] = max_daily_dose
    if dose_unit:
        constraint_data["dose_unit"] = dose_unit
    if time_window_hours is not None:
        constraint_data["time_window_hours"] = time_window_hours
    if recommendations:
        constraint_data["recommendations"] = recommendations

    # 预览
    click.echo("\n=== 规则预览 ===")
    click.echo(f"病种编码: {disease_code}")
    click.echo(f"病种名称: {disease_name}")
    for key, value in constraint_data.items():
        click.echo(f"  {key}: {value}")
    click.echo("=" * 40)

    if dry_run:
        click.echo("\n[DRY-RUN] 预览完成，未保存")
        return

    # 确认保存
    if not click.confirm("\n确认保存到规则库？"):
        click.echo("已取消保存")
        return

    # 验证格式
    try:
        loader = get_rule_loader(rules_file)
        loader.validate_rule_schema(
            {"diseases": [{"disease_code": disease_code, "disease_name": disease_name, "constraints": [constraint_data]}]}
        )
    except RuleValidationError as e:
        click.echo(f"错误：约束格式验证失败: {e}", err=True)
        raise click.Abort()

    # 保存
    try:
        rules_path = Path(rules_file)
        if rules_path.exists():
            with open(rules_path, "r", encoding="utf-8") as f:
                rules_data = json.load(f)
        else:
            rules_data = {"diseases": []}

        target_disease = None
        for disease in rules_data.get("diseases", []):
            if disease["disease_code"] == disease_code:
                target_disease = disease
                break

        if target_disease is None:
            target_disease = {
                "disease_code": disease_code,
                "disease_name": disease_name,
                "description": f"{disease_name} 质控规则",
                "constraints": []
            }
            rules_data["diseases"].append(target_disease)

        target_disease["constraints"].append(constraint_data)

        with open(rules_path, "w", encoding="utf-8") as f:
            json.dump(rules_data, f, ensure_ascii=False, indent=2)

        click.echo(f"\n规则已成功添加到规则库: {rules_file}")

    except Exception as e:
        click.echo(f"错误：保存规则失败: {e}", err=True)
        raise click.Abort()