"""
合规趋势统计模块

提供违规数据的统计分析功能，支持按科室、病种、时间等维度
聚合统计，生成趋势数据用于 Dashboard 可视化。
"""

import json
import os
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from pathlib import Path

from .audit_logger import AuditLogger


class StatsAggregator:
    """
    统计聚合器

    对违规数据进行统计分析，生成趋势图表所需的数据结构。
    """

    def __init__(self, audit_logger: Optional[AuditLogger] = None):
        """
        初始化统计聚合器

        Args:
            audit_logger: 审计日志记录器
        """
        self.audit_logger = audit_logger or AuditLogger()

    def get_violation_trends(
        self,
        days: int = 30,
        group_by: str = "day"
    ) -> Dict[str, Any]:
        """
        获取违规趋势数据

        Args:
            days: 统计天数
            group_by: 分组维度 ("day", "week", "month")

        Returns:
            趋势数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        # 按时间分组
        time_groups: Dict[str, Dict[str, int]] = defaultdict(lambda: {
            "total": 0,
            "critical": 0,
            "major": 0,
            "warning": 0,
            "patients": set()
        })

        for record in records:
            try:
                record_date = datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S")
            except (ValueError, KeyError):
                continue

            # 根据 group_by 确定时间键
            if group_by == "day":
                time_key = record_date.strftime("%Y-%m-%d")
            elif group_by == "week":
                # 按周分组 (年-周号)
                week_num = record_date.isocalendar()[1]
                time_key = f"{record_date.year}-W{week_num:02d}"
            elif group_by == "month":
                time_key = record_date.strftime("%Y-%m")
            else:
                time_key = record_date.strftime("%Y-%m-%d")

            # 累计统计
            time_groups[time_key]["total"] += record.get("violations_count", 0)
            time_groups[time_key]["patients"].add(record.get("patient_id_hash", ""))

            # 严重程度分解
            severity = record.get("severity_breakdown", {})
            time_groups[time_key]["critical"] += severity.get("critical", 0)
            time_groups[time_key]["major"] += severity.get("major", 0)
            time_groups[time_key]["warning"] += severity.get("warning", 0)

        # 转换为列表格式
        labels = []
        total_data = []
        critical_data = []
        major_data = []
        warning_data = []
        patient_count_data = []

        for time_key in sorted(time_groups.keys()):
            labels.append(time_key)
            total_data.append(time_groups[time_key]["total"])
            critical_data.append(time_groups[time_key]["critical"])
            major_data.append(time_groups[time_key]["major"])
            warning_data.append(time_groups[time_key]["warning"])
            patient_count_data.append(len(time_groups[time_key]["patients"]))

        return {
            "labels": labels,
            "datasets": [
                {
                    "label": "总违规数",
                    "data": total_data,
                    "borderColor": "#4a90d9",
                    "backgroundColor": "rgba(74, 144, 217, 0.1)"
                },
                {
                    "label": "严重",
                    "data": critical_data,
                    "borderColor": "#dc3545",
                    "backgroundColor": "rgba(220, 53, 69, 0.1)"
                },
                {
                    "label": "主要",
                    "data": major_data,
                    "borderColor": "#fd7e14",
                    "backgroundColor": "rgba(253, 126, 20, 0.1)"
                },
                {
                    "label": "警告",
                    "data": warning_data,
                    "borderColor": "#ffc107",
                    "backgroundColor": "rgba(255, 193, 7, 0.1)"
                }
            ],
            "patient_count": patient_count_data
        }

    def get_violations_by_disease(self, days: int = 30) -> Dict[str, Any]:
        """
        按病种统计违规数据

        Args:
            days: 统计天数

        Returns:
            病种统计数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        disease_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "total": 0,
            "critical": 0,
            "major": 0,
            "warning": 0,
            "patients": set()
        })

        for record in records:
            disease_code = record.get("diagnosis_code", "未知")
            disease_name = record.get("diagnosis_name", disease_code)

            disease_stats[disease_code]["disease_name"] = disease_name
            disease_stats[disease_code]["total"] += record.get("violations_count", 0)
            disease_stats[disease_code]["patients"].add(record.get("patient_id_hash", ""))

            severity = record.get("severity_breakdown", {})
            disease_stats[disease_code]["critical"] += severity.get("critical", 0)
            disease_stats[disease_code]["major"] += severity.get("major", 0)
            disease_stats[disease_code]["warning"] += severity.get("warning", 0)

        # 转换为列表格式
        labels = []
        total_data = []
        critical_data = []
        major_data = []
        warning_data = []

        # 按总违规数排序
        sorted_diseases = sorted(
            disease_stats.items(),
            key=lambda x: x[1]["total"],
            reverse=True
        )

        for disease_code, stats in sorted_diseases:
            labels.append(stats.get("disease_name", disease_code))
            total_data.append(stats["total"])
            critical_data.append(stats["critical"])
            major_data.append(stats["major"])
            warning_data.append(stats["warning"])

        return {
            "labels": labels,
            "datasets": [
                {
                    "label": "总违规数",
                    "data": total_data,
                    "backgroundColor": "#4a90d9"
                },
                {
                    "label": "严重",
                    "data": critical_data,
                    "backgroundColor": "#dc3545"
                },
                {
                    "label": "主要",
                    "data": major_data,
                    "backgroundColor": "#fd7e14"
                },
                {
                    "label": "警告",
                    "data": warning_data,
                    "backgroundColor": "#ffc107"
                }
            ]
        }

    def get_violations_by_department(self, days: int = 30) -> Dict[str, Any]:
        """
        按科室统计违规数据

        Args:
            days: 统计天数

        Returns:
            科室统计数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        dept_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {
            "total": 0,
            "critical": 0,
            "major": 0,
            "warning": 0,
            "patients": set()
        })

        for record in records:
            department = record.get("department", "未知")

            dept_stats[department]["total"] += record.get("violations_count", 0)
            dept_stats[department]["patients"].add(record.get("patient_id_hash", ""))

            severity = record.get("severity_breakdown", {})
            dept_stats[department]["critical"] += severity.get("critical", 0)
            dept_stats[department]["major"] += severity.get("major", 0)
            dept_stats[department]["warning"] += severity.get("warning", 0)

        # 转换为列表格式
        labels = []
        total_data = []
        critical_data = []
        major_data = []
        warning_data = []
        patient_count_data = []

        # 按总违规数排序
        sorted_depts = sorted(
            dept_stats.items(),
            key=lambda x: x[1]["total"],
            reverse=True
        )

        for dept_name, stats in sorted_depts:
            labels.append(dept_name)
            total_data.append(stats["total"])
            critical_data.append(stats["critical"])
            major_data.append(stats["major"])
            warning_data.append(stats["warning"])
            patient_count_data.append(len(stats["patients"]))

        return {
            "labels": labels,
            "datasets": [
                {
                    "label": "总违规数",
                    "data": total_data,
                    "backgroundColor": "#4a90d9"
                },
                {
                    "label": "严重",
                    "data": critical_data,
                    "backgroundColor": "#dc3545"
                },
                {
                    "label": "主要",
                    "data": major_data,
                    "backgroundColor": "#fd7e14"
                },
                {
                    "label": "警告",
                    "data": warning_data,
                    "backgroundColor": "#ffc107"
                }
            ],
            "patient_count": patient_count_data
        }

    def get_violations_by_type(self, days: int = 30) -> Dict[str, Any]:
        """
        按约束类型统计违规数据

        Args:
            days: 统计天数

        Returns:
            类型统计数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        type_stats: Dict[str, int] = defaultdict(int)

        for record in records:
            for violation in record.get("violations", []):
                ctype = violation.get("constraint_type", "未知")
                type_stats[ctype] += 1

        # 类型标签映射
        type_labels = {
            "medication_contraindication": "用药禁忌",
            "dosage_limit": "剂量上限",
            "lab_value_conflict": "检验值冲突",
            "time_window": "时间窗",
            "未知": "未知"
        }

        labels = [type_labels.get(t, t) for t in type_stats.keys()]
        data = list(type_stats.values())

        return {
            "labels": labels,
            "datasets": [{
                "label": "违规次数",
                "data": data,
                "backgroundColor": [
                    "#dc3545",  # 用药禁忌 - 红色
                    "#fd7e14",  # 剂量上限 - 橙色
                    "#ffc107",  # 检验值冲突 - 黄色
                    "#17a2b8",  # 时间窗 - 青色
                    "#6c757d"   # 未知 - 灰色
                ]
            }]
        }

    def get_summary(self, days: int = 30) -> Dict[str, Any]:
        """
        获取汇总统计

        Args:
            days: 统计天数

        Returns:
            汇总统计数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        total_violations = 0
        total_patients = set()
        severity_totals = {"critical": 0, "major": 0, "warning": 0}

        for record in records:
            total_violations += record.get("violations_count", 0)
            total_patients.add(record.get("patient_id_hash", ""))

            severity = record.get("severity_breakdown", {})
            severity_totals["critical"] += severity.get("critical", 0)
            severity_totals["major"] += severity.get("major", 0)
            severity_totals["warning"] += severity.get("warning", 0)

        return {
            "total_verifications": len(records),
            "total_violations": total_violations,
            "unique_patients": len(total_patients),
            "severity_breakdown": severity_totals,
            "avg_violations_per_patient": (
                round(total_violations / len(total_patients), 2)
                if total_patients else 0
            )
        }

    def get_violation_rate_trend(self, days: int = 30) -> Dict[str, Any]:
        """
        获取违规率趋势

        Args:
            days: 统计天数

        Returns:
            违规率趋势数据
        """
        records = self.audit_logger.get_recent_records(days=days)

        # 按日期统计总验证数和违规数
        daily_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {
            "total_verifications": 0,
            "total_violations": 0
        })

        for record in records:
            try:
                record_date = datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S")
                date_key = record_date.strftime("%Y-%m-%d")
            except (ValueError, KeyError):
                continue

            daily_stats[date_key]["total_verifications"] += 1
            daily_stats[date_key]["total_violations"] += record.get("violations_count", 0)

        # 计算每日违规率
        labels = []
        rate_data = []

        for date_key in sorted(daily_stats.keys()):
            stats = daily_stats[date_key]
            labels.append(date_key)

            if stats["total_verifications"] > 0:
                rate = round(
                    stats["total_violations"] / stats["total_verifications"] * 100,
                    2
                )
            else:
                rate = 0
            rate_data.append(rate)

        return {
            "labels": labels,
            "datasets": [{
                "label": "违规率(%)",
                "data": rate_data,
                "borderColor": "#dc3545",
                "backgroundColor": "rgba(220, 53, 69, 0.1)",
                "fill": True
            }]
        }
