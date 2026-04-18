"""
Webhook 模块测试

测试 WebhookClient 的功能。
"""

import json
import os
import sys
import pytest
from unittest.mock import patch, MagicMock
from urllib.error import URLError, HTTPError

# 确保 src 目录在 path 中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.core.webhook import (
    WebhookClient, create_webhook_client, send_critical_alert
)
from src.core.solver import ViolationResult
from src.core.constraints import (
    Constraint, ConstraintType, Severity
)


class MockConstraint:
    """模拟约束对象"""

    def __init__(self, constraint_id: str, severity: str = "critical"):
        self.constraint_id = constraint_id
        self.severity_value = severity

    @property
    def severity(self):
        return MagicMock(value=self.severity_value)

    def to_dict(self):
        return {
            "constraint_id": self.constraint_id,
            "severity": self.severity_value,
            "description": f"约束 {self.constraint_id}",
            "violated_items": ["药品A", "药品B"]
        }


class TestWebhookClient:
    """WebhookClient 测试类"""

    def test_webhook_client_disabled_without_url(self):
        """测试未配置 URL 时 Webhook 被禁用"""
        client = WebhookClient()
        assert not client.is_enabled()

    def test_webhook_client_enabled_with_url(self):
        """测试配置 URL 后 Webhook 被启用"""
        client = WebhookClient(webhook_url="http://example.com/webhook")
        assert client.is_enabled()

    def test_webhook_client_from_env(self):
        """测试从环境变量读取 URL"""
        with patch.dict(os.environ, {"WEBHOOK_URL": "http://env-webhook.com/hook"}):
            client = WebhookClient()
            assert client.is_enabled()
            assert client.get_webhook_url() == "http://env-webhook.com/hook"

    def test_get_webhook_url(self):
        """测试获取配置的 URL"""
        url = "http://test.com/webhook"
        client = WebhookClient(webhook_url=url)
        assert client.get_webhook_url() == url

    def test_send_alert_no_critical_violations(self):
        """测试无严重违规时不发送告警"""
        client = WebhookClient(webhook_url="http://test.com/webhook")

        # 创建只有 major 级别的违规
        major_violation = MagicMock()
        major_violation.constraint.severity.value = "major"
        major_violation.to_dict.return_value = {"severity": "major"}

        result = client.send_alert(
            violations=[major_violation],
            patient_id="P001",
            disease_code="I21.000"
        )

        assert result is False  # 未发送

    def test_send_alert_with_critical_violations(self):
        """测试有严重违规时发送告警"""
        client = WebhookClient(webhook_url="http://test.com/webhook")

        # 创建严重违规
        critical_violation = MagicMock()
        critical_violation.constraint.severity.value = "critical"
        critical_violation.to_dict.return_value = {
            "constraint_id": "TEST-001",
            "severity": "critical",
            "description": "测试严重违规"
        }

        # Mock _send 方法
        with patch.object(client, "_send") as mock_send:
            result = client.send_alert(
                violations=[critical_violation],
                patient_id="P001",
                disease_code="I21.000",
                disease_name="ST段抬高型心肌梗死"
            )

            assert result is True
            mock_send.assert_called_once()

            # 验证发送的 payload
            call_args = mock_send.call_args[0][0]
            assert call_args["alert_type"] == "quality_violation_critical"
            assert call_args["patient_id"] == "P001"
            assert call_args["disease_code"] == "I21.000"
            assert call_args["critical_violations_count"] == 1

    def test_send_alert_no_violations(self):
        """测试空违规列表时不发送告警"""
        client = WebhookClient(webhook_url="http://test.com/webhook")

        result = client.send_alert(
            violations=[],
            patient_id="P001"
        )

        assert result is False

    def test_send_alert_from_dict(self):
        """测试从字典列表发送告警"""
        client = WebhookClient(webhook_url="http://test.com/webhook")

        violations = [
            {"severity": "critical", "constraint_id": "TEST-001"},
            {"severity": "major", "constraint_id": "TEST-002"}
        ]

        with patch.object(client, "_send") as mock_send:
            result = client.send_alert_from_dict(
                violations=violations,
                patient_id="P001",
                disease_code="I21.000"
            )

            assert result is True
            call_args = mock_send.call_args[0][0]
            assert call_args["critical_violations_count"] == 1

    def test_build_payload(self):
        """测试构建告警载荷"""
        client = WebhookClient()

        violation = MagicMock()
        violation.constraint.severity.value = "critical"
        violation.to_dict.return_value = {"severity": "critical"}

        payload = client._build_payload(
            violations=[violation],
            patient_id="P001",
            disease_code="I21.000",
            disease_name="STEMI",
            user_ip="192.168.1.1",
            department="心内科"
        )

        assert payload["alert_type"] == "quality_violation_critical"
        assert payload["patient_id"] == "P001"
        assert payload["disease_code"] == "I21.000"
        assert payload["disease_name"] == "STEMI"
        assert payload["user_ip"] == "192.168.1.1"
        assert payload["department"] == "心内科"
        assert payload["critical_violations_count"] == 1

    def test_send_with_retry_success(self):
        """测试重试成功后返回 True"""
        client = WebhookClient(webhook_url="http://test.com/webhook", max_retries=3)

        payload = {"alert_type": "test"}

        with patch.object(client, "_send") as mock_send:
            result = client._send_with_retry(payload)

            assert result is True
            assert mock_send.call_count == 1

    def test_send_with_retry_failure_then_success(self):
        """测试重试后最终成功"""
        client = WebhookClient(
            webhook_url="http://test.com/webhook",
            max_retries=3,
            retry_delay=0.01
        )

        payload = {"alert_type": "test"}

        with patch.object(client, "_send") as mock_send:
            # 前两次失败，第三次成功
            mock_send.side_effect = [
                URLError("Connection error"),
                URLError("Connection error"),
                None  # 成功
            ]

            result = client._send_with_retry(payload)

            assert result is True
            assert mock_send.call_count == 3

    def test_send_with_retry_all_fail(self):
        """测试所有重试都失败"""
        client = WebhookClient(
            webhook_url="http://test.com/webhook",
            max_retries=3,
            retry_delay=0.01
        )

        payload = {"alert_type": "test"}

        with patch.object(client, "_send") as mock_send:
            mock_send.side_effect = URLError("Connection error")

            result = client._send_with_retry(payload)

            assert result is False
            assert mock_send.call_count == 3

    def test_send_http_error(self):
        """测试 HTTP 错误处理"""
        client = WebhookClient(webhook_url="http://test.com/webhook")

        with patch.object(client, "_send") as mock_send:
            mock_send.side_effect = HTTPError(
                "http://test.com",
                500,
                "Internal Server Error",
                {},
                None
            )

            payload = {"alert_type": "test"}
            result = client._send_with_retry(payload)

            assert result is False

    def test_create_webhook_client_factory(self):
        """测试工厂函数"""
        client = create_webhook_client(webhook_url="http://factory.com/webhook")
        assert client.is_enabled()
        assert client.get_webhook_url() == "http://factory.com/webhook"

    def test_send_critical_alert_convenience_function(self):
        """测试便捷函数"""
        with patch("src.core.webhook.WebhookClient") as MockClient:
            mock_instance = MagicMock()
            mock_instance.is_enabled.return_value = True
            mock_instance.send_alert.return_value = True
            MockClient.return_value = mock_instance

            violation = MagicMock()
            violation.constraint.severity.value = "critical"

            result = send_critical_alert(
                violations=[violation],
                patient_id="P001",
                webhook_url="http://test.com"
            )

            assert result is True
            mock_instance.send_alert.assert_called_once()


class TestWebhookCLI:
    """Webhook CLI 集成测试"""

    def test_webhook_url_option_in_verify_order(self):
        """测试 verify-order 命令有 --webhook-url 选项"""
        from click.testing import CliRunner
        from src.cli.verify_order import verify_order

        runner = CliRunner()
        result = runner.invoke(verify_order, ["--help"])
        assert "--webhook-url" in result.output

    def test_webhook_url_option_in_batch_verify(self):
        """测试 batch-verify 命令有 --webhook-url 选项"""
        from click.testing import CliRunner
        from src.cli.batch_verify import batch_verify

        runner = CliRunner()
        result = runner.invoke(batch_verify, ["--help"])
        assert "--webhook-url" in result.output


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
