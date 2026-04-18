"""
Ledger 格式化输出模块

将 CSP 验证结果格式化为 Ledger 式清单（台账风格）。
支持 CLI 表格输出、JSON API 输出、CSV 导出、HTML 格式、PDF 导出。
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.enums import TA_LEFT, TA_CENTER
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

from .solver import ViolationResult


@dataclass
class ViolationLedgerItem:
    """
    Ledger 台账条目

    用于格式化输出违规记录。
    """
    patient_id: str
    constraint_id: str
    constraint_type: str
    severity: str
    description: str
    violated_items: List[str]
    recommendations: List[str]
    disease_code: Optional[str] = None
    disease_name: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    @classmethod
    def from_violation_result(
        cls,
        violation: ViolationResult,
        disease_name: Optional[str] = None
    ) -> "ViolationLedgerItem":
        """从 ViolationResult 创建 Ledger 条目"""
        return cls(
            patient_id=violation.patient_id,
            constraint_id=violation.constraint.constraint_id,
            constraint_type=violation.constraint.constraint_type_name(),
            severity=violation.constraint.severity.value,
            description=violation.constraint.description,
            violated_items=violation.violated_items,
            recommendations=violation.constraint.recommendations,
            disease_code=violation.disease_code,
            disease_name=disease_name
        )

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "patient_id": self.patient_id,
            "constraint_id": self.constraint_id,
            "constraint_type": self.constraint_type,
            "severity": self.severity,
            "description": self.description,
            "violated_items": self.violated_items,
            "recommendations": self.recommendations,
            "disease_code": self.disease_code,
            "disease_name": self.disease_name,
            "timestamp": self.timestamp
        }


class LedgerFormatter:
    """
    Ledger 格式化器

    将违规结果列表格式化为不同输出格式。
    """

    SEVERITY_COLORS = {
        "critical": "🔴",
        "major": "🟠",
        "warning": "🟡"
    }

    SEVERITY_LABELS = {
        "critical": "严重",
        "major": "主要",
        "warning": "警告"
    }

    CONSTRAINT_TYPE_LABELS = {
        "medication_contraindication": "用药禁忌",
        "dosage_limit": "剂量上限",
        "lab_value_conflict": "检验值冲突"
    }

    def __init__(self, violations: List[ViolationResult], disease_names: Optional[Dict[str, str]] = None):
        """
        初始化格式化器

        Args:
            violations: 违规结果列表
            disease_names: 病种名称映射 {disease_code: disease_name}
        """
        self.violations = violations
        self.disease_names = disease_names or {}
        self.items = [
            ViolationLedgerItem.from_violation_result(
                v,
                self.disease_names.get(v.disease_code) if v.disease_code else None
            )
            for v in violations
        ]

    def _severity_display(self, severity: str) -> str:
        """获取严重程度显示（带颜色emoji）"""
        return f"{self.SEVERITY_COLORS.get(severity, '⚪')} {self.SEVERITY_LABELS.get(severity, severity)}"

    def _constraint_type_display(self, constraint_type: str) -> str:
        """获取约束类型显示"""
        return self.CONSTRAINT_TYPE_LABELS.get(constraint_type, constraint_type)

    def format_as_table(self, max_width: int = 120) -> str:
        """
        格式化为 CLI 友好的表格字符串

        Args:
            max_width: 最大宽度

        Returns:
            表格字符串
        """
        if not self.items:
            return "═══ 台账为空（无违规记录）═══"

        # 表头
        header = "═" * max_width + "\n"
        header += f"{'患者ID':<12} {'约束ID':<12} {'类型':<10} {'严重程度':<10} {'违规项目':<30} {'描述':<40}\n"
        header += "═" * max_width

        lines = [header]

        for item in self.items:
            violated_str = ", ".join(item.violated_items[:3])
            if len(", ".join(item.violated_items)) > 30:
                violated_str = violated_str[:27] + "..."

            desc = item.description[:38] + ".." if len(item.description) > 40 else item.description

            line = (
                f"{item.patient_id:<12} "
                f"{item.constraint_id:<12} "
                f"{self._constraint_type_display(item.constraint_type):<10} "
                f"{self._severity_display(item.severity):<10} "
                f"{violated_str:<30} "
                f"{desc:<40}"
            )
            lines.append(line)

        lines.append("═" * max_width)
        return "\n".join(lines)

    def format_as_dict(self) -> Dict[str, Any]:
        """
        格式化为 API JSON 响应格式

        Returns:
            API JSON 响应字典
        """
        return {
            "success": True,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_violations": len(self.items),
            "violations": [item.to_dict() for item in self.items],
            "summary": self._get_summary()
        }

    def format_as_csv(self) -> str:
        """
        格式化为 CSV 字符串

        Returns:
            CSV 格式字符串
        """
        output = io.StringIO()
        fieldnames = [
            "patient_id", "constraint_id", "constraint_type", "severity",
            "description", "violated_items", "recommendations",
            "disease_code", "disease_name", "timestamp"
        ]

        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()

        for item in self.items:
            writer.writerow({
                "patient_id": item.patient_id,
                "constraint_id": item.constraint_id,
                "constraint_type": item.constraint_type,
                "severity": item.severity,
                "description": item.description,
                "violated_items": "|".join(item.violated_items),
                "recommendations": "|".join(item.recommendations),
                "disease_code": item.disease_code or "",
                "disease_name": item.disease_name or "",
                "timestamp": item.timestamp
            })

        return output.getvalue()

    def format_summary(self) -> str:
        """
        格式化为汇总统计字符串

        Returns:
            汇总统计字符串
        """
        if not self.items:
            return "═══ 汇总统计 ═══\n无违规记录\n"

        summary = ["═══ 汇总统计 ═══", f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"]
        summary.append(f"违规总数: {len(self.items)}")

        # 按严重程度统计
        by_severity: Dict[str, int] = {}
        for item in self.items:
            by_severity[item.severity] = by_severity.get(item.severity, 0) + 1

        summary.append("\n按严重程度:")
        for sev, count in sorted(by_severity.items(), key=lambda x: ["critical", "major", "warning"].index(x[0])):
            summary.append(f"  {self._severity_display(sev)}: {count}")

        # 按类型统计
        by_type: Dict[str, int] = {}
        for item in self.items:
            by_type[item.constraint_type] = by_type.get(item.constraint_type, 0) + 1

        summary.append("\n按约束类型:")
        for ctype, count in sorted(by_type.items()):
            summary.append(f"  {self._constraint_type_display(ctype)}: {count}")

        # 按患者统计
        by_patient: Dict[str, int] = {}
        for item in self.items:
            by_patient[item.patient_id] = by_patient.get(item.patient_id, 0) + 1

        summary.append("\n按患者:")
        for pid, count in sorted(by_patient.items()):
            summary.append(f"  {pid}: {count}条违规")

        return "\n".join(summary)

    def _get_summary(self) -> Dict[str, Any]:
        """获取汇总统计数据结构"""
        by_severity: Dict[str, int] = {}
        by_type: Dict[str, int] = {}
        by_patient: Dict[str, int] = {}

        for item in self.items:
            by_severity[item.severity] = by_severity.get(item.severity, 0) + 1
            by_type[item.constraint_type] = by_type.get(item.constraint_type, 0) + 1
            by_patient[item.patient_id] = by_patient.get(item.patient_id, 0) + 1

        return {
            "total": len(self.items),
            "by_severity": by_severity,
            "by_type": by_type,
            "by_patient": by_patient
        }

    def format_as_html(self, template_file: Optional[str] = None) -> str:
        """
        格式化为 HTML 格式

        Args:
            template_file: 模板文件路径（可选）

        Returns:
            HTML 字符串
        """
        # 如果有模板文件，使用模板；否则生成简单 HTML
        if template_file:
            try:
                with open(template_file, "r", encoding="utf-8") as f:
                    template = f.read()
                # 简单的占位符替换
                return (
                    template
                    .replace("{{TIMESTAMP}}", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                    .replace("{{TOTAL}}", str(len(self.items)))
                    .replace("{{VIOLATIONS}}", self._generate_html_table())
                )
            except (FileNotFoundError, IOError):
                pass

        # 生成简单 HTML
        return self._generate_simple_html()

    def _generate_html_table(self) -> str:
        """生成 HTML 表格"""
        rows = []
        for item in self.items:
            severity_color = {
                "critical": "#dc3545",
                "major": "#fd7e14",
                "warning": "#ffc107"
            }.get(item.severity, "#6c757d")

            violated = ", ".join(item.violated_items)
            recommendations = "; ".join(item.recommendations[:2])

            rows.append(f"""
            <tr>
                <td>{item.patient_id}</td>
                <td>{item.constraint_id}</td>
                <td>{self._constraint_type_display(item.constraint_type)}</td>
                <td><span style="color: {severity_color}; font-weight: bold;">{self.SEVERITY_LABELS.get(item.severity, item.severity)}</span></td>
                <td>{violated}</td>
                <td>{item.description}</td>
                <td>{recommendations}</td>
            </tr>
            """)

        return "\n".join(rows)

    def _generate_simple_html(self) -> str:
        """生成简单 HTML 页面"""
        summary = self._get_summary()
        table_html = self._generate_html_table()

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>质控违规台账</title>
    <style>
        body {{ font-family: "Microsoft YaHei", Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        .summary {{ background: #f8f9fa; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
        th {{ background-color: #4a90d9; color: white; }}
        tr:nth-child(even) {{ background-color: #f8f9fa; }}
        .critical {{ color: #dc3545; font-weight: bold; }}
        .major {{ color: #fd7e14; font-weight: bold; }}
        .warning {{ color: #ffc107; font-weight: bold; }}
    </style>
</head>
<body>
    <h1>🔍 质控违规台账</h1>
    <div class="summary">
        <p><strong>生成时间:</strong> {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
        <p><strong>违规总数:</strong> {summary["total"]}</p>
        <p><strong>涉及患者:</strong> {len(summary["by_patient"])}人</p>
    </div>
    <table>
        <thead>
            <tr>
                <th>患者ID</th>
                <th>约束ID</th>
                <th>类型</th>
                <th>严重程度</th>
                <th>违规项目</th>
                <th>描述</th>
                <th>建议</th>
            </tr>
        </thead>
        <tbody>
            {table_html}
        </tbody>
    </table>
</body>
</html>"""

    def to_pdf(self, output_file: str) -> bool:
        """
        导出为 PDF 格式

        Args:
            output_file: PDF 输出文件路径

        Returns:
            是否成功导出
        """
        if not REPORTLAB_AVAILABLE:
            raise ImportError(
                "reportlab 库未安装，无法导出 PDF。"
                "请运行: pip install reportlab"
            )

        try:
            # 创建 PDF 文档
            doc = SimpleDocTemplate(
                output_file,
                pagesize=A4,
                leftMargin=1.5*cm,
                rightMargin=1.5*cm,
                topMargin=1.5*cm,
                bottomMargin=1.5*cm
            )

            # 获取样式
            styles = getSampleStyleSheet()

            # 创建自定义标题样式
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=16,
                alignment=TA_CENTER,
                spaceAfter=20,
                textColor=colors.HexColor('#333333')
            )

            # 创建摘要样式
            summary_style = ParagraphStyle(
                'SummaryStyle',
                parent=styles['Normal'],
                fontSize=10,
                spaceAfter=10,
                textColor=colors.HexColor('#666666')
            )

            # 构建 PDF 元素
            elements = []

            # 标题
            elements.append(Paragraph("质控违规台账", title_style))
            elements.append(Spacer(1, 0.3*cm))

            # 生成时间
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            summary = self._get_summary()

            summary_text = (
                f"生成时间: {timestamp} | "
                f"违规总数: {summary['total']} | "
                f"涉及患者: {len(summary['by_patient'])}人"
            )
            elements.append(Paragraph(summary_text, summary_style))
            elements.append(Spacer(1, 0.5*cm))

            # 统计信息
            if summary['total'] > 0:
                stats_text = (
                    f"按严重程度: "
                    f"严重 {summary['by_severity'].get('critical', 0)} | "
                    f"主要 {summary['by_severity'].get('major', 0)} | "
                    f"警告 {summary['by_severity'].get('warning', 0)}"
                )
                elements.append(Paragraph(stats_text, summary_style))
                elements.append(Spacer(1, 0.5*cm))

            # 表格数据
            if self.items:
                # 表头
                table_data = [
                    [
                        Paragraph("<b>患者ID</b>", styles['Normal']),
                        Paragraph("<b>约束ID</b>", styles['Normal']),
                        Paragraph("<b>类型</b>", styles['Normal']),
                        Paragraph("<b>严重程度</b>", styles['Normal']),
                        Paragraph("<b>违规项目</b>", styles['Normal']),
                        Paragraph("<b>描述</b>", styles['Normal']),
                        Paragraph("<b>建议</b>", styles['Normal']),
                    ]
                ]

                # 表格行
                for item in self.items:
                    violated = ", ".join(item.violated_items[:2])
                    if len(", ".join(item.violated_items)) > 2:
                        violated += "..."

                    recommendations = "; ".join(item.recommendations[:2])

                    severity_text = self.SEVERITY_LABELS.get(item.severity, item.severity)
                    ctype_text = self._constraint_type_display(item.constraint_type)

                    table_data.append([
                        item.patient_id,
                        item.constraint_id,
                        ctype_text,
                        severity_text,
                        Paragraph(violated, styles['Normal']),
                        Paragraph(item.description[:30], styles['Normal']),
                        Paragraph(recommendations[:30], styles['Normal']),
                    ])

                # 创建表格
                col_widths = [2*cm, 2.5*cm, 2.5*cm, 2*cm, 3.5*cm, 4*cm, 4*cm]
                table = Table(table_data, colWidths=col_widths, repeatRows=1)

                # 表格样式
                table_style = TableStyle([
                    # 表头样式
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4a90d9')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 9),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                    # 数据行样式
                    ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                    ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
                    ('ALIGN', (0, 1), (-1, -1), 'LEFT'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 1), (-1, -1), 8),
                    ('TOPPADDING', (0, 1), (-1, -1), 6),
                    ('BOTTOMPADDING', (0, 1), (-1, -1), 6),
                    # 网格
                    ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dddddd')),
                    # 严重程度着色
                    ('TEXTCOLOR', (3, 1), (3, -1), colors.HexColor('#dc3545')),  # critical=红
                ])

                # 根据严重程度设置行颜色
                for i, item in enumerate(self.items, start=1):
                    if item.severity == 'critical':
                        table_style.add('TEXTCOLOR', (3, i), (3, i), colors.HexColor('#dc3545'))
                    elif item.severity == 'major':
                        table_style.add('TEXTCOLOR', (3, i), (3, i), colors.HexColor('#fd7e14'))
                    elif item.severity == 'warning':
                        table_style.add('TEXTCOLOR', (3, i), (3, i), colors.HexColor('#ffc107'))

                table.setStyle(table_style)
                elements.append(table)
            else:
                # 无违规记录
                elements.append(Paragraph(
                    "═══ 台账为空（无违规记录）═══",
                    ParagraphStyle(
                        'EmptyStyle',
                        parent=styles['Normal'],
                        alignment=TA_CENTER,
                        textColor=colors.HexColor('#999999'),
                        fontSize=12
                    )
                ))

            # 页脚
            elements.append(Spacer(1, 1*cm))
            footer_style = ParagraphStyle(
                'FooterStyle',
                parent=styles['Normal'],
                fontSize=8,
                alignment=TA_CENTER,
                textColor=colors.HexColor('#999999')
            )
            elements.append(Paragraph(
                "质控标准CSP实时拦截引擎 | Generated by Quality Standard CSP Enforcer",
                footer_style
            ))

            # 构建 PDF
            doc.build(elements)
            return True

        except Exception as e:
            raise IOError(f"PDF 导出失败: {str(e)}")


