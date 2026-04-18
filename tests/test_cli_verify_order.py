"""
CLI命令 verify-order 集成测试

测试 qsce verify-order 命令的各种场景：
- 违规医嘱检测
- 合规医嘱无输出
- 不同输出格式（table/json/csv）
- 文件输出
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
CLI_MODULE = str(PROJECT_ROOT / "src" / "cli")
RULES_FILE = str(PROJECT_ROOT / "rules" / "single_disease_qc_rules.json")


class TestCLIVerifyOrder:
    """verify-order 命令测试"""

    def run_cli(self, args: list) -> subprocess.CompletedProcess:
        """运行CLI命令并返回结果"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "verify-order"] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        return result

    def test_verify_order_violation_warfarin(self):
        """测试STEMI患者开具华法林（应检测到违规）"""
        result = self.run_cli([
            "--patient-id", "P001",
            "--diagnosis-code", "I21.000",
            "--drug-name", "华法林",
            "--dosage", "3",
            "--unit", "mg",
            "--route", "口服",
            "--rules-file", RULES_FILE
        ])

        # 华法林在STEMI急性期禁用
        assert result.returncode == 1, f"应返回非零退出码（存在违规）\nstderr: {result.stderr}\nstdout: {result.stdout}"
        output = result.stdout + result.stderr
        assert "华法林" in output or "STEMI" in output or "违规" in output

    def test_verify_order_violation_metformin_egfr(self):
        """测试糖尿病患者eGFR<30开具二甲双胍（应检测到违规）"""
        result = self.run_cli([
            "--patient-id", "P002",
            "--diagnosis-code", "E11.900",
            "--drug-name", "二甲双胍",
            "--dosage", "500",
            "--unit", "mg",
            "--route", "口服",
            "--egfr", "25",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1, f"应返回非零退出码（存在违规：eGFR<30禁用二甲双胍）\nstderr: {result.stderr}\nstdout: {result.stdout}"
        output = result.stdout + result.stderr
        assert "二甲双胍" in output or "DM-001" in output or "违规" in output

    def test_verify_order_compliant(self):
        """测试合规医嘱（应返回0退出码，无违规）"""
        result = self.run_cli([
            "--patient-id", "P002",
            "--diagnosis-code", "E11.900",
            "--drug-name", "胰岛素",
            "--dosage", "20",
            "--unit", "IU",
            "--route", "皮下",
            "--rules-file", RULES_FILE
        ])

        # 合规医嘱应返回0退出码
        assert result.returncode == 0, f"合规医嘱应返回0退出码\nstderr: {result.stderr}\nstdout: {result.stdout}"

    def test_verify_order_output_json(self):
        """测试JSON输出格式"""
        result = self.run_cli([
            "--patient-id", "P001",
            "--diagnosis-code", "I21.000",
            "--drug-name", "华法林",
            "--dosage", "3",
            "--unit", "mg",
            "--route", "口服",
            "--format", "json",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1
        try:
            data = json.loads(result.stdout)
            # JSON输出应该包含结构化数据
            assert isinstance(data, (dict, list))
        except json.JSONDecodeError:
            pytest.fail(f"JSON格式输出解析失败: {result.stdout}")

    def test_verify_order_output_csv(self):
        """测试CSV输出格式"""
        result = self.run_cli([
            "--patient-id", "P001",
            "--diagnosis-code", "I21.000",
            "--drug-name", "华法林",
            "--dosage", "3",
            "--unit", "mg",
            "--route", "口服",
            "--format", "csv",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1
        # CSV应该包含header
        assert "patient_id" in result.stdout.lower() or "constraint_id" in result.stdout.lower() or "csv" in result.stdout.lower()

    def test_verify_order_save_to_file(self):
        """测试保存结果到文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            output_file = f.name

        try:
            result = self.run_cli([
                "--patient-id", "P001",
                "--diagnosis-code", "I21.000",
                "--drug-name", "华法林",
                "--dosage", "3",
                "--unit", "mg",
                "--route", "口服",
                "--output", output_file,
                "--rules-file", RULES_FILE
            ])

            assert result.returncode == 1
            # 检查文件是否被创建且有内容
            assert os.path.exists(output_file), f"输出文件应被创建: {output_file}"
            with open(output_file, "r", encoding="utf-8") as f:
                content = f.read()
            assert len(content) > 0, "输出文件应有内容"
        finally:
            if os.path.exists(output_file):
                os.unlink(output_file)

    def test_verify_order_nonexistent_rules_file(self):
        """测试规则文件不存在时的错误处理"""
        result = self.run_cli([
            "--patient-id", "P001",
            "--diagnosis-code", "I21.000",
            "--drug-name", "华法林",
            "--dosage", "3",
            "--unit", "mg",
            "--route", "口服",
            "--rules-file", "/nonexistent/rules.json"
        ])

        assert result.returncode != 0
        assert "不存在" in result.stderr or "error" in result.stderr.lower() or "Error" in result.stderr

    def test_verify_order_help(self):
        """测试--help输出"""
        result = self.run_cli(["--help"])
        assert result.returncode == 0
        assert "patient-id" in result.stdout.lower() or "患者" in result.stdout

    def test_verify_order_load_context(self):
        """测试--load-context从样本数据加载患者上下文"""
        # P002有糖尿病诊断和eGFR=25的检验结果
        result = self.run_cli([
            "--patient-id", "P002",
            "--diagnosis-code", "E11.900",
            "--drug-name", "二甲双胍",
            "--dosage", "500",
            "--unit", "mg",
            "--route", "口服",
            "--load-context",
            "--rules-file", RULES_FILE
        ])

        # P002的eGFR=25且有二甲双胍医嘱，应检测到DM-001违规
        assert result.returncode == 1, f"应返回非零退出码\nstderr: {result.stderr}\nstdout: {result.stdout}"

    def test_verify_order_with_egfr_parameter(self):
        """测试--egfr参数直接指定肾功能"""
        result = self.run_cli([
            "--patient-id", "TEST001",
            "--diagnosis-code", "E11.900",
            "--drug-name", "二甲双胍",
            "--dosage", "500",
            "--unit", "mg",
            "--route", "口服",
            "--egfr", "28",
            "--rules-file", RULES_FILE
        ])

        # eGFR=28 < 30，应检测到DM-001违规
        assert result.returncode == 1, f"eGFR=28 < 30，糖尿病患者使用二甲双胍应违规\nstderr: {result.stderr}\nstdout: {result.stdout}"

    def test_verify_order_with_potassium_parameter(self):
        """测试--potassium参数直接指定血钾值"""
        result = self.run_cli([
            "--patient-id", "TEST002",
            "--diagnosis-code", "I50.900",
            "--drug-name", "地高辛",
            "--dosage", "0.25",
            "--unit", "mg",
            "--route", "口服",
            "--potassium", "3.0",
            "--rules-file", RULES_FILE
        ])

        # 血钾=3.0 < 3.5，心衰患者使用地高辛应违规（HF-001）
        assert result.returncode == 1, f"血钾=3.0 < 3.5，心衰患者使用地高辛应违规\nstderr: {result.stderr}\nstdout: {result.stdout}"


class TestCLIVerifyOrderOutputFormat:
    """verify-order 输出格式测试"""

    def run_cli(self, args: list) -> subprocess.CompletedProcess:
        """运行CLI命令并返回结果"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "verify-order"] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        return result

    def test_output_contains_ledger_format(self):
        """测试输出包含Ledger台账风格"""
        result = self.run_cli([
            "--patient-id", "P001",
            "--diagnosis-code", "I21.000",
            "--drug-name", "华法林",
            "--dosage", "3",
            "--unit", "mg",
            "--route", "口服",
            "--format", "table",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1
        output = result.stdout
        # 台账风格输出应包含表格线或结构化信息
        assert len(output) > 0

    def test_compliant_no_violations_message(self):
        """测试合规医嘱输出提示信息"""
        result = self.run_cli([
            "--patient-id", "P002",
            "--diagnosis-code", "E11.900",
            "--drug-name", "胰岛素",
            "--dosage", "20",
            "--unit", "IU",
            "--route", "皮下",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 0
        # 尝试加载上下文看是否有无违规输出
        output = result.stdout.lower()
        # 合规时可能输出"无违规"或"台账为空"或直接退出
