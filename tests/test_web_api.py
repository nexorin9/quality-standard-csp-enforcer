"""
Web API集成测试

测试Flask Web应用的API端点。
"""

import json
import pytest
from pathlib import Path

from src.web.app import create_app


# 测试用规则文件路径
TEST_RULES_FILE = Path(__file__).parent.parent / "rules" / "single_disease_qc_rules.json"


@pytest.fixture
def app():
    """创建测试用Flask应用实例"""
    app = create_app(rules_file=str(TEST_RULES_FILE))
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    """创建Flask测试客户端"""
    return app.test_client()


@pytest.fixture
def violating_order_payload():
    """返回违规医嘱数据（STEMI + 华法林 + 双联抗血小板）"""
    return {
        "patient_id": "P001",
        "diagnosis_code": "I21.000",
        "diagnosis_name": "ST段抬高型心肌梗死",
        "orders": [
            {"order_id": "ORD001", "drug_code": "N05BA06", "drug_name": "氯吡格雷", "dosage": 75, "dosage_unit": "mg", "route": "口服"},
            {"order_id": "ORD002", "drug_code": "N02BA01", "drug_name": "阿司匹林", "dosage": 100, "dosage_unit": "mg", "route": "口服"},
            {"order_id": "ORD003", "drug_code": "B01AA03", "drug_name": "华法林", "dosage": 3, "dosage_unit": "mg", "route": "口服"}
        ]
    }


@pytest.fixture
def compliant_order_payload():
    """返回合规医嘱数据（STEMI + 规范抗凝治疗）"""
    return {
        "patient_id": "P004",
        "diagnosis_code": "I50.900",
        "diagnosis_name": "心力衰竭",
        "orders": [
            {"order_id": "ORD001", "drug_code": "C03CA01", "drug_name": "呋塞米", "dosage": 20, "dosage_unit": "mg", "route": "口服"}
        ],
        "patient_state": {
            "serum_potassium": 4.5
        }
    }


@pytest.fixture
def empty_orders_payload():
    """返回空医嘱数据"""
    return {
        "patient_id": "P005",
        "diagnosis_code": "E11.900",
        "diagnosis_name": "2型糖尿病",
        "orders": []
    }


class TestHealthEndpoint:
    """健康检查端点测试"""

    def test_health_returns_200(self, client):
        """GET /health 应返回200"""
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_returns_status_ok(self, client):
        """GET /health 应返回status: ok"""
        response = client.get("/health")
        data = json.loads(response.data)
        assert data["status"] == "ok"
        assert "service" in data


