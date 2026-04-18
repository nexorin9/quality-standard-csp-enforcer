"""
Webhook 告警通知模块

当检测到严重违规（severity=critical）时，自动向指定 URL 发送告警通知。
支持重试机制（最多3次）。
"""

import os
import time
import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

from .solver import ViolationResult

logger = logging.getLogger(__name__)

# 默认重试次数
DEFAULT_MAX_RETRIES = 3

# 默认重试间隔（秒）
DEFAULT_RETRY_DELAY = 1.0


class WebhookClient:
    """
    Webhook 告警客户端

    当检测到严重违规（severity=critical）时，自动 POST 到配置的 webhook_url。

    配置方式（按优先级）：
    1. 构造时传入 webhook_url
    2. 环境变量 WEBHOOK_URL
    3. 配置文件中的 webhook_url

    Attributes:
        webhook_url: Webhook 通知目标 URL
        max_retries: 最大重试次数
        retry_delay: 重试间隔（秒）
        enabled: 是否启用 webhook
    """

    def __init__(
        self,
        webhook_url: Optional[str] = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_delay: float = DEFAULT_RETRY_DELAY
    ):
        """
        初始化 Webhook 客户端

        Args:
            webhook_url: Webhook 通知目标 URL
            max_retries: 最大重试次数
            retry_delay: 重试间隔（秒）
        """
        self.webhook_url = webhook_url or os.environ.get("WEBHOOK_URL")
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.enabled = bool(self.webhook_url)

    def send_alert(
        self,
        violations: List[ViolationResult],
        patient_id: str,
        disease_code: Optional[str] = None,
        disease_name: Optional[str] = None,
        user_ip: Optional[str] = None,
        department: Optional[str] = None
    ) -> bool:
        """
        发送严重违规告警

        仅发送 severity=critical 的违规。

        Args:
            violations: 违规结果列表
            patient_id: 患者ID
            disease_code: 病种编码
            disease_name: 病种名称
            user_ip: 用户IP
            department: 科室

        Returns:
            是否发送成功
        """
        if not self.enabled:
            logger.debug("Webhook 未启用，跳过告警")
            return False

        # 筛选严重违规
        critical_violations = [
            v for v in violations
            if v.constraint.severity.value == "critical"
        ]

        if not critical_violations:
            logger.debug("无严重违规，跳过告警")
            return False

        # 构建告警载荷
        payload = self._build_payload(
            critical_violations,
            patient_id,
            disease_code,
            disease_name,
            user_ip,
            department
        )

        # 发送告警（带重试）
        return self._send_with_retry(payload)

    def send_alert_from_dict(
        self,
        violations: List[Dict[str, Any]],
        patient_id: str,
        disease_code: Optional[str] = None,
        disease_name: Optional[str] = None,
        user_ip: Optional[str] = None,
        department: Optional[str] = None
    ) -> bool:
        """
        从字典列表发送严重违规告警

        Args:
            violations: 违规字典列表
            patient_id: 患者ID
            disease_code: 病种编码
            disease_name: 病种名称
            user_ip: 用户IP
            department: 科室

        Returns:
            是否发送成功
        """
        if not self.enabled:
            logger.debug("Webhook 未启用，跳过告警")
            return False

        # 筛选严重违规
        critical_violations = [
            v for v in violations
            if v.get("severity") == "critical"
        ]

        if not critical_violations:
            logger.debug("无严重违规，跳过告警")
            return False

        # 构建告警载荷
        payload = self._build_payload_from_dict(
            critical_violations,
            patient_id,
            disease_code,
            disease_name,
            user_ip,
            department
        )

        # 发送告警（带重试）
        return self._send_with_retry(payload)

    def _build_payload(
        self,
        violations: List[ViolationResult],
        patient_id: str,
        disease_code: Optional[str],
        disease_name: Optional[str],
        user_ip: Optional[str],
        department: Optional[str]
    ) -> Dict[str, Any]:
        """构建告警载荷"""
        return {
            "alert_type": "quality_violation_critical",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "patient_id": patient_id,
            "disease_code": disease_code,
            "disease_name": disease_name,
            "user_ip": user_ip or "unknown",
            "department": department or "未知",
            "critical_violations_count": len(violations),
            "violations": [v.to_dict() for v in violations],
            "message": f"检测到 {len(violations)} 条严重违规，需要立即处理"
        }

    def _build_payload_from_dict(
        self,
        violations: List[Dict[str, Any]],
        patient_id: str,
        disease_code: Optional[str],
        disease_name: Optional[str],
        user_ip: Optional[str],
        department: Optional[str]
    ) -> Dict[str, Any]:
        """从字典构建告警载荷"""
        return {
            "alert_type": "quality_violation_critical",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "patient_id": patient_id,
            "disease_code": disease_code,
            "disease_name": disease_name,
            "user_ip": user_ip or "unknown",
            "department": department or "未知",
            "critical_violations_count": len(violations),
            "violations": violations,
            "message": f"检测到 {len(violations)} 条严重违规，需要立即处理"
        }

    def _send_with_retry(self, payload: Dict[str, Any]) -> bool:
        """
        带重试的发送

        Args:
            payload: 告警载荷

        Returns:
            是否发送成功
        """
        last_error = None

        for attempt in range(1, self.max_retries + 1):
            try:
                self._send(payload)
                logger.info(
                    f"Webhook 告警发送成功 (尝试 {attempt}/{self.max_retries})"
                    f": 患者 {payload.get('patient_id', 'unknown')}, "
                    f"严重违规 {payload.get('critical_violations_count', 0)} 条"
                )
                return True
            except (URLError, HTTPError, IOError) as e:
                last_error = e
                logger.warning(
                    f"Webhook 告警发送失败 (尝试 {attempt}/{self.max_retries}): {e}"
                )

                # 最后一次尝试失败后不再等待
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)

        logger.error(
            f"Webhook 告警发送失败，已重试 {self.max_retries} 次: {last_error}"
        )
        return False

    def _send(self, payload: Dict[str, Any]) -> None:
        """
        发送 HTTP POST 请求

        Args:
            payload: 告警载荷

        Raises:
            URLError: 网络错误
            HTTPError: HTTP 错误
            IOError: IO 错误
        """
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        request = Request(
            self.webhook_url,
            data=data,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "Quality-Standard-CSP-Enforcer/1.0"
            },
            method="POST"
        )

        with urlopen(request, timeout=10) as response:
            status_code = response.getcode()

            if status_code < 200 or status_code >= 300:
                raise HTTPError(
                    self.webhook_url,
                    status_code,
                    f"HTTP {status_code}",
                    response.headers,
                    None
                )

    def is_enabled(self) -> bool:
        """检查 webhook 是否启用"""
        return self.enabled

    def get_webhook_url(self) -> Optional[str]:
        """获取配置的 webhook URL"""
        return self.webhook_url


def create_webhook_client(webhook_url: Optional[str] = None) -> WebhookClient:
    """
    工厂函数：创建 Webhook 客户端

    Args:
        webhook_url: Webhook URL（可选）

    Returns:
        WebhookClient 实例
    """
    return WebhookClient(webhook_url=webhook_url)


def send_critical_alert(
    violations: List[ViolationResult],
    patient_id: str,
    webhook_url: Optional[str] = None,
    **kwargs
) -> bool:
    """
    便捷函数：发送严重违规告警

    Args:
        violations: 违规结果列表
        patient_id: 患者ID
        webhook_url: Webhook URL（可选）
        **kwargs: 其他参数（disease_code, disease_name, user_ip, department）

    Returns:
        是否发送成功
    """
    client = WebhookClient(webhook_url=webhook_url)
    return client.send_alert(violations, patient_id, **kwargs)
