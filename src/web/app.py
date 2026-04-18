"""
Flask Web应用模块

提供医嘱实时验证API和Web界面。
"""

import os
import time
from datetime import datetime
from pathlib import Path
from flask import Flask, jsonify, request, render_template
from flask_socketio import SocketIO, emit

from src.core.constraints import Constraint
from src.core.solver import Solver, ViolationResult
from src.core.ledger_formatter import LedgerFormatter, format_violations_as_table
from src.core.rule_parser import RuleLoader
from src.core.variables import create_patient_state_from_lab, create_order_from_dict, create_diagnosis_from_dict
from src.core.audit_logger import AuditLogger
from src.core.stats import StatsAggregator
from src.core.fhir_adapter import FHIRAdapter, is_fhir_format
from src.core.webhook import WebhookClient
from src.core.config import config


# 全局SocketIO实例
socketio = SocketIO()


def create_app(rules_file: str = None) -> Flask:
    """
    创建并配置Flask应用实例

    Args:
        rules_file: 规则库文件路径，默认使用环境变量 RULES_FILE_PATH 或 rules/single_disease_qc_rules.json

    Returns:
        Flask: 配置好的Flask应用
    """
    # 确定项目根目录
    base_dir = Path(__file__).parent.parent.parent
    # src/web/ -> src/ -> project root

    app = Flask(__name__,
                template_folder=str(base_dir / "templates"),
                static_folder=str(base_dir / "src" / "web" / "static"))
    app.config["JSON_AS_ASCII"] = False
    app.config["JSON_SORT_KEYS"] = False

    # 确定规则文件路径（优先使用参数，其次环境变量，最后默认值）
    if rules_file is None:
        rules_file = str(config.get_rule_file_path(base_dir))

    # 存储规则文件路径到app配置
    app.config["RULES_FILE"] = rules_file

    # 初始化求解器和规则加载器
    solver = Solver(rules_file=rules_file)
    rule_loader = RuleLoader(rules_file)

    # 初始化审计日志和统计聚合器
    audit_logger = AuditLogger()
    stats_aggregator = StatsAggregator(audit_logger)

    # 初始化 Webhook 客户端
    webhook_url = config.WEBHOOK_URL if config.WEBHOOK_URL else None
    webhook_client = WebhookClient(webhook_url=webhook_url)

    # 初始化SocketIO（支持WebSocket实时推送）
    socketio.init_app(app, cors_allowed_origins="*", async_mode="eventlet")

    # ==================== WebSocket 实时验证端点 ====================

    @socketio.on("connect")
    def handle_connect():
        """客户端连接时触发"""
        print("Client connected")
        emit("connected", {"status": "connected", "service": "quality-standard-csp-enforcer"})

    @socketio.on("disconnect")
    def handle_disconnect():
        """客户端断开连接时触发"""
        print("Client disconnected")

    @socketio.on("verify_order")
    def handle_verify_order(data):
        """
        WebSocket实时验证医嘱

        事件数据 (JSON):
        {
            "patient_id": "P001",
            "diagnosis_code": "I21.000",
            "diagnosis_name": "ST段抬高型心肌梗死",
            "orders": [...],
            "patient_state": {"eGFR": 65}
        }

        响应: 发送 "verify_result" 事件返回验证结果
        """
        try:
            patient_id = data.get("patient_id", "unknown")
            diagnosis_code = data.get("diagnosis_code")
            diagnosis_name = data.get("diagnosis_name", "")
            orders = data.get("orders", [])
            patient_state = data.get("patient_state", {})

            if not diagnosis_code:
                emit("verify_result", {
                    "success": False,
                    "message": "diagnosis_code 不能为空",
                    "patient_id": patient_id
                })
                return

            if not orders:
                emit("verify_result", {
                    "success": True,
                    "timestamp": datetime.now().isoformat(),
                    "patient_id": patient_id,
                    "total_violations": 0,
                    "violations": [],
                    "summary": {"total": 0}
                })
                return

            # 构建患者状态变量
            patient_state_vars = {}
            for key, value in patient_state.items():
                if isinstance(value, (int, float)):
                    patient_state_vars[key] = create_patient_state_from_lab(key, value)

            # 构建医嘱变量
            order_vars = [create_order_from_dict(o) for o in orders]

            # 构建诊断变量
            diagnosis_vars = [create_diagnosis_from_dict({
                "diagnosis_code": diagnosis_code,
                "diagnosis_name": diagnosis_name,
                "diagnosis_type": "primary"
            })]

            # 执行验证
            violations = solver.verify_order(
                patient_state=patient_state_vars,
                orders=order_vars,
                diagnoses=diagnosis_vars,
                disease_code=diagnosis_code,
                patient_id=patient_id
            )

            # 格式化响应
            formatter = LedgerFormatter(violations)
            result = formatter.format_as_dict()
            result["patient_id"] = patient_id
            result["success"] = True
            result["timestamp"] = datetime.now().isoformat()

            # 发送结果到客户端
            emit("verify_result", result)

        except Exception as e:
            emit("verify_result", {
                "success": False,
                "message": f"验证失败: {str(e)}",
                "patient_id": data.get("patient_id", "unknown")
            })

    # 健康检查端点
    @app.route("/health", methods=["GET"])
    def health_check():
        return jsonify({"status": "ok", "service": "quality-standard-csp-enforcer"})

    # 根路由（渲染验证表单页面）
    @app.route("/", methods=["GET"])
    def index_page():
        from flask import render_template
        return render_template("verify_form.html")

    # ==================== 验证端点 ====================

    @app.route("/api/verify-order", methods=["POST"])
    def verify_order():
        """
        验证单条医嘱

        支持两种输入格式：
        1. 内部 JSON 格式 (Content-Type: application/json)
        2. HL7 FHIR R4 MedicationRequest 格式 (Content-Type: application/fhir+json)

        请求体 (内部JSON格式):
        {
            "patient_id": "P001",
            "diagnosis_code": "I21.000",
            "diagnosis_name": "ST段抬高型心肌梗死",
            "orders": [
                {
                    "order_id": "ORD001",
                    "drug_code": "A001",
                    "drug_name": "华法林",
                    "dosage": 5.0,
                    "dosage_unit": "mg",
                    "route": "口服"
                }
            ],
            "patient_state": {
                "eGFR": 65,
                "serum_potassium": 3.5
            }
        }

        FHIR MedicationRequest 格式示例:
        {
            "resourceType": "MedicationRequest",
            "id": "medrx001",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": {
                "coding": [{"system": "http://rxnorm.info", "code": "197361", "display": "华法林 3mg"}]
            },
            "subject": {"reference": "Patient/P001"},
            "authoredOn": "2026-04-18",
            "dosageInstruction": [{
                "text": "华法林 3mg 口服 每日一次",
                "route": {"coding": [{"display": "口服"}]},
                "doseAndRate": [{"doseQuantity": {"value": 3, "unit": "mg"}}]
            }]
        }

        响应:
        {
            "success": true,
            "timestamp": "2026-04-18T12:00:00",
            "patient_id": "P001",
            "total_violations": 2,
            "violations": [...],
            "summary": {...}
        }
        """
        try:
            # 检测 Content-Type 是否为 FHIR 格式
            content_type = request.content_type or ""
            is_fhir_request = (
                "application/fhir+json" in content_type or
                "application/fhir" in content_type
            )

            data = request.get_json(silent=True)
            if not data:
                return jsonify({
                    "success": False,
                    "message": "请求体不能为空"
                }), 400

            # FHIR 格式处理
            if is_fhir_request or is_fhir_format(data):
                fhir_adapter = FHIRAdapter()

                if data.get("resourceType") == "Bundle":
                    # 处理 FHIR Bundle
                    requests = fhir_adapter.parse_bundle(data)
                    if not requests:
                        return jsonify({
                            "success": False,
                            "message": "Bundle 中未找到 MedicationRequest 资源"
                        }), 400
                    # 取第一个 MedicationRequest
                    fhir_request = requests[0]
                else:
                    # 处理单个 MedicationRequest
                    try:
                        fhir_request = fhir_adapter.parse_medication_request(data)
                    except Exception as e:
                        return jsonify({
                            "success": False,
                            "message": f"FHIR 解析失败: {str(e)}"
                        }), 400

                # 转换为内部格式
                internal = fhir_adapter.to_internal_format(fhir_request)

                patient_id = internal.get("patient_id", "unknown")
                orders = internal.get("orders", [])
                patient_state = internal.get("patient_state", {})

                # 从请求中获取诊断信息（FHIR 格式通常不包含完整诊断，这里从请求中获取）
                diagnosis_code = data.get("diagnosis_code") or (
                    request.args.get("diagnosis_code") if request.args else None
                )
                diagnosis_name = data.get("diagnosis_name", "")

                if not diagnosis_code:
                    return jsonify({
                        "success": False,
                        "message": "FHIR 格式需要提供 diagnosis_code 参数（可通过查询参数或请求体传入）"
                    }), 400
            else:
                # 内部 JSON 格式处理
                patient_id = data.get("patient_id", "unknown")
                diagnosis_code = data.get("diagnosis_code")
                diagnosis_name = data.get("diagnosis_name", "")
                orders = data.get("orders", [])
                patient_state = data.get("patient_state", {})

                if not diagnosis_code:
                    return jsonify({
                        "success": False,
                        "message": "diagnosis_code 不能为空"
                    }), 400

                if not orders:
                    return jsonify({
                        "success": True,
                        "timestamp": datetime.now().isoformat(),
                        "patient_id": patient_id,
                        "total_violations": 0,
                        "violations": [],
                        "summary": {"total": 0}
                    })

            # 构建患者状态变量
            patient_state_vars = {}
            for key, value in patient_state.items():
                if isinstance(value, (int, float)):
                    patient_state_vars[key] = create_patient_state_from_lab(key, value)

            # 构建医嘱变量
            order_vars = [create_order_from_dict(o) for o in orders]

            # 构建诊断变量
            diagnosis_vars = [create_diagnosis_from_dict({
                "diagnosis_code": diagnosis_code,
                "diagnosis_name": diagnosis_name,
                "diagnosis_type": "primary"
            })]

            # 执行验证（计时）
            start_time = time.time()
            violations = solver.verify_order(
                patient_state=patient_state_vars,
                orders=order_vars,
                diagnoses=diagnosis_vars,
                disease_code=diagnosis_code,
                patient_id=patient_id
            )
            processing_time_ms = (time.time() - start_time) * 1000

            # 计算严重程度分解
            severity_breakdown = {"critical": 0, "major": 0, "warning": 0}
            for v in violations:
                severity_breakdown[v.constraint.severity.value] += 1

            # 记录审计日志
            audit_logger.log_verification(
                patient_id=patient_id,
                diagnosis_code=diagnosis_code,
                diagnosis_name=diagnosis_name,
                orders=orders,
                violations_count=len(violations),
                severity_breakdown=severity_breakdown,
                violations=[v.to_dict() for v in violations],
                user_ip=request.remote_addr or "unknown",
                processing_time_ms=processing_time_ms
            )

            # 发送 Webhook 告警（如果有严重违规）
            if violations and webhook_client.is_enabled():
                webhook_client.send_alert(
                    violations=violations,
                    patient_id=patient_id,
                    disease_code=diagnosis_code,
                    disease_name=diagnosis_name,
                    user_ip=request.remote_addr
                )

            # 格式化响应
            formatter = LedgerFormatter(violations)
            result = formatter.format_as_dict()
            result["patient_id"] = patient_id

            # 检查是否请求 PDF 格式
            output_format = request.args.get("format")
            if output_format == "pdf":
                import tempfile
                import os
                from flask import send_file

                # 创建临时 PDF 文件
                fd, pdf_path = tempfile.mkstemp(suffix=".pdf")
                os.close(fd)

                try:
                    formatter.to_pdf(pdf_path)
                    return send_file(
                        pdf_path,
                        mimetype="application/pdf",
                        as_attachment=True,
                        download_name=f"ledger_{patient_id}_{datetime.now().strftime('%Y%m%d%H%M%S')}.pdf"
                    )
                except ImportError as e:
                    return jsonify({
                        "success": False,
                        "message": str(e)
                    }), 500
                except IOError as e:
                    return jsonify({
                        "success": False,
                        "message": f"PDF 导出失败: {str(e)}"
                    }), 500

            return jsonify(result)

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"验证失败: {str(e)}"
            }), 500

    @app.route("/api/batch-verify", methods=["POST"])
    def batch_verify():
        """
        批量验证患者记录

        请求体 (JSON):
        {
            "patients": [
                {
                    "patient_id": "P001",
                    "diagnosis_code": "I21.000",
                    "orders": [...],
                    "patient_state": {...}
                }
            ]
        }

        响应:
        {
            "success": true,
            "timestamp": "2026-04-18T12:00:00",
            "total_patients": 5,
            "total_violations": 10,
            "results": [...]
        }
        """
        try:
            data = request.get_json(silent=True)
            if not data or "patients" not in data:
                return jsonify({
                    "success": False,
                    "message": "请求体必须包含 patients 数组"
                }), 400

            patients = data["patients"]
            if not isinstance(patients, list):
                return jsonify({
                    "success": False,
                    "message": "patients 必须是数组"
                }), 400

            results = []
            total_violations = 0

            for patient in patients:
                patient_id = patient.get("patient_id", "unknown")
                diagnosis_code = patient.get("diagnosis_code")
                orders = patient.get("orders", [])
                patient_state = patient.get("patient_state", {})

                if not diagnosis_code:
                    continue

                patient_state_vars = {}
                for key, value in patient_state.items():
                    if isinstance(value, (int, float)):
                        patient_state_vars[key] = create_patient_state_from_lab(key, value)

                order_vars = [create_order_from_dict(o) for o in orders]
                diagnosis_vars = [create_diagnosis_from_dict({
                    "diagnosis_code": diagnosis_code,
                    "diagnosis_name": patient.get("diagnosis_name", ""),
                    "diagnosis_type": "primary"
                })]

                # 执行验证（计时）
                start_time = time.time()
                violations = solver.verify_order(
                    patient_state=patient_state_vars,
                    orders=order_vars,
                    diagnoses=diagnosis_vars,
                    disease_code=diagnosis_code,
                    patient_id=patient_id
                )
                processing_time_ms = (time.time() - start_time) * 1000

                # 计算严重程度分解
                severity_breakdown = {"critical": 0, "major": 0, "warning": 0}
                for v in violations:
                    severity_breakdown[v.constraint.severity.value] += 1

                # 记录审计日志
                audit_logger.log_verification(
                    patient_id=patient_id,
                    diagnosis_code=diagnosis_code,
                    diagnosis_name=patient.get("diagnosis_name", ""),
                    orders=orders,
                    violations_count=len(violations),
                    severity_breakdown=severity_breakdown,
                    violations=[v.to_dict() for v in violations],
                    user_ip=request.remote_addr or "unknown",
                    processing_time_ms=processing_time_ms
                )

                # 发送 Webhook 告警（如果有严重违规）
                if violations and webhook_client.is_enabled():
                    webhook_client.send_alert(
                        violations=violations,
                        patient_id=patient_id,
                        disease_code=diagnosis_code,
                        disease_name=patient.get("diagnosis_name", ""),
                        user_ip=request.remote_addr
                    )

                # 格式化结果
                batch_formatter = LedgerFormatter(violations)
                violation_dict = batch_formatter.format_as_dict()

                results.append({
                    "patient_id": patient_id,
                    "disease_code": diagnosis_code,
                    "violations": violation_dict.get("violations", []),
                    "total_violations": violation_dict.get("total_violations", 0)
                })

                total_violations += violation_dict.get("total_violations", 0)

            return jsonify({
                "success": True,
                "timestamp": datetime.now().isoformat(),
                "total_patients": len(patients),
                "total_violations": total_violations,
                "results": results
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"批量验证失败: {str(e)}"
            }), 500

    # ==================== 规则列表端点 ====================

    @app.route("/api/rules", methods=["GET"])
    def get_rules():
        """
        获取规则列表

        查询参数:
            disease_code: 可选，按病种编码过滤

        响应:
        {
            "success": true,
            "total": 6,
            "rules": [...]
        }
        """
        try:
            disease_code = request.args.get("disease_code")

            if disease_code:
                constraints = rule_loader.get_constraints_by_disease(disease_code)
            else:
                constraints = rule_loader.get_all_constraints()

            rules_list = []
            for c in constraints:
                rules_list.append({
                    "constraint_id": c.constraint_id,
                    "constraint_type": c.constraint_type.value if hasattr(c.constraint_type, 'value') else str(c.constraint_type),
                    "severity": c.severity.value if hasattr(c.severity, 'value') else str(c.severity),
                    "description": c.description,
                    "disease_code": getattr(c, "disease_code", ""),
                    "forbidden_items": getattr(c, "forbidden_items", [])
                })

            return jsonify({
                "success": True,
                "total": len(rules_list),
                "rules": rules_list
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取规则列表失败: {str(e)}"
            }), 500

    @app.route("/api/rules/<rule_id>", methods=["GET"])
    def get_rule(rule_id: str):
        """
        获取指定规则详情

        响应:
        {
            "success": true,
            "rule": {...}
        }
        """
        try:
            all_constraints = rule_loader.get_all_constraints()
            constraint = None
            for c in all_constraints:
                if c.constraint_id == rule_id:
                    constraint = c
                    break

            if constraint is None:
                return jsonify({
                    "success": False,
                    "message": f"规则 {rule_id} 不存在"
                }), 404

            rule_dict = {
                "constraint_id": constraint.constraint_id,
                "constraint_type": constraint.constraint_type.value if hasattr(constraint.constraint_type, 'value') else str(constraint.constraint_type),
                "severity": constraint.severity.value if hasattr(constraint.severity, 'value') else str(constraint.severity),
                "description": constraint.description,
                "disease_code": getattr(constraint, "disease_code", ""),
                "forbidden_items": getattr(constraint, "forbidden_items", []),
                "required_conditions": getattr(constraint, "required_conditions", {}).to_dict() if hasattr(constraint, "required_conditions") and hasattr(constraint.required_conditions, "to_dict") else {}
            }

            return jsonify({
                "success": True,
                "rule": rule_dict
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取规则详情失败: {str(e)}"
            }), 500

    # ==================== 规则管理端点 ====================

    @app.route("/api/rules", methods=["POST"])
    def add_rule():
        """
        添加新规则

        请求体 (JSON):
        {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死",
            "constraint": {
                "constraint_id": "STEMI-003",
                "constraint_type": "medication_contraindication",
                "severity": "critical",
                "description": "STEMI急性期禁用溶栓药物",
                "forbidden_items": ["链激酶", "尿激酶", "rt-PA"],
                "required_conditions": {
                    "diagnosis_codes": ["I21.000"],
                    "lab_conditions": []
                },
                "applicable_drugs": ["溶栓药物"],
                "recommendations": ["优先使用PCI介入治疗"]
            }
        }

        响应:
        {
            "success": true,
            "data": {"constraint_id": "STEMI-003"},
            "message": "规则添加成功"
        }
        """
        try:
            data = request.get_json()
            if not data:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": "请求体不能为空"
                }), 400

            # 验证必需字段
            required_fields = ["disease_code", "disease_name", "constraint"]
            for field in required_fields:
                if field not in data:
                    return jsonify({
                        "success": False,
                        "data": {},
                        "message": f"缺少必需字段: {field}"
                    }), 400

            constraint_data = data["constraint"]

            # 验证约束必需字段
            constraint_required = ["constraint_id", "constraint_type", "severity", "description"]
            for field in constraint_required:
                if field not in constraint_data:
                    return jsonify({
                        "success": False,
                        "data": {},
                        "message": f"constraint 缺少必需字段: {field}"
                    }), 400

            # 验证 constraint_type
            valid_types = ["medication_contraindication", "dosage_limit", "lab_value_conflict"]
            if constraint_data["constraint_type"] not in valid_types:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"无效的 constraint_type: {constraint_data['constraint_type']}，可选值: {valid_types}"
                }), 400

            # 验证 severity
            valid_severities = ["critical", "major", "warning"]
            if constraint_data["severity"] not in valid_severities:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"无效的 severity: {constraint_data['severity']}，可选值: {valid_severities}"
                }), 400

            # 验证 constraint_id 是否已存在
            all_constraints = rule_loader.get_all_constraints()
            for c in all_constraints:
                if c.constraint_id == constraint_data["constraint_id"]:
                    return jsonify({
                        "success": False,
                        "data": {},
                        "message": f"规则ID {constraint_data['constraint_id']} 已存在"
                    }), 409

            # 创建约束对象
            try:
                constraint = Constraint.from_dict(constraint_data)
            except Exception as e:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"约束格式错误: {str(e)}"
                }), 400

            # 添加规则
            rule_loader.add_rule(
                disease_code=data["disease_code"],
                disease_name=data["disease_name"],
                constraint=constraint
            )

            # 重新加载求解器的规则
            solver.load_rules(rules_file)

            return jsonify({
                "success": True,
                "data": {"constraint_id": constraint.constraint_id},
                "message": "规则添加成功"
            }), 201

        except Exception as e:
            return jsonify({
                "success": False,
                "data": {},
                "message": f"添加规则失败: {str(e)}"
            }), 500

    @app.route("/api/rules/<rule_id>", methods=["PUT"])
    def update_rule(rule_id: str):
        """
        更新指定规则

        请求体 (JSON):
        {
            "constraint": {
                "constraint_id": "STEMI-001",
                "constraint_type": "medication_contraindication",
                "severity": "critical",
                "description": "更新后的描述",
                "forbidden_items": [...],
                ...
            }
        }

        响应:
        {
            "success": true,
            "data": {"constraint_id": "STEMI-001"},
            "message": "规则更新成功"
        }
        """
        try:
            data = request.get_json()
            if not data or "constraint" not in data:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": "请求体必须包含 constraint 字段"
                }), 400

            constraint_data = data["constraint"]

            # 验证 constraint_id 路径参数与body一致
            if constraint_data.get("constraint_id") and constraint_data["constraint_id"] != rule_id:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"路径中的规则ID ({rule_id}) 与请求体中的ID ({constraint_data['constraint_id']}) 不一致"
                }), 400

            # 检查规则是否存在
            all_constraints = rule_loader.get_all_constraints()
            existing = None
            for c in all_constraints:
                if c.constraint_id == rule_id:
                    existing = c
                    break

            if existing is None:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"规则 {rule_id} 不存在"
                }), 404

            # 验证约束字段
            valid_types = ["medication_contraindication", "dosage_limit", "lab_value_conflict"]
            if constraint_data.get("constraint_type") and constraint_data["constraint_type"] not in valid_types:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"无效的 constraint_type: {constraint_data['constraint_type']}"
                }), 400

            valid_severities = ["critical", "major", "warning"]
            if constraint_data.get("severity") and constraint_data["severity"] not in valid_severities:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"无效的 severity: {constraint_data['severity']}"
                }), 400

            # 获取原有规则的病种信息（如果请求未提供）
            disease_code = data.get("disease_code", getattr(existing, "disease_code", ""))
            disease_name = data.get("disease_name", getattr(existing, "disease_name", ""))

            # 如果 disease_code 改变，需要从原病种移除并添加到新病种
            original_disease_code = getattr(existing, "disease_code", disease_code)

            # 创建新约束对象（合并原有数据）
            merged_data = existing.to_dict()
            merged_data.update(constraint_data)
            merged_data["constraint_id"] = rule_id  # 确保ID不变

            try:
                new_constraint = Constraint.from_dict(merged_data)
            except Exception as e:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"约束格式错误: {str(e)}"
                }), 400

            # 移除旧约束
            rule_loader.remove_constraint(rule_id)

            # 添加新约束
            rule_loader.add_rule(
                disease_code=disease_code,
                disease_name=disease_name,
                constraint=new_constraint
            )

            # 重新加载求解器的规则
            solver.load_rules(rules_file)

            return jsonify({
                "success": True,
                "data": {"constraint_id": rule_id},
                "message": "规则更新成功"
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "data": {},
                "message": f"更新规则失败: {str(e)}"
            }), 500

    @app.route("/api/rules/<rule_id>", methods=["DELETE"])
    def delete_rule(rule_id: str):
        """
        删除指定规则

        响应:
        {
            "success": true,
            "data": {"constraint_id": "STEMI-001"},
            "message": "规则删除成功"
        }
        """
        try:
            # 检查规则是否存在
            all_constraints = rule_loader.get_all_constraints()
            existing = None
            for c in all_constraints:
                if c.constraint_id == rule_id:
                    existing = c
                    break

            if existing is None:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"规则 {rule_id} 不存在"
                }), 404

            # 移除规则
            removed = rule_loader.remove_constraint(rule_id)

            if not removed:
                return jsonify({
                    "success": False,
                    "data": {},
                    "message": f"删除规则 {rule_id} 失败"
                }), 500

            # 重新加载求解器的规则
            solver.load_rules(rules_file)

            return jsonify({
                "success": True,
                "data": {"constraint_id": rule_id},
                "message": "规则删除成功"
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "data": {},
                "message": f"删除规则失败: {str(e)}"
            }), 500

    @app.route("/api/rules/reload", methods=["POST"])
    def reload_rules():
        """
        热重载规则库

        响应:
        {
            "success": true,
            "data": {
                "rule_version": "1.0.0",
                "constraint_count": 13
            },
            "message": "规则库热重载成功"
        }
        """
        try:
            # 重载规则
            rule_loader.reload_rules()

            # 获取规则信息
            rule_info = rule_loader.get_rule_info()

            return jsonify({
                "success": True,
                "data": {
                    "rule_version": rule_info.get("rule_version"),
                    "constraint_count": rule_info.get("constraint_count"),
                    "disease_count": rule_info.get("disease_count")
                },
                "message": "规则库热重载成功"
            })

        except FileNotFoundError as e:
            return jsonify({
                "success": False,
                "data": {},
                "message": f"规则文件未找到: {str(e)}"
            }), 404
        except Exception as e:
            return jsonify({
                "success": False,
                "data": {},
                "message": f"热重载失败: {str(e)}"
            }), 500

    # ==================== 统计趋势端点 ====================

    @app.route("/api/stats/violations", methods=["GET"])
    def get_violation_stats():
        """
        获取违规趋势统计数据

        查询参数:
            days: 统计天数（默认30）
            group_by: 分组维度 ("day", "week", "month"，默认"day")

        响应:
        {
            "success": true,
            "trends": {...},
            "by_disease": {...},
            "by_department": {...},
            "by_type": {...},
            "summary": {...}
        }
        """
        try:
            days = int(request.args.get("days", 30))
            group_by = request.args.get("group_by", "day")

            if group_by not in ["day", "week", "month"]:
                return jsonify({
                    "success": False,
                    "message": "group_by 必须是 day/week/month 之一"
                }), 400

            trends = stats_aggregator.get_violation_trends(days=days, group_by=group_by)
            by_disease = stats_aggregator.get_violations_by_disease(days=days)
            by_department = stats_aggregator.get_violations_by_department(days=days)
            by_type = stats_aggregator.get_violations_by_type(days=days)
            summary = stats_aggregator.get_summary(days=days)
            rate_trend = stats_aggregator.get_violation_rate_trend(days=days)

            return jsonify({
                "success": True,
                "trends": trends,
                "rate_trend": rate_trend,
                "by_disease": by_disease,
                "by_department": by_department,
                "by_type": by_type,
                "summary": summary
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取统计数据失败: {str(e)}"
            }), 500

    @app.route("/api/stats/summary", methods=["GET"])
    def get_stats_summary():
        """
        获取汇总统计

        查询参数:
            days: 统计天数（默认30）

        响应:
        {
            "success": true,
            "summary": {...}
        }
        """
        try:
            days = int(request.args.get("days", 30))
            summary = stats_aggregator.get_summary(days=days)

            return jsonify({
                "success": True,
                "summary": summary
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取汇总统计失败: {str(e)}"
            }), 500

    @app.route("/api/stats/trend", methods=["GET"])
    def get_violation_trend():
        """
        获取违规率趋势

        查询参数:
            days: 统计天数（默认30）

        响应:
        {
            "success": true,
            "trend": {...}
        }
        """
        try:
            days = int(request.args.get("days", 30))
            trend = stats_aggregator.get_violation_rate_trend(days=days)

            return jsonify({
                "success": True,
                "trend": trend
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取趋势数据失败: {str(e)}"
            }), 500

    @app.route("/stats", methods=["GET"])
    def stats_dashboard_page():
        """
        渲染统计Dashboard页面
        """
        return render_template("stats_dashboard.html")

    # ==================== 审计日志端点 ====================

    @app.route("/api/audit/logs", methods=["GET"])
    def get_audit_logs():
        """
        获取审计日志记录

        查询参数:
            limit: 返回记录数限制（默认100，最大1000）
            offset: 跳过前N条记录（默认0）
            patient_hash: 按脱敏后的患者ID过滤（可选）
            days: 只返回最近N天的记录（默认30）

        响应:
        {
            "success": true,
            "total": 100,
            "records": [...]
        }
        """
        try:
            limit = int(request.args.get("limit", 100))
            offset = int(request.args.get("offset", 0))
            patient_hash = request.args.get("patient_hash")
            days = int(request.args.get("days", 30))

            # 限制参数范围
            limit = max(1, min(limit, 1000))
            offset = max(0, offset)
            days = max(1, min(days, 365))

            # 获取记录
            if patient_hash:
                # 按患者哈希过滤
                records = audit_logger.get_records_by_patient(patient_hash)
                # 应用日期过滤
                from datetime import timedelta
                cutoff_date = datetime.now() - timedelta(days=days)
                filtered = []
                for record in records:
                    try:
                        record_date = datetime.strptime(
                            record["timestamp"].split(".")[0],
                            "%Y-%m-%d %H:%M:%S"
                        )
                        if record_date >= cutoff_date:
                            filtered.append(record)
                    except (ValueError, KeyError):
                        continue
                records = filtered
            else:
                records = audit_logger.get_recent_records(days=days)

            # 获取总数（用于分页）
            total = len(records)

            # 应用分页
            records = records[offset:offset + limit]

            # 移除敏感字段（原始patient_id）但保留hash
            safe_records = []
            for r in records:
                safe_record = {k: v for k, v in r.items() if k != "patient_id"}
                safe_records.append(safe_record)

            return jsonify({
                "success": True,
                "total": total,
                "limit": limit,
                "offset": offset,
                "records": safe_records
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取审计日志失败: {str(e)}"
            }), 500

    @app.route("/api/audit/logs/count", methods=["GET"])
    def get_audit_logs_count():
        """
        获取审计日志统计信息

        响应:
        {
            "success": true,
            "total_records": 1000,
            "total_size_bytes": 102400,
            "file_location": "..."
        }
        """
        try:
            return jsonify({
                "success": True,
                "total_records": audit_logger.get_records_count(),
                "total_size_bytes": audit_logger.get_total_size_bytes(),
                "file_location": audit_logger.audit_log_file
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "message": f"获取审计日志统计失败: {str(e)}"
            }), 500

    # ==================== 错误页面处理 ====================

    @app.errorhandler(404)
    def page_not_found(e):
        """404 页面未找到错误处理"""
        return render_template("error.html",
            error_code="404",
            error_title="页面未找到",
            error_message="您访问的页面不存在或已被移除，请检查URL是否正确。"), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        """500 内部服务器错误处理"""
        return render_template("error.html",
            error_code="500",
            error_title="服务器内部错误",
            error_message="抱歉，服务器发生了一个内部错误，请稍后再试或联系管理员。"), 500

    @app.errorhandler(403)
    def forbidden(e):
        """403 禁止访问错误处理"""
        return render_template("error.html",
            error_code="403",
            error_title="禁止访问",
            error_message="您没有权限访问此资源。"), 403

    @app.errorhandler(400)
    def bad_request(e):
        """400 错误请求处理"""
        return render_template("error.html",
            error_code="400",
            error_title="请求错误",
            error_message="请求格式不正确，请检查您输入的数据。"), 400

    return app


if __name__ == "__main__":
    app = create_app()
    socketio.run(app, host="127.0.0.1", port=5000, debug=True)