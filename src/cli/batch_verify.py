"""
CLI命令：批量验证患者记录

批量验证患者记录是否违反质控约束，输出汇总Ledger和统计摘要。
"""

import json
import os
from pathlib import Path
from typing import Optional

import click

from ..core.solver import Solver
from ..core.ledger_formatter import LedgerFormatter
from ..core.webhook import WebhookClient
from ..core.audit_logger import AuditLogger
from ..core.config import config


# 默认规则文件路径
DEFAULT_RULES_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "rules",
    "single_disease_qc_rules.json"
)


def load_patient_records_from_file(data_file: str) -> list:
    """
    从JSON文件加载患者记录

    Args:
        data_file: JSON文件路径

    Returns:
        患者记录列表

    Raises:
        FileNotFoundError: 文件不存在
        json.JSONDecodeError: JSON格式错误
    """
    with open(data_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # 兼容两种格式：直接是 patients 数组，或包装在 {patients: [...]} 对象中
    if isinstance(data, list):
        return data
    elif isinstance(data, dict):
        if "patients" in data:
            return data["patients"]
        elif "records" in data:
            return data["records"]
        else:
            # 尝试直接作为单条记录处理
            return [data]
    else:
        return []


def enrich_patient_record(record: dict, base_dir: str) -> dict:
    """
    补充患者记录，合并诊断和医嘱数据

    Args:
        record: 患者记录
        base_dir: 基础目录

    Returns:
        补充后的患者记录
    """
    patient_id = record.get("patient_id", "UNKNOWN")

    # 如果记录中没有医嘱，尝试从样本数据加载
    if "orders" not in record or not record["orders"]:
        orders_file = os.path.join(base_dir, "data", "samples", "patient_orders.json")
        if os.path.exists(orders_file):
            with open(orders_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for patient in data.get("patients", []):
                    if patient["patient_id"] == patient_id:
                        record["orders"] = patient.get("orders", [])
                        break

    # 如果记录中没有诊断，尝试从样本数据加载
    if "diagnoses" not in record or not record["diagnoses"]:
        diagnoses_file = os.path.join(base_dir, "data", "samples", "patient_diagnoses.json")
        if os.path.exists(diagnoses_file):
            with open(diagnoses_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for patient in data.get("patients", []):
                    if patient["patient_id"] == patient_id:
                        record["diagnoses"] = patient.get("diagnoses", [])
                        break

    # 如果记录中没有检验结果，尝试从样本数据加载
    if "lab_results" not in record or not record["lab_results"]:
        labs_file = os.path.join(base_dir, "data", "samples", "patient_lab_results.json")
        if os.path.exists(labs_file):
            with open(labs_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for patient in data.get("patients", []):
                    if patient["patient_id"] == patient_id:
                        lab_dict = {}
                        for lab in patient.get("lab_results", []):
                            lab_dict[lab["lab_test_name"]] = {
                                "value": lab["value"],
                                "unit": lab.get("unit")
                            }
                        record["lab_results"] = lab_dict
                        break

    return record


@click.command()
@click.option(
    "--data-file",
    "-f",
    required=True,
    type=click.Path(exists=True),
    help="患者记录JSON文件路径"
)
@click.option(
    "--output-dir",
    "-o",
    "output_dir",
    type=click.Path(),
    default=None,
    help="输出目录：每个患者的违规Ledger保存到单独文件"
)
@click.option(
    "--summary-only",
    is_flag=True,
    default=False,
    help="只输出统计摘要，不显示详情"
)
@click.option(
    "--filter-disease",
    "-d",
    "filter_disease",
    type=str,
    default=None,
    help="只验证指定病种的规则（如 I21.000、STEMI）"
)
@click.option(
    "--format",
    "-fmt",
    "output_format",
    type=click.Choice(["table", "json", "csv"]),
    default="table",
    help="输出格式：table（表格）、json（JSON）、csv（CSV）"
)
@click.option(
    "--page-size",
    "-p",
    type=int,
    default=10,
    help="分页显示每页记录数（仅table格式）"
)
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--webhook-url",
    type=str,
    default=None,
    help="严重违规告警 Webhook URL（也可通过环境变量 WEBHOOK_URL 配置）"
)
@click.option(
    "--no-cache",
    is_flag=True,
    default=False,
    help="禁用缓存，强制重新计算所有验证结果"
)
def batch_verify(
    data_file: str,
    output_dir: Optional[str],
    summary_only: bool,
    filter_disease: Optional[str],
    output_format: str,
    page_size: int,
    rules_file: str,
    webhook_url: Optional[str] = None,
    no_cache: bool = False
) -> None:
    """
    批量验证患者记录是否违反质控约束

    从JSON文件加载患者记录（包括诊断、医嘱、检验结果），
    批量执行CSP约束验证，输出汇总Ledger和统计摘要。

    \b
    示例：
      qsce batch-verify -f data/patients.json
      qsce batch-verify -f data/patients.json --summary-only
      qsce batch-verify -f data/patients.json -o output/
      qsce batch-verify -f data/patients.json --filter-disease STEMI
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

    # 初始化求解器（使用配置中的缓存TTL）
    try:
        solver = Solver(
            rules_file=rules_file,
            cache_ttl=config.CACHE_TTL,
            cache_enabled=not no_cache
        )
    except FileNotFoundError:
        click.echo(f"错误：规则文件不存在: {rules_file}", err=True)
        raise click.Abort()
    except json.JSONDecodeError as e:
        click.echo(f"错误：规则文件格式错误: {e}", err=True)
        raise click.Abort()

    # 显示缓存状态
    if no_cache:
        click.echo("缓存已禁用（--no-cache）")
    else:
        cache_stats = solver.get_cache_stats()
        click.echo(f"缓存已启用（TTL: {cache_stats['ttl']}秒）")

    # 加载患者记录
    try:
        raw_records = load_patient_records_from_file(data_file)
    except FileNotFoundError:
        click.echo(f"错误：数据文件不存在: {data_file}", err=True)
        raise click.Abort()
    except json.JSONDecodeError as e:
        click.echo(f"错误：数据文件格式错误: {e}", err=True)
        raise click.Abort()

    if not raw_records:
        click.echo("警告：数据文件中没有找到患者记录")
        return

    # 补充患者记录（合并诊断、医嘱、检验结果）
    enriched_records = []
    for record in raw_records:
        enriched = enrich_patient_record(record, base_dir)
        # 如果指定了病种过滤，只保留匹配的记录
        if filter_disease:
            diagnoses = enriched.get("diagnoses", [])
            disease_codes = [d.get("diagnosis_code") for d in diagnoses]
            if filter_disease not in disease_codes:
                continue
        enriched_records.append(enriched)

    if not enriched_records:
        click.echo(f"警告：没有找到与病种 {filter_disease} 匹配的患者记录")
        return

    click.echo(f"正在验证 {len(enriched_records)} 条患者记录...")

    # 批量验证（计时）
    import time
    start_time = time.time()
    results = solver.verify_batch(
        patient_records=enriched_records,
        disease_code=filter_disease
    )
    batch_processing_time_ms = (time.time() - start_time) * 1000

    # 创建输出目录
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    # 获取病种名称映射
    disease_names = {}
    disease_names_file = os.path.join(base_dir, "rules", "single_disease_qc_rules.json")
    if os.path.exists(disease_names_file):
        with open(disease_names_file, "r", encoding="utf-8") as f:
            rules_data = json.load(f)
            for disease in rules_data.get("diseases", []):
                disease_names[disease["disease_code"]] = disease.get("disease_name", disease["disease_code"])

    # 记录审计日志（每个患者）- 在 disease_names 构建之后
    audit_logger = AuditLogger()
    avg_processing_time_ms = batch_processing_time_ms / len(enriched_records) if enriched_records else 0

    # 为每个患者记录审计日志
    for record in enriched_records:
        patient_id = record.get("patient_id", "UNKNOWN")
        diagnosis_code = record.get("disease_code") or filter_disease or "UNKNOWN"
        diagnosis_name = disease_names.get(diagnosis_code, diagnosis_code)

        # 从violation_details中找到该患者的违规
        patient_violations = [
            v for v in results.get("violation_details", [])
            if v.get("patient_id") == patient_id
        ]

        violations_count = len(patient_violations)
        severity_breakdown = {"critical": 0, "major": 0, "warning": 0}
        for v in patient_violations:
            severity = v.get("severity", "warning")
            if severity in severity_breakdown:
                severity_breakdown[severity] += 1

        # 获取医嘱列表
        orders_for_audit = record.get("orders", [])

        audit_logger.log_verification(
            patient_id=patient_id,
            diagnosis_code=diagnosis_code,
            diagnosis_name=diagnosis_name,
            orders=orders_for_audit,
            violations_count=violations_count,
            severity_breakdown=severity_breakdown,
            violations=patient_violations,
            user_ip="cli",
            department="命令行",
            processing_time_ms=avg_processing_time_ms
        )

    # 输出统计摘要
    _print_summary(results, disease_names)

    # 如果指定了输出目录，为每个患者保存单独的Ledger
    if output_dir:
        _save_individual_ledgers(enriched_records, results, output_dir, output_format, disease_names)

    # 如果不是只显示摘要，显示违规详情
    if not summary_only and results.get("violation_details"):
        click.echo("\n" + "=" * 80)
        click.echo("违规详情")
        click.echo("=" * 80)

        _print_violation_details(results, output_format, page_size, disease_names)
    elif not summary_only:
        click.echo("\n所有患者记录均无违规。")

    # 发送 Webhook 告警（如果有严重违规）
    if webhook_url and results.get("violation_details"):
        webhook_client = WebhookClient(webhook_url=webhook_url)
        if webhook_client.is_enabled():
            # 筛选严重违规
            critical_violations = [
                v for v in results["violation_details"]
                if v.get("severity") == "critical"
            ]
            if critical_violations:
                # 按患者分组发送告警
                by_patient = {}
                for v in critical_violations:
                    pid = v.get("patient_id", "unknown")
                    if pid not in by_patient:
                        by_patient[pid] = []
                    by_patient[pid].append(v)

                for pid, patient_violations in by_patient.items():
                    # 获取该患者对应的病种信息
                    patient_disease_code = None
                    patient_disease_name = None
                    for record in enriched_records:
                        if record.get("patient_id") == pid:
                            patient_disease_code = record.get("disease_code")
                            patient_disease_name = disease_names.get(patient_disease_code, patient_disease_name)
                            break

                    success = webhook_client.send_alert_from_dict(
                        violations=patient_violations,
                        patient_id=pid,
                        disease_code=patient_disease_code,
                        disease_name=patient_disease_name
                    )
                    if success:
                        click.echo(f"✓ 严重违规告警已发送至: {webhook_url} (患者 {pid})")
                    else:
                        click.echo(f"⚠ 严重违规告警发送失败（详见日志）", err=True)

    # 如果有违规记录，返回非零退出码
    if results.get("records_with_violations", 0) > 0:
        raise SystemExit(1)


def _print_summary(results: dict, disease_names: dict) -> None:
    """打印统计摘要"""
    click.echo("\n" + "=" * 80)
    click.echo("批量验证统计摘要")
    click.echo("=" * 80)
    click.echo(f"总记录数: {results.get('total_records', 0)}")
    click.echo(f"有违规记录数: {results.get('records_with_violations', 0)}")
    click.echo(f"违规总条数: {results.get('total_violations', 0)}")

    # 按严重程度统计
    by_severity = results.get("violations_by_severity", {})
    if by_severity:
        click.echo("\n按严重程度:")
        severity_labels = {"critical": "🔴 严重", "major": "🟠 主要", "warning": "🟡 警告"}
        for sev, count in sorted(by_severity.items(), key=lambda x: ["critical", "major", "warning"].index(x[0])):
            label = severity_labels.get(sev, sev)
            click.echo(f"  {label}: {count}")

    # 按类型统计
    by_type = results.get("violations_by_type", {})
    if by_type:
        click.echo("\n按约束类型:")
        type_labels = {
            "medication_contraindication": "用药禁忌",
            "dosage_limit": "剂量上限",
            "lab_value_conflict": "检验值冲突"
        }
        for ctype, count in sorted(by_type.items()):
            label = type_labels.get(ctype, ctype)
            click.echo(f"  {label}: {count}")

    # 按病种统计
    by_disease = results.get("violations_by_disease", {})
    if by_disease:
        click.echo("\n按病种:")
        for dcode, count in sorted(by_disease.items()):
            dname = disease_names.get(dcode, dcode)
            click.echo(f"  {dname} ({dcode}): {count}")


def _save_individual_ledgers(
    records: list,
    results: dict,
    output_dir: str,
    output_format: str,
    disease_names: dict
) -> None:
    """为每个患者保存单独的Ledger文件"""
    # 按患者ID索引违规详情
    violations_by_patient = {}
    for v in results.get("violation_details", []):
        pid = v.get("patient_id")
        if pid not in violations_by_patient:
            violations_by_patient[pid] = []
        violations_by_patient[pid].append(v)

    saved_count = 0
    for record in records:
        patient_id = record.get("patient_id", "UNKNOWN")
        violations = violations_by_patient.get(patient_id, [])

        if not violations:
            continue

        # 根据格式生成输出
        if output_format == "json":
            content = json.dumps({
                "patient_id": patient_id,
                "total_violations": len(violations),
                "violations": violations,
                "disease_names": disease_names
            }, ensure_ascii=False, indent=2)
            ext = "json"
        elif output_format == "csv":
            content = _generate_csv_for_violations(violations)
            ext = "csv"
        else:
            content = _generate_table_for_violations(violations, disease_names)
            ext = "txt"

        # 保存文件
        filename = f"{patient_id}_ledger.{ext}"
        filepath = os.path.join(output_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        saved_count += 1

    click.echo(f"\n已保存 {saved_count} 个患者的Ledger文件到: {output_dir}")


def _generate_table_for_violations(violations: list, disease_names: dict) -> str:
    """为违规列表生成表格字符串（直接从dict）"""
    if not violations:
        return "═══ 台账为空（无违规记录）═══"

    max_width = 120
    lines = []

    # 表头
    lines.append("═" * max_width)
    lines.append(f"{'患者ID':<10} {'约束ID':<12} {'类型':<10} {'严重程度':<10} {'违规项目':<25} {'描述':<45}")
    lines.append("═" * max_width)

    severity_labels = {"critical": "🔴 严重", "major": "🟠 主要", "warning": "🟡 警告"}
    type_labels = {
        "medication_contraindication": "用药禁忌",
        "dosage_limit": "剂量上限",
        "lab_value_conflict": "检验值冲突"
    }

    for v in violations:
        pid = v.get("patient_id", "")
        cid = v.get("constraint_id", "")
        ctype = type_labels.get(v.get("constraint_type", ""), v.get("constraint_type", ""))
        severity = severity_labels.get(v.get("severity", ""), v.get("severity", ""))
        violated = ", ".join(v.get("violated_items", [])[:2])
        if len(violated) > 22:
            violated = violated[:19] + "..."
        desc = v.get("description", "")
        if len(desc) > 43:
            desc = desc[:40] + "..."

        lines.append(f"{pid:<10} {cid:<12} {ctype:<10} {severity:<10} {violated:<25} {desc:<45}")

    lines.append("═" * max_width)
    return "\n".join(lines)


def _generate_csv_for_violations(violations: list) -> str:
    """为违规列表生成CSV字符串（直接从dict）"""
    import csv
    import io

    output = io.StringIO()
    fieldnames = [
        "patient_id", "constraint_id", "constraint_type", "severity",
        "description", "violated_items", "recommendations",
        "disease_code", "disease_name"
    ]

    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for v in violations:
        writer.writerow({
            "patient_id": v.get("patient_id", ""),
            "constraint_id": v.get("constraint_id", ""),
            "constraint_type": v.get("constraint_type", ""),
            "severity": v.get("severity", ""),
            "description": v.get("description", ""),
            "violated_items": "|".join(v.get("violated_items", [])),
            "recommendations": "|".join(v.get("recommendations", [])) if v.get("recommendations") else "",
            "disease_code": v.get("disease_code", ""),
            "disease_name": ""
        })

    return output.getvalue()


def _print_violation_details(
    results: dict,
    output_format: str,
    page_size: int,
    disease_names: dict
) -> None:
    """分页打印违规详情"""
    violations = results.get("violation_details", [])
    total = len(violations)
    page = 0

    while page * page_size < total:
        start = page * page_size
        end = min(start + page_size, total)
        page_violations = violations[start:end]

        if output_format == "json":
            click.echo(json.dumps({
                "page": page + 1,
                "total_pages": (total + page_size - 1) // page_size,
                "violations": page_violations
            }, ensure_ascii=False, indent=2))
        elif output_format == "csv":
            _print_violations_as_csv(page_violations)
        else:
            _print_violations_as_table(page_violations, disease_names, page + 1, start + 1, end)

        page += 1

        # 分页提示
        if page * page_size < total:
            if click.confirm("显示下一页?"):
                continue
            else:
                break


def _print_violations_as_table(violations: list, disease_names: dict, page_num: int, start: int, end: int) -> None:
    """打印违规表格（直接从dict）"""
    if not violations:
        return

    click.echo(f"\n-- 第 {page_num} 页 (记录 {start}-{end}) --")

    # 表头
    max_width = 120
    header = "═" * max_width + "\n"
    header += f"{'患者ID':<10} {'约束ID':<12} {'类型':<10} {'严重程度':<10} {'违规项目':<25} {'描述':<45}\n"
    header += "═" * max_width

    click.echo(header)

    severity_labels = {"critical": "🔴 严重", "major": "🟠 主要", "warning": "🟡 警告"}
    type_labels = {
        "medication_contraindication": "用药禁忌",
        "dosage_limit": "剂量上限",
        "lab_value_conflict": "检验值冲突"
    }

    for v in violations:
        pid = v.get("patient_id", "")
        cid = v.get("constraint_id", "")
        ctype = type_labels.get(v.get("constraint_type", ""), v.get("constraint_type", ""))
        severity = severity_labels.get(v.get("severity", ""), v.get("severity", ""))
        violated = ", ".join(v.get("violated_items", [])[:2])
        if len(violated) > 22:
            violated = violated[:19] + "..."
        desc = v.get("description", "")
        if len(desc) > 43:
            desc = desc[:40] + "..."

        line = f"{pid:<10} {cid:<12} {ctype:<10} {severity:<10} {violated:<25} {desc:<45}"
        click.echo(line)

    click.echo("═" * max_width)


def _print_violations_as_csv(violations: list) -> None:
    """打印违规CSV（直接从dict）"""
    import csv
    import io

    if not violations:
        return

    output = io.StringIO()
    fieldnames = [
        "patient_id", "constraint_id", "constraint_type", "severity",
        "description", "violated_items", "recommendations",
        "disease_code", "disease_name"
    ]

    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for v in violations:
        writer.writerow({
            "patient_id": v.get("patient_id", ""),
            "constraint_id": v.get("constraint_id", ""),
            "constraint_type": v.get("constraint_type", ""),
            "severity": v.get("severity", ""),
            "description": v.get("description", ""),
            "violated_items": "|".join(v.get("violated_items", [])),
            "recommendations": "|".join(v.get("recommendations", [])) if v.get("recommendations") else "",
            "disease_code": v.get("disease_code", ""),
            "disease_name": ""
        })

    click.echo(output.getvalue())
