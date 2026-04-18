"""
审计日志模块

记录每次验证请求的输入参数、输出结果、用户信息（IP），
支持日志轮转和脱敏功能。
"""

import hashlib
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class AuditLogger:
    """
    审计日志记录器

    记录每次验证请求的输入参数、输出结果，
    支持 JSONL 格式存储、日志轮转和患者ID脱敏。
    """

    MAX_RECORDS_PER_FILE = 10000  # 日志轮转阈值

    def __init__(self, audit_log_file: Optional[str] = None):
        """
        初始化审计日志记录器

        Args:
            audit_log_file: 审计日志文件路径
        """
        if audit_log_file is None:
            base_dir = Path(__file__).parent.parent.parent
            audit_log_file = base_dir / "data" / "audit_log.jsonl"
        self.audit_log_file = str(audit_log_file)

        # 确保目录存在
        os.makedirs(os.path.dirname(self.audit_log_file), exist_ok=True)

        # 如果文件不存在，创建空文件
        if not os.path.exists(self.audit_log_file):
            with open(self.audit_log_file, "w", encoding="utf-8") as f:
                pass  # 创建空文件

        self._current_file_records = self._count_current_file_records()

    def _count_current_file_records(self) -> int:
        """计算当前日志文件的记录数"""
        try:
            with open(self.audit_log_file, "r", encoding="utf-8") as f:
                return sum(1 for line in f if line.strip())
        except (FileNotFoundError, IOError):
            return 0

    def _hash_patient_id(self, patient_id: str) -> str:
        """
        对患者ID进行哈希脱敏

        Args:
            patient_id: 原始患者ID

        Returns:
            哈希后的患者ID（前8位）
        """
        return hashlib.md5(patient_id.encode("utf-8")).hexdigest()[:8]

    def _compute_input_hash(
        self,
        patient_id: str,
        diagnosis_code: str,
        orders: List[Dict[str, Any]]
    ) -> str:
        """
        计算输入数据的哈希值

        Args:
            patient_id: 患者ID
            diagnosis_code: 诊断编码
            orders: 医嘱列表

        Returns:
            输入数据的哈希值
        """
        import hashlib
        content = json.dumps({
            "patient_id": patient_id,
            "diagnosis_code": diagnosis_code,
            "orders": sorted(orders, key=lambda x: str(x)) if orders else []
        }, sort_keys=True)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]

    def _append_log(self, record: Dict[str, Any]) -> None:
        """
        追加单条日志到 JSONL 文件

        Args:
            record: 日志记录
        """
        with open(self.audit_log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._current_file_records += 1

        # 检查是否需要日志轮转
        if self._current_file_records >= self.MAX_RECORDS_PER_FILE:
            self._rotate_log()

    def _rotate_log(self) -> None:
        """日志轮转：将当前文件重命名为带时间戳的备份文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = self.audit_log_file.replace(".jsonl", f"_{timestamp}.jsonl")

        try:
            # 读取当前文件内容
            if os.path.exists(self.audit_log_file):
                with open(self.audit_log_file, "r", encoding="utf-8") as f:
                    content = f.read()

                if content.strip():
                    # 写入备份文件
                    with open(backup_file, "w", encoding="utf-8") as f:
                        f.write(content)

            # 清空主日志文件
            with open(self.audit_log_file, "w", encoding="utf-8") as f:
                pass

            self._current_file_records = 0

        except IOError as e:
            # 日志轮转失败不影响主流程
            print(f"警告：日志轮转失败 {e}")

    def log_verification(
        self,
        patient_id: str,
        diagnosis_code: str,
        diagnosis_name: str,
        orders: List[Dict[str, Any]],
        violations_count: int,
        severity_breakdown: Dict[str, int],
        violations: List[Dict[str, Any]],
        user_ip: str = "unknown",
        department: Optional[str] = None,
        processing_time_ms: float = 0.0
    ) -> None:
        """
        记录一次验证请求

        Args:
            patient_id: 患者ID
            diagnosis_code: 诊断编码
            diagnosis_name: 诊断名称
            orders: 医嘱列表
            violations_count: 违规数量
            severity_breakdown: 按严重程度统计的违规数
            violations: 违规详情列表
            user_ip: 用户IP地址
            department: 科室（可选）
            processing_time_ms: 处理耗时（毫秒）
        """
        record = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "patient_id": patient_id,
            "patient_id_hash": self._hash_patient_id(patient_id),  # 脱敏
            "diagnosis_code": diagnosis_code,
            "diagnosis_name": diagnosis_name,
            "input_hash": self._compute_input_hash(patient_id, diagnosis_code, orders),
            "order_count": len(orders),
            "violations_count": violations_count,
            "severity_breakdown": severity_breakdown,
            "violations": violations,
            "user_ip": user_ip,
            "department": department or "未知",
            "processing_time_ms": round(processing_time_ms, 2)
        }

        self._append_log(record)

    def get_all_records(
        self,
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        获取所有日志记录

        Args:
            limit: 返回记录数限制
            offset: 跳过前N条记录

        Returns:
            日志记录列表
        """
        records = []

        # 收集所有日志文件（主文件 + 轮转备份）
        log_files = [self.audit_log_file]
        base_name = self.audit_log_file.replace(".jsonl", "")
        if os.path.exists(base_name):
            for f in os.listdir(os.path.dirname(self.audit_log_file)):
                if f.startswith(os.path.basename(base_name) + "_") and f.endswith(".jsonl"):
                    log_files.append(os.path.join(os.path.dirname(self.audit_log_file), f))

        # 按修改时间排序（最新的在前）
        log_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)

        for log_file in log_files:
            try:
                with open(log_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            try:
                                records.append(json.loads(line))
                            except json.JSONDecodeError:
                                continue
            except (FileNotFoundError, IOError):
                continue

        # 按时间排序（最新的在前）
        records.sort(key=lambda x: x.get("timestamp", ""), reverse=True)

        # 应用分页
        if offset > 0:
            records = records[offset:]
        if limit is not None:
            records = records[:limit]

        return records

    def get_recent_records(self, days: int = 30) -> List[Dict[str, Any]]:
        """
        获取最近N天的日志记录

        Args:
            days: 天数

        Returns:
            日志记录列表
        """
        from datetime import timedelta

        all_records = self.get_all_records()
        cutoff_date = datetime.now() - timedelta(days=days)

        filtered = []
        for record in all_records:
            try:
                record_date = datetime.strptime(
                    record["timestamp"].split(".")[0],  # 去掉毫秒部分
                    "%Y-%m-%d %H:%M:%S"
                )
                if record_date >= cutoff_date:
                    filtered.append(record)
            except (ValueError, KeyError):
                continue

        return filtered

    def get_records_by_patient(self, patient_id_hash: str) -> List[Dict[str, Any]]:
        """
        根据脱敏后的患者ID获取日志记录

        Args:
            patient_id_hash: 脱敏后的患者ID

        Returns:
            日志记录列表
        """
        all_records = self.get_all_records()
        return [
            r for r in all_records
            if r.get("patient_id_hash") == patient_id_hash
        ]

    def get_records_count(self) -> int:
        """
        获取总记录数

        Returns:
            总记录数
        """
        return len(self.get_all_records())

    def get_total_size_bytes(self) -> int:
        """
        获取日志文件总大小（字节）

        Returns:
            日志文件总大小
        """
        total_size = 0
        log_dir = os.path.dirname(self.audit_log_file)
        base_name = os.path.basename(self.audit_log_file.replace(".jsonl", ""))

        # 累加所有相关日志文件
        for f in os.listdir(log_dir):
            if f.startswith(base_name) and f.endswith(".jsonl"):
                total_size += os.path.getsize(os.path.join(log_dir, f))

        return total_size


def create_audit_logger() -> AuditLogger:
    """
    创建审计日志记录器的便捷函数

    Returns:
        AuditLogger 实例
    """
    return AuditLogger()


if __name__ == "__main__":
    # 简单测试
    logger = AuditLogger()
    print(f"审计日志文件: {logger.audit_log_file}")
    print(f"当前记录数: {logger._current_file_records}")