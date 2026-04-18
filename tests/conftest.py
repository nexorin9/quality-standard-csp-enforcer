"""
Pytest fixtures 提供测试用患者数据

用于CLI集成测试和Web API测试。
"""

import json
import os
import pytest
import tempfile
from pathlib import Path


# 获取测试用数据文件路径
TEST_DATA_DIR = Path(__file__).parent.parent / "data" / "samples"
TEST_RULES_FILE = Path(__file__).parent.parent / "rules" / "single_disease_qc_rules.json"


@pytest.fixture
def test_rules_file():
    """返回测试用规则文件路径"""
    return str(TEST_RULES_FILE)


@pytest.fixture
def patient_orders_file():
    """返回测试用患者医嘱文件路径"""
    return str(TEST_DATA_DIR / "patient_orders.json")


@pytest.fixture
def patient_diagnoses_file():
    """返回测试用患者诊断文件路径"""
    return str(TEST_DATA_DIR / "patient_diagnoses.json")


@pytest.fixture
def patient_lab_results_file():
    """返回测试用患者检验结果文件路径"""
    return str(TEST_DATA_DIR / "patient_lab_results.json")


@pytest.fixture
def sample_patient_orders():
    """返回P001患者（STEMI）的医嘱数据（包含违规医嘱：华法林）"""
    return {
        "patient_id": "P001",
        "name": "张伟",
        "diagnoses": [
            {"diagnosis_code": "I21.000", "diagnosis_name": "ST段抬高型心肌梗死（STEMI）", "diagnosis_type": "PRIMARY"}
        ],
        "orders": [
            {"order_id": "ORD001", "drug_code": "N05BA06", "drug_name": "氯吡格雷", "dosage": 75, "dosage_unit": "mg", "route": "口服"},
            {"order_id": "ORD002", "drug_code": "N02BA01", "drug_name": "阿司匹林", "dosage": 100, "dosage_unit": "mg", "route": "口服"},
            {"order_id": "ORD003", "drug_code": "B01AA03", "drug_name": "华法林", "dosage": 3, "dosage_unit": "mg", "route": "口服"},
        ]
    }


@pytest.fixture
def sample_patient_with_violation():
    """返回有违规的患者记录（糖尿病+eGFR<30+二甲双胍）"""
    return {
        "patients": [
            {
                "patient_id": "TEST_V001",
                "name": "测试患者A",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD001", "drug_code": "A10BA02", "drug_name": "二甲双胍", "dosage": 500, "dosage_unit": "mg", "route": "口服"}
                ],
                "lab_results": {
                    "eGFR": {"value": 25, "unit": "ml/min/1.73m²"}
                }
            }
        ]
    }


@pytest.fixture
def sample_patient_compliant():
    """返回合规的患者记录（糖尿病+eGFR>30+胰岛素）"""
    return {
        "patients": [
            {
                "patient_id": "TEST_C001",
                "name": "测试患者B",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD001", "drug_code": "A10AD01", "drug_name": "胰岛素", "dosage": 20, "dosage_unit": "IU", "route": "皮下"}
                ],
                "lab_results": {
                    "eGFR": {"value": 90, "unit": "ml/min/1.73m²"}
                }
            }
        ]
    }


@pytest.fixture
def sample_batch_data():
    """返回批量测试数据（包含违规和合规记录）"""
    return {
        "patients": [
            {
                "patient_id": "BATCH_V001",
                "name": "批量测试违规1",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD001", "drug_code": "A10BA02", "drug_name": "二甲双胍", "dosage": 500, "dosage_unit": "mg", "route": "口服"}
                ],
                "lab_results": {
                    "eGFR": {"value": 25, "unit": "ml/min/1.73m²"}
                }
            },
            {
                "patient_id": "BATCH_C001",
                "name": "批量测试合规1",
                "diagnoses": [
                    {"diagnosis_code": "E11.900", "diagnosis_name": "2型糖尿病", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD002", "drug_code": "A10AD01", "drug_name": "胰岛素", "dosage": 20, "dosage_unit": "IU", "route": "皮下"}
                ],
                "lab_results": {
                    "eGFR": {"value": 90, "unit": "ml/min/1.73m²"}
                }
            },
            {
                "patient_id": "BATCH_V002",
                "name": "批量测试违规2",
                "diagnoses": [
                    {"diagnosis_code": "I50.900", "diagnosis_name": "心力衰竭", "diagnosis_type": "PRIMARY"}
                ],
                "orders": [
                    {"order_id": "ORD003", "drug_code": "C01AA05", "drug_name": "地高辛", "dosage": 0.25, "dosage_unit": "mg", "route": "口服"},
                    {"order_id": "ORD004", "drug_code": "C03CA01", "drug_name": "呋塞米", "dosage": 250, "dosage_unit": "mg", "route": "静脉推注"}
                ],
                "lab_results": {
                    "血钾": {"value": 3.0, "unit": "mmol/L"}
                }
            }
        ]
    }


@pytest.fixture
def temp_data_file(sample_batch_data):
    """创建临时数据文件并返回路径，测试后自动清理"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(sample_batch_data, f, ensure_ascii=False)
        temp_path = f.name

    yield temp_path

    # 清理
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def temp_output_dir():
    """创建临时输出目录并返回路径，测试后自动清理"""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir

    # 清理
    import shutil
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
