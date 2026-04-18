"""
CLI命令 batch-verify 集成测试

测试 qsce batch-verify 命令的各种场景：
- 批量验证患者记录
- 统计摘要输出
- 按病种过滤
- 分格式输出
- 目录输出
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
RULES_FILE = str(PROJECT_ROOT / "rules" / "single_disease_qc_rules.json")


class TestCLIBatchVerify:
    """batch-verify 命令测试"""

    def run_cli(self, args: list) -> subprocess.CompletedProcess:
        """运行CLI命令并返回结果"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "batch-verify"] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        return result

    def test_batch_verify_with_violations(self, temp_data_file):
        """测试批量验证包含违规记录"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--rules-file", RULES_FILE
        ])

        # 存在违规记录时应返回非零退出码
        assert result.returncode == 1, f"应返回非零退出码（有违规记录）\nstderr: {result.stderr}\nstdout: {result.stdout}"
        output = result.stdout + result.stderr
        # 应包含统计摘要信息
        assert "总记录数" in output or "违规" in output

    def test_batch_verify_summary_only(self, temp_data_file):
        """测试只输出统计摘要"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--summary-only",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1  # 有违规仍返回1
        output = result.stdout
        # 应包含统计信息
        assert "总记录数" in output or "统计" in output

    def test_batch_verify_filter_disease(self, temp_data_file):
        """测试按病种过滤"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--filter-disease", "E11.900",
            "--rules-file", RULES_FILE
        ])

        # 过滤后仍有违规记录
        assert result.returncode == 1
        output = result.stdout + result.stderr
        assert "E11.900" in output or "2型糖尿病" in output or "统计" in output

    def test_batch_verify_no_matching_disease(self, temp_data_file):
        """测试过滤后无匹配病种"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--filter-disease", "J18.900",  # 肺炎（数据中没有）
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 0  # 无匹配记录，正常退出
        assert "没有找到" in result.stdout or "警告" in result.stdout

    def test_batch_verify_output_json_format(self, temp_data_file):
        """测试JSON输出格式（违规详情部分为JSON格式）"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--format", "json",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1
        output = result.stdout
        # 批量验证输出包含统计摘要和JSON格式的违规详情
        # JSON部分应包含 "page", "total_pages", "violations" 等字段
        assert '"page"' in output or '"total_pages"' in output or '"violations"' in output, \
            f"输出应包含JSON格式的违规详情，实际输出: {output[:500]}"

    def test_batch_verify_output_to_directory(self, temp_data_file, temp_output_dir):
        """测试输出到指定目录"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--output-dir", temp_output_dir,
            "--rules-file", RULES_FILE
        ])

        assert result.returncode == 1
        output = result.stdout + result.stderr
        assert "已保存" in output or "Ledger" in output
        # 检查输出目录是否有文件生成
        files = os.listdir(temp_output_dir)
        assert len(files) > 0, "输出目录应有文件生成"

    def test_batch_verify_nonexistent_file(self):
        """测试数据文件不存在时的错误处理"""
        result = self.run_cli([
            "--data-file", "/nonexistent/patients.json",
            "--rules-file", RULES_FILE
        ])

        assert result.returncode != 0
        assert "不存在" in result.stderr or "error" in result.stderr.lower() or "Error" in result.stderr

    def test_batch_verify_help(self):
        """测试--help输出"""
        result = self.run_cli(["--help"])
        assert result.returncode == 0
        assert "data-file" in result.stdout.lower() or "数据" in result.stdout

    def test_batch_verify_compliant_records(self, sample_patient_compliant):
        """测试批量验证只有合规记录"""
        # 创建临时文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(sample_patient_compliant, f, ensure_ascii=False)
            temp_file = f.name

        try:
            result = self.run_cli([
                "--data-file", temp_file,
                "--rules-file", RULES_FILE
            ])

            # 无违规记录时应返回0退出码
            assert result.returncode == 0, f"合规记录应返回0退出码\nstderr: {result.stderr}\nstdout: {result.stdout}"
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)

    def test_batch_verify_statistics_breakdown(self, temp_data_file):
        """测试统计分类输出"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--rules-file", RULES_FILE
        ])

        output = result.stdout + result.stderr
        # 应包含按严重程度或类型的统计
        assert "严重" in output or "类型" in output or "critical" in output.lower() or "medication" in output.lower()


class TestCLIBatchVerifyEdgeCases:
    """batch-verify 边界情况测试"""

    def run_cli(self, args: list) -> subprocess.CompletedProcess:
        """运行CLI命令并返回结果"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "batch-verify"] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        return result

    def test_batch_verify_empty_file(self):
        """测试空数据文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump({"patients": []}, f, ensure_ascii=False)
            temp_file = f.name

        try:
            result = self.run_cli([
                "--data-file", temp_file,
                "--rules-file", RULES_FILE
            ])

            assert result.returncode == 0  # 空数据正常处理
            assert "没有" in result.stdout or "空" in result.stdout
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)

    def test_batch_verify_invalid_json(self):
        """测试无效JSON文件"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            f.write("{ invalid json content")
            temp_file = f.name

        try:
            result = self.run_cli([
                "--data-file", temp_file,
                "--rules-file", RULES_FILE
            ])

            assert result.returncode != 0
            assert "错误" in result.stderr or "error" in result.stderr.lower()
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)

    def test_batch_verify_direct_list_format(self):
        """测试直接数组格式（无patients包装）"""
        data = [
            {
                "patient_id": "DIRECT_001",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD001", "drug_name": "二甲双胍", "dosage": 500, "dosage_unit": "mg", "route": "口服"}
                ],
                "lab_results": {
                    "eGFR": {"value": 25}
                }
            }
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
            temp_file = f.name

        try:
            result = self.run_cli([
                "--data-file", temp_file,
                "--rules-file", RULES_FILE
            ])

            # 数组格式应被支持
            assert result.returncode == 1  # 有违规
        finally:
            if os.path.exists(temp_file):
                os.unlink(temp_file)

    def test_batch_verify_page_size(self, temp_data_file):
        """测试分页大小参数"""
        result = self.run_cli([
            "--data-file", temp_data_file,
            "--page-size", "2",
            "--rules-file", RULES_FILE
        ])

        # 应该能正常处理分页参数（不验证分页逻辑，只验证不报错）
        assert result.returncode in [0, 1]  # 可能超时或正常退出


class TestCLICombinedWorkflow:
    """CLI命令组合工作流测试"""

    def run_cli(self, args: list) -> subprocess.CompletedProcess:
        """运行CLI命令并返回结果"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli"] + args,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        return result

    def test_verify_order_then_batch_workflow(self, temp_data_file):
        """测试verify-order和batch-verify组合工作流"""
        # 先用verify-order检查单条（需要指定--egfr 25才能触发违规）
        result1 = self.run_cli([
            "verify-order",
            "--patient-id", "BATCH_V001",
            "--diagnosis-code", "E11.900",
            "--drug-name", "二甲双胍",
            "--dosage", "500",
            "--unit", "mg",
            "--route", "口服",
            "--egfr", "25",
            "--rules-file", RULES_FILE
        ])

        assert result1.returncode == 1, "二甲双胍+eGFR<30应违规"

        # 再用batch-verify批量检查
        result2 = self.run_cli([
            "batch-verify",
            "--data-file", temp_data_file,
            "--summary-only",
            "--rules-file", RULES_FILE
        ])

        assert result2.returncode == 1, "批量检查应检测到违规"
        assert "总记录数" in result2.stdout