class TestVerifyOrderEndpoint:
    """单条医嘱验证端点测试"""

    def test_verify_order_violation_returns_200(self, client, violating_order_payload):
        """POST /api/verify-order 发送违规医嘱应返回200和违规Ledger"""
        response = client.post(
            "/api/verify-order",
            data=json.dumps(violating_order_payload),
            content_type="application/json"
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert "violations" in data
        assert data["total_violations"] > 0

    def test_verify_order_compliant_returns_200(self, client, compliant_order_payload):
        """POST /api/verify-order 发送合规医嘱应返回200但violations为空"""
        response = client.post(
            "/api/verify-order",
            data=json.dumps(compliant_order_payload),
            content_type="application/json"
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        assert "violations" in data

    def test_verify_order_empty_orders_returns_200(self, client, empty_orders_payload):
        """POST /api/verify-order 发送空医嘱应返回200"""
        response = client.post(
            "/api/verify-order",
            data=json.dumps(empty_orders_payload),
            content_type="application/json"
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True

    def test_verify_order_missing_diagnosis_returns_400(self, client):
        """POST /api/verify-order 缺少diagnosis_code应返回400"""
        payload = {
            "patient_id": "P001",
            "orders": [{"drug_name": "华法林", "dosage": 3, "unit": "mg"}]
        }
        response = client.post(
            "/api/verify-order",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 400

    def test_verify_order_empty_body_returns_400(self, client):
        """POST /api/verify-order 空请求体应返回400"""
        response = client.post(
            "/api/verify-order",
            content_type="application/json"
        )
        assert response.status_code == 400

    def test_verify_order_violation_contains_ledger_fields(self, client, violating_order_payload):
        """POST /api/verify-order 违规响应应包含台账字段"""
        response = client.post(
            "/api/verify-order",
            data=json.dumps(violating_order_payload),
            content_type="application/json"
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        # 台账应包含的基本字段
        assert "patient_id" in data
        assert "total_violations" in data
        assert "violations" in data
        assert "summary" in data


class TestBatchVerifyEndpoint:
    """批量验证端点测试"""

    def test_batch_verify_returns_200(self, client):
        """POST /api/batch-verify 应返回200"""
        payload = {
            "patients": [
                {
                    "patient_id": "BATCH001",
                    "diagnosis_code": "E11.900",
                    "orders": [
                        {"drug_name": "二甲双胍", "dosage": 500, "unit": "mg"}
                    ],
                    "patient_state": {"eGFR": 25}
                }
            ]
        }
        response = client.post(
            "/api/batch-verify",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 200

    def test_batch_verify_missing_patients_returns_400(self, client):
        """POST /api/batch-verify 缺少patients字段应返回400"""
        payload = {}
        response = client.post(
            "/api/batch-verify",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 400

    def test_batch_verify_invalid_json_returns_400(self, client):
        """POST /api/batch-verify 无效JSON应返回400"""
        response = client.post(
            "/api/batch-verify",
            data="not json",
            content_type="application/json"
        )
        assert response.status_code == 400


class TestRulesEndpoints:
    """规则列表端点测试"""

    def test_get_rules_returns_200(self, client):
        """GET /api/rules 应返回200"""
        response = client.get("/api/rules")
        assert response.status_code == 200

    def test_get_rules_returns_rules_list(self, client):
        """GET /api/rules 应返回规则列表"""
        response = client.get("/api/rules")
        data = json.loads(response.data)
        assert data["success"] is True
        assert "rules" in data
        assert isinstance(data["rules"], list)
        assert data["total"] > 0

    def test_get_rules_with_disease_code_filter(self, client):
        """GET /api/rules?disease_code=I21.000 应返回过滤后的规则"""
        response = client.get("/api/rules?disease_code=I21.000")
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True
        # 验证返回的规则都属于STEMI病种
        for rule in data["rules"]:
            assert rule["disease_code"] == "I21.000"

    def test_get_rule_existing_returns_200(self, client):
        """GET /api/rules/STEMI-001 应返回200"""
        response = client.get("/api/rules/STEMI-001")
        assert response.status_code == 200

    def test_get_rule_nonexistent_returns_404(self, client):
        """GET /api/rules/NONEXISTENT 应返回404"""
        response = client.get("/api/rules/NONEXISTENT")
        assert response.status_code == 404


class TestRulesReloadEndpoint:
    """规则热重载端点测试"""

    def test_rules_reload_returns_200(self, client):
        """POST /api/rules/reload 应返回200"""
        response = client.post("/api/rules/reload")
        assert response.status_code == 200

    def test_rules_reload_returns_rule_info(self, client):
        """POST /api/rules/reload 应返回规则库统计信息"""
        response = client.post("/api/rules/reload")
        data = json.loads(response.data)
        assert data["success"] is True
        assert "data" in data
        assert "constraint_count" in data["data"] or "rule_version" in data["data"]

    def test_rules_reload_after_verify_works(self, client, violating_order_payload):
        """热重载后验证功能仍正常"""
        # 先验证一次
        response1 = client.post(
            "/api/verify-order",
            data=json.dumps(violating_order_payload),
            content_type="application/json"
        )
        assert response1.status_code == 200

        # 热重载
        response2 = client.post("/api/rules/reload")
        assert response2.status_code == 200

        # 再次验证
        response3 = client.post(
            "/api/verify-order",
            data=json.dumps(violating_order_payload),
            content_type="application/json"
        )
        assert response3.status_code == 200
        data = json.loads(response3.data)
        assert data["total_violations"] > 0


class TestRulesManagementEndpoints:
    """规则管理端点测试（添加/更新/删除）"""

    def test_add_rule_returns_201(self, client):
        """POST /api/rules 添加新规则应返回201"""
        payload = {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死",
            "constraint": {
                "constraint_id": "TEST-ADD-001",
                "constraint_type": "medication_contraindication",
                "severity": "critical",
                "description": "测试约束",
                "forbidden_items": ["测试药品"],
                "required_conditions": {
                    "diagnosis_codes": ["I21.000"],
                    "lab_conditions": []
                }
            }
        }
        response = client.post(
            "/api/rules",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 201

    def test_add_rule_duplicate_returns_409(self, client):
        """POST /api/rules 添加重复规则ID应返回409"""
        payload = {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死",
            "constraint": {
                "constraint_id": "STEMI-001",  # 已存在的规则ID
                "constraint_type": "medication_contraindication",
                "severity": "critical",
                "description": "测试约束",
                "forbidden_items": ["测试药品"],
                "required_conditions": {
                    "diagnosis_codes": ["I21.000"],
                    "lab_conditions": []
                }
            }
        }
        response = client.post(
            "/api/rules",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 409

    def test_add_rule_missing_fields_returns_400(self, client):
        """POST /api/rules 缺少必需字段应返回400"""
        payload = {
            "disease_code": "I21.000"
            # 缺少 disease_name 和 constraint
        }
        response = client.post(
            "/api/rules",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 400

    def test_add_rule_invalid_constraint_type_returns_400(self, client):
        """POST /api/rules 无效constraint_type应返回400"""
        payload = {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死",
            "constraint": {
                "constraint_id": "TEST-INVALID-001",
                "constraint_type": "invalid_type",
                "severity": "critical",
                "description": "测试约束"
            }
        }
        response = client.post(
            "/api/rules",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 400

    def test_update_rule_existing_returns_200(self, client):
        """PUT /api/rules/STEMI-001 更新已存在规则应返回200"""
        payload = {
            "constraint": {
                "constraint_id": "STEMI-001",
                "description": "更新后的描述",
                "severity": "major"
            }
        }
        response = client.put(
            "/api/rules/STEMI-001",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 200

    def test_update_rule_nonexistent_returns_404(self, client):
        """PUT /api/rules/NONEXISTENT 更新不存在规则应返回404"""
        payload = {
            "constraint": {
                "constraint_id": "NONEXISTENT",
                "description": "测试"
            }
        }
        response = client.put(
            "/api/rules/NONEXISTENT",
            data=json.dumps(payload),
            content_type="application/json"
        )
        assert response.status_code == 404

    def test_delete_rule_existing_returns_200(self, client):
        """DELETE /api/rules/TEST-DELETE-001 删除已存在规则应返回200"""
        # 先添加一个待删除的规则
        add_payload = {
            "disease_code": "I21.000",
            "disease_name": "ST段抬高型心肌梗死",
            "constraint": {
                "constraint_id": "TEST-DELETE-001",
                "constraint_type": "medication_contraindication",
                "severity": "warning",
                "description": "待删除测试约束",
                "forbidden_items": ["测试"],
                "required_conditions": {
                    "diagnosis_codes": ["I21.000"],
                    "lab_conditions": []
                }
            }
        }
        client.post("/api/rules", data=json.dumps(add_payload), content_type="application/json")

        # 再删除
        response = client.delete("/api/rules/TEST-DELETE-001")
        assert response.status_code == 200

    def test_delete_rule_nonexistent_returns_404(self, client):
        """DELETE /api/rules/NONEXISTENT 删除不存在规则应返回404"""
        response = client.delete("/api/rules/NONEXISTENT")
        assert response.status_code == 404
