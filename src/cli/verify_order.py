"""
CLI命令：验证单条医嘱

验证单条医嘱是否违反质控约束，输出Ledger式违规清单。
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Any, Dict

import click

from ..core.solver import Solver
from ..core.variables import (
    PatientStateVar, OrderVar, DiagnosisVar, DiagnosisType,
    create_patient_state_from_lab, create_order_from_dict, create_diagnosis_from_dict,
    VarType
)
from ..core.ledger_formatter import LedgerFormatter
from ..core.fhir_adapter import FHIRAdapter, is_fhir_format, FHIRMedicationRequest, FHIRParseError
from ..core.webhook import WebhookClient
from ..core.audit_logger import AuditLogger


# 默认规则文件路径
DEFAULT_RULES_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "rules",
    "single_disease_qc_rules.json"
)


def load_patient_context(patient_id: str) -> tuple:
    """
    从样本数据加载患者上下文（诊断、检验结果）

    Args:
        patient_id: 患者ID

    Returns:
        (diagnoses, patient_state) 元组
    """
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

    # 加载诊断
    diagnoses = []
    diagnoses_file = os.path.join(base_dir, "data", "samples", "patient_diagnoses.json")
    if os.path.exists(diagnoses_file):
        with open(diagnoses_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            for patient in data.get("patients", []):
                if patient["patient_id"] == patient_id:
                    diagnoses = [
                        create_diagnosis_from_dict(d)
                        for d in patient.get("diagnoses", [])
                    ]
                    break

    # 加载检验结果
    patient_state = {}
    labs_file = os.path.join(base_dir, "data", "samples", "patient_lab_results.json")
    if os.path.exists(labs_file):
        with open(labs_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            for patient in data.get("patients", []):
                if patient["patient_id"] == patient_id:
                    for lab in patient.get("lab_results", []):
                        patient_state[lab["lab_test_name"]] = create_patient_state_from_lab(
                            lab["lab_test_name"],
                            lab["value"],
                            lab.get("unit")
                        )
                    break

    return diagnoses, patient_state


@click.command()
@click.option(
    "--patient-id",
    "-p",
    required=True,
    help="患者ID（如 P001）"
)
@click.option(
    "--diagnosis-code",
    "-d",
    required=True,
    help="诊断编码（如 I21.000、STEMI）"
)
@click.option(
    "--drug-name",
    required=True,
    help="药品名称（如 华法林、氯吡格雷）"
)
@click.option(
    "--dosage",
    "-dos",
    required=True,
    type=float,
    help="剂量数值（如 75）"
)
@click.option(
    "--unit",
    "-u",
    required=True,
    help="剂量单位（如 mg、mg/kg）"
)
@click.option(
    "--route",
    "-r",
    required=True,
    help="给药途径（如 口服、静脉推注）"
)
@click.option(
    "--format",
    "-f",
    "output_format",
    type=click.Choice(["table", "json", "csv"]),
    default="table",
    help="输出格式：table（表格）、json（JSON）、csv（CSV）"
)
@click.option(
    "--output",
    "-o",
    "output_file",
    type=click.Path(),
    default=None,
    help="输出到文件（默认输出到控制台）"
)
@click.option(
    "--export-pdf",
    "pdf_file",
    type=click.Path(),
    default=None,
    help="导出违规台账为 PDF 文件"
)
@click.option(
    "--rules-file",
    type=click.Path(exists=True),
    default=DEFAULT_RULES_FILE,
    help="规则库JSON文件路径"
)
@click.option(
    "--load-context",
    is_flag=True,
    default=False,
    help="从样本数据加载患者诊断和检验结果上下文"
)
@click.option(
    "--egfr",
    type=float,
    default=None,
    help="患者eGFR值（ml/min/1.73m²），用于肾功能相关约束检查"
)
@click.option(
    "--potassium",
    type=float,
    default=None,
    help="患者血钾值（mmol/L），用于电解质相关约束检查"
)
@click.option(
    "--input-format",
    "-if",
    "input_format",
    type=click.Choice(["json", "fhir"]),
    default="json",
    help="输入格式：json（内部JSON格式）、fhir（HL7 FHIR R4 MedicationRequest格式）"
)
@click.option(
    "--fhir-file",
    type=click.Path(exists=True),
    default=None,
    help="FHIR格式医嘱文件路径（与 --input-format=fhir 配合使用）"
)
@click.option(
    "--webhook-url",
    type=str,
    default=None,
    help="严重违规告警 Webhook URL（也可通过环境变量 WEBHOOK_URL 配置）"
)
def verify_order(
    patient_id: str,
    diagnosis_code: str,
    drug_name: str,
    dosage: float,
    unit: str,
    route: str,
    output_format: str,
    output_file: Optional[str],
    pdf_file: Optional[str],
    rules_file: str,
    load_context: bool,
    egfr: Optional[float],
    potassium: Optional[float],
    input_format: str = "json",
    fhir_file: Optional[str] = None,
    webhook_url: Optional[str] = None
) -> None:
    """
    验证单条医嘱是否违反质控约束

    根据诊断编码和医嘱信息，检查是否违反单病种质控规则，
    输出Ledger式违规清单供医务科和质控科整改参考。

    \b
    示例：
      qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服
      qsce verify-order -p P002 -d E11.900 --drug-name 二甲双胍 --dosage 500 --unit mg --route 口服 --egfr 25
    """
    # 初始化求解器
    try:
        solver = Solver(rules_file=rules_file)
    except FileNotFoundError:
        click.echo(f"错误：规则文件不存在: {rules_file}", err=True)
        raise click.Abort()
    except json.JSONDecodeError as e:
        click.echo(f"错误：规则文件格式错误: {e}", err=True)
        raise click.Abort()

    # FHIR 格式输入处理
    fhir_adapter = FHIRAdapter()

    if input_format == "fhir" or (fhir_file and not is_fhir_format({"patient_id": patient_id})):
        # 读取 FHIR 文件或使用内置 FHIR 数据
        fhir_data: Dict[str, Any]

        if fhir_file:
            try:
                with open(fhir_file, "r", encoding="utf-8") as f:
                    fhir_data = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError) as e:
                click.echo(f"错误：FHIR文件读取失败: {e}", err=True)
                raise click.Abort()
        else:
            # 直接使用命令行参数构建朴素 FHIR 格式
            fhir_data = {
                "resourceType": "MedicationRequest",
                "id": f"AUTO-{patient_id}",
                "status": "active",
                "intent": "order",
                "medicationCodeableConcept": {
                    "coding": [{
                        "code": "",
                        "display": drug_name
                    }]
                },
                "subject": {"reference": f"Patient/{patient_id}"},
                "authoredOn": datetime.now().isoformat(),
                "dosageInstruction": [{
                    "text": f"{dosage}{unit}",
                    "route": {"coding": [{"display": route}]},
                    "doseAndRate": [{
                        "doseQuantity": {"value": dosage, "unit": unit}
                    }]
                }]
            }

        # 检测是否为 FHIR Bundle
        if fhir_data.get("resourceType") == "Bundle":
            # 处理 Bundle
            requests = fhir_adapter.parse_bundle(fhir_data)
            if not requests:
                click.echo("警告：Bundle 中未找到 MedicationRequest 资源", err=True)

            # 处理第一个 MedicationRequest
            if requests:
                fhir_request = requests[0]
            else:
                click.echo("错误：无法解析 FHIR 数据", err=True)
                raise click.Abort()
        else:
            # 处理单个 MedicationRequest
            try:
                fhir_request = fhir_adapter.parse_medication_request(fhir_data)
            except FHIRParseError as e:
                click.echo(f"错误：FHIR 解析失败: {e}", err=True)
                raise click.Abort()

        # 转换为内部格式
        internal = fhir_adapter.to_internal_format(fhir_request)

        # 覆盖患者ID
        patient_id = fhir_request.patient_id

        # 构建医嘱变量
        order_dict = internal["orders"][0]
        order = OrderVar(
            order_id=order_dict.get("order_id", f"AUTO-{patient_id}"),
            drug_code=order_dict.get("drug_code", ""),
            drug_name=order_dict.get("drug_name", drug_name),
            dosage=float(order_dict.get("dosage", dosage)),
            dosage_unit=order_dict.get("dosage_unit", unit),
            route=order_dict.get("route", route),
            department=order_dict.get("department"),
            doctor=order_dict.get("doctor")
        )

        # 显示 FHIR 模式提示
        click.echo(f"[FHIR 模式] 已解析 MedicationRequest: {fhir_request.medication_display or fhir_request.medication_code}")

    else:
        # 构建医嘱变量
        order = OrderVar(
            order_id=f"AUTO-{patient_id}",
            drug_code="",
            drug_name=drug_name,
            dosage=dosage,
            dosage_unit=unit,
            route=route
        )

    # 构建诊断变量
    # 尝试匹配已知病种名称
    known_diseases = {
        "I21.000": "ST段抬高型心肌梗死（STEMI）",
        "STEMI": "ST段抬高型心肌梗死（STEMI）",
        "NSTEMI": "非ST段抬高型心肌梗死（NSTEMI）",
        "E11.900": "2型糖尿病",
        "K35.900": "急性阑尾炎（穿孔后保守治疗）",
        "I50.900": "心力衰竭（慢性心力衰竭急性加重）",
        "Z01.801": "围手术期抗菌药物预防性使用",
    }
    disease_name = known_diseases.get(diagnosis_code, diagnosis_code)

    diagnosis = DiagnosisVar(
        diagnosis_code=diagnosis_code,
        diagnosis_name=disease_name,
        diagnosis_type=DiagnosisType.PRIMARY
    )

    # 构建患者状态
    patient_state: dict = {}

    # 如果指定了eGFR或血钾，添加到患者状态
    if egfr is not None:
        patient_state["eGFR"] = PatientStateVar(
            name="eGFR",
            value=egfr,
            var_type=VarType.NUMERIC,
            unit="ml/min/1.73m²"
        )

    if potassium is not None:
        patient_state["血钾"] = PatientStateVar(
            name="血钾",
            value=potassium,
            var_type=VarType.NUMERIC,
            unit="mmol/L"
        )

    # 如果启用上下文加载，补充患者诊断和检验数据
    if load_context:
        context_diagnoses, context_state = load_patient_context(patient_id)
        # 合并诊断
        if context_diagnoses:
            diagnosis = context_diagnoses[0]  # 使用主诊断
            # 查找匹配的诊断
            for d in context_diagnoses:
                if d.diagnosis_code == diagnosis_code or known_diseases.get(d.diagnosis_code) == known_diseases.get(diagnosis_code):
                    diagnosis = d
                    break
        # 合并患者状态
        patient_state.update(context_state)

    # 执行验证（计时）
    import time
    start_time = time.time()
    violations = solver.verify_order(
        patient_state=patient_state,
        orders=[order],
        diagnoses=[diagnosis],
        disease_code=diagnosis_code,
        patient_id=patient_id
    )
    processing_time_ms = (time.time() - start_time) * 1000

    # 记录审计日志
    audit_logger = AuditLogger()
    severity_breakdown = {"critical": 0, "major": 0, "warning": 0}
    for v in violations:
        severity_breakdown[v.constraint.severity.value] += 1

    # 构建医嘱列表（用于审计日志）
    orders_for_audit = [{
        "drug_name": drug_name,
        "dosage": dosage,
        "dosage_unit": unit,
        "route": route
    }]

    audit_logger.log_verification(
        patient_id=patient_id,
        diagnosis_code=diagnosis_code,
        diagnosis_name=disease_name,
        orders=orders_for_audit,
        violations_count=len(violations),
        severity_breakdown=severity_breakdown,
        violations=[v.to_dict() for v in violations],
        user_ip="cli",
        department="命令行",
        processing_time_ms=processing_time_ms
    )

    # 获取病种名称映射
    disease_names = {diagnosis_code: disease_name}

    # 格式化输出
    formatter = LedgerFormatter(violations, disease_names=disease_names)

    if output_format == "table":
        output = formatter.format_as_table()
    elif output_format == "json":
        output = json.dumps(formatter.format_as_dict(), ensure_ascii=False, indent=2)
    elif output_format == "csv":
        output = formatter.format_as_csv()
    else:
        output = formatter.format_as_table()

    # 输出到文件或控制台
    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            f.write(output)
        click.echo(f"结果已保存到: {output_file}")
    else:
        click.echo(output)

    # 导出 PDF
    if pdf_file:
        try:
            formatter.to_pdf(pdf_file)
            click.echo(f"PDF 台账已导出到: {pdf_file}")
        except ImportError as e:
            click.echo(f"警告：{e}", err=True)
        except IOError as e:
            click.echo(f"PDF 导出失败: {e}", err=True)

    # 发送 Webhook 告警（如果有严重违规）
    if violations and webhook_url:
        webhook_client = WebhookClient(webhook_url=webhook_url)
        if webhook_client.is_enabled():
            success = webhook_client.send_alert(
                violations=violations,
                patient_id=patient_id,
                disease_code=diagnosis_code,
                disease_name=disease_name
            )
            if success:
                click.echo(f"✓ 严重违规告警已发送至: {webhook_url}")
            else:
                click.echo(f"⚠ 严重违规告警发送失败（详见日志）", err=True)

    # 如果有违规，返回非零退出码
    if violations:
        raise SystemExit(1)