def format_violations_as_table(violations: List[ViolationResult]) -> str:
    """
    便捷函数：将违规结果列表格式化为表格

    Args:
        violations: 违规结果列表

    Returns:
        表格字符串
    """
    formatter = LedgerFormatter(violations)
    return formatter.format_as_table()


def format_violations_as_dict(violations: List[ViolationResult]) -> Dict[str, Any]:
    """
    便捷函数：将违规结果列表格式化为 API JSON

    Args:
        violations: 违规结果列表

    Returns:
        API JSON 响应字典
    """
    formatter = LedgerFormatter(violations)
    return formatter.format_as_dict()


def format_violations_as_csv(violations: List[ViolationResult]) -> str:
    """
    便捷函数：将违规结果列表格式化为 CSV

    Args:
        violations: 违规结果列表

    Returns:
        CSV 格式字符串
    """
    formatter = LedgerFormatter(violations)
    return formatter.format_as_csv()


def format_violations_summary(violations: List[ViolationResult]) -> str:
    """
    便捷函数：将违规结果列表格式化为汇总统计

    Args:
        violations: 违规结果列表

    Returns:
        汇总统计字符串
    """
    formatter = LedgerFormatter(violations)
    return formatter.format_summary()


def export_violations_as_pdf(violations: List[ViolationResult], output_file: str) -> bool:
    """
    便捷函数：将违规结果列表导出为 PDF

    Args:
        violations: 违规结果列表
        output_file: PDF 输出文件路径

    Returns:
        是否成功导出
    """
    formatter = LedgerFormatter(violations)
    return formatter.to_pdf(output_file)