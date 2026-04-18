"""
演示数据生成器

生成大量模拟患者数据，用于演示和压力测试质控标准CSP拦截引擎。

用法:
    python -m tools.demo_data_generator --count 100 --output=data/generated.json
    python -m tools.demo_data_generator --count 50 --seed 42 --output=data/test.json
    python -m tools.demo_data_generator --count 200 --violation-rate 0.3 --output=data/demo.json
"""

import argparse
import json
import random
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# 尝试导入Click，如果不可用则使用argparse
try:
    import click
    HAS_CLICK = True
except ImportError:
    HAS_CLICK = False


# 常量定义
DISEASE_CODES = [
    "I21.000",  # ST段抬高型心肌梗死（STEMI）
    "NSTEMI",   # 非ST段抬高型心肌梗死
    "Z01.801",  # 围手术期抗菌药物预防性使用
    "E11.900",  # 2型糖尿病
    "K35.900",  # 急性阑尾炎（穿孔后保守治疗）
    "I50.900",  # 心力衰竭
    "I63.900",  # 急性脑梗死
    "J18.900",  # 社区获得性肺炎
    "N17.900",  # 急性肾损伤
    "O82.900",  # 剖宫产术
]

DISEASE_NAMES = {
    "I21.000": "ST段抬高型心肌梗死（STEMI）",
    "NSTEMI": "非ST段抬高型心肌梗死（NSTEMI）",
    "Z01.801": "围手术期抗菌药物预防性使用",
    "E11.900": "2型糖尿病",
    "K35.900": "急性阑尾炎（穿孔后保守治疗）",
    "I50.900": "心力衰竭（慢性心力衰竭急性加重）",
    "I63.900": "急性脑梗死（缺血性卒中）",
    "J18.900": "社区获得性肺炎（CAP）",
    "N17.900": "急性肾损伤（AKI）",
    "O82.900": "剖宫产术（子宫下段横切口）",
}

# 各病种的典型年龄范围
DISEASE_AGE_RANGES = {
    "I21.000": (45, 85),
    "NSTEMI": (50, 85),
    "Z01.801": (18, 80),
    "E11.900": (30, 80),
    "K35.900": (15, 70),
    "I50.900": (50, 90),
    "I63.900": (40, 85),
    "J18.900": (18, 90),
    "N17.900": (20, 85),
    "O82.900": (20, 45),
}

# 常见姓氏和名字
SURNAMES = [
    "王", "李", "张", "刘", "陈", "杨", "黄", "赵", "周", "吴",
    "徐", "孙", "马", "朱", "胡", "郭", "何", "林", "罗", "高",
]

GIVEN_NAMES = [
    "伟", "芳", "强", "静", "丽", "敏", "军", "杰", "涛", "超",
    "秀英", "华", "明", "珍", "娟", "婷", "辉", "彬", "鹏", "飞",
    "玲", "艳", "梅", "兰", "云", "龙", "波", "勇", "刚", "平",
]

# 科室
DEPARTMENTS = [
    "心内科", "消化内科", "呼吸内科", "肾内科", "内分泌科",
    "神经内科", "骨科", "普外科", "妇产科", "急诊科",
]

# 医生
DOCTORS = [
    "李明", "王强", "张华", "赵军", "孙伟",
    "周涛", "吴静", "郑杰", "王芳", "刘洋",
]

# 药物库（按病种分组）
DRUGS_BY_DISEASE = {
    "I21.000": {
        "compliant": [
            {"drug_name": "阿司匹林", "drug_code": "N02BA01", "dosage": 100, "unit": "mg", "route": "口服"},
            {"drug_name": "氯吡格雷", "drug_code": "N05BA06", "dosage": 75, "unit": "mg", "route": "口服"},
            {"drug_name": "替格瑞洛", "drug_code": "N02BA04", "dosage": 90, "unit": "mg", "route": "口服"},
            {"drug_name": "替罗非班", "drug_code": "L01BB04", "dosage": 0.28, "unit": "mg/kg", "route": "静脉泵入"},
        ],
        "violating": [
            {"drug_name": "华法林", "drug_code": "B01AA03", "dosage": 3, "unit": "mg", "route": "口服", "violation": "STEMI-001"},
            {"drug_name": "利伐沙班", "drug_code": "B01AE07", "dosage": 15, "unit": "mg", "route": "口服", "violation": "STEMI-001"},
            {"drug_name": "替罗非班", "drug_code": "L01BB04", "dosage": 0.6, "unit": "mg/kg", "route": "静脉泵入", "violation": "STEMI-002"},
        ],
    },
    "NSTEMI": {
        "compliant": [
            {"drug_name": "阿司匹林", "drug_code": "N02BA01", "dosage": 100, "unit": "mg", "route": "口服"},
            {"drug_name": "氯吡格雷", "drug_code": "N05BA06", "dosage": 75, "unit": "mg", "route": "口服"},
        ],
        "violating": [
            {"drug_name": "rt-PA", "drug_code": "B01AD02", "dosage": 50, "unit": "mg", "route": "静脉滴注", "violation": "NSTEMI-001"},
            {"drug_name": "阿替普酶", "drug_code": "B01AD02", "dosage": 50, "unit": "mg", "route": "静脉滴注", "violation": "NSTEMI-001"},
        ],
    },
    "Z01.801": {
        "compliant": [
            {"drug_name": "头孢呋辛", "drug_code": "J01DC03", "dosage": 1.5, "unit": "g", "route": "静脉滴注"},
            {"drug_name": "头孢唑林", "drug_code": "J01DB04", "dosage": 1, "unit": "g", "route": "静脉滴注"},
        ],
        "violating": [
            {"drug_name": "替考拉宁", "drug_code": "J01XA02", "dosage": 400, "unit": "mg", "route": "静脉滴注", "violation": "SURG-002"},
            {"drug_name": "头孢曲松", "drug_code": "J01DC13", "dosage": 2, "unit": "g", "route": "静脉滴注", "violation": "SURG-001"},  # 超剂量
        ],
    },
    "E11.900": {
        "compliant": [
            {"drug_name": "胰岛素", "drug_code": "A10AB01", "dosage": 20, "unit": "U", "route": "皮下注射"},
            {"drug_name": "西格列汀", "drug_code": "A10BH02", "dosage": 100, "unit": "mg", "route": "口服"},
            {"drug_name": "利格列汀", "drug_code": "A10BH05", "dosage": 5, "unit": "mg", "route": "口服"},
        ],
        "violating": [
            {"drug_name": "二甲双胍", "drug_code": "A10BA02", "dosage": 500, "unit": "mg", "route": "口服", "violation": "DM-001", "lab": {"eGFR": 25}},
            {"drug_name": "格列本脲", "drug_code": "A10BB01", "dosage": 5, "unit": "mg", "route": "口服", "violation": "DM-002", "lab": {"eGFR": 25}},
            {"drug_name": "恩格列净", "drug_code": "A10BH01", "dosage": 10, "unit": "mg", "route": "口服", "violation": "DM-003", "lab": {"eGFR": 20}},
        ],
    },
    "K35.900": {
        "compliant": [
            {"drug_name": "头孢曲松", "drug_code": "J01DC13", "dosage": 2, "unit": "g", "route": "静脉滴注"},
            {"drug_name": "甲硝唑", "drug_code": "J01XD01", "dosage": 0.5, "unit": "g", "route": "静脉滴注"},
        ],
        "violating": [
            {"drug_name": "左氧氟沙星", "drug_code": "J01MA01", "dosage": 500, "unit": "mg", "route": "静脉滴注", "violation": "APP-001"},
            {"drug_name": "甲硝唑", "drug_code": "J01XD01", "dosage": 2, "unit": "g", "route": "静脉滴注", "violation": "APP-002"},
        ],
    },
    "I50.900": {
        "compliant": [
            {"drug_name": "呋塞米", "drug_code": "C03CA01", "dosage": 40, "unit": "mg", "route": "口服"},
            {"drug_name": "地高辛", "drug_code": "C01AA05", "dosage": 0.125, "unit": "mg", "route": "口服"},
        ],
        "violating": [
            {"drug_name": "地高辛", "drug_code": "C01AA05", "dosage": 0.25, "unit": "mg", "route": "口服", "violation": "HF-001", "lab": {"血钾": 3.0}},
            {"drug_name": "呋塞米", "drug_code": "C03CA01", "dosage": 250, "unit": "mg", "route": "静脉推注", "violation": "HF-003"},
        ],
    },
    "I63.900": {
        "compliant": [
            {"drug_name": "阿司匹林", "drug_code": "N02BA01", "dosage": 100, "unit": "mg", "route": "口服"},
            {"drug_name": "氯吡格雷", "drug_code": "N05BA06", "dosage": 75, "unit": "mg", "route": "口服"},
        ],
        "violating": [
            {"drug_name": "华法林", "drug_code": "B01AA03", "dosage": 3, "unit": "mg", "route": "口服", "violation": "STROKE-002"},
            {"drug_name": "利伐沙班", "drug_code": "B01AE07", "dosage": 15, "unit": "mg", "route": "口服", "violation": "STROKE-002"},
        ],
    },
    "J18.900": {
        "compliant": [
            {"drug_name": "阿莫西林", "drug_code": "J01CA04", "dosage": 500, "unit": "mg", "route": "口服"},
            {"drug_name": "莫西沙星", "drug_code": "J01MA14", "dosage": 400, "unit": "mg", "route": "口服"},
        ],
        "violating": [
            {"drug_name": "头孢曲松", "drug_code": "J01DC13", "dosage": 2, "unit": "g", "route": "静脉滴注", "violation": "CAP-001"},
            {"drug_name": "莫西沙星", "drug_code": "J01MA14", "dosage": 400, "unit": "mg", "route": "口服", "violation": "CAP-002"},
        ],
    },
    "N17.900": {
        "compliant": [
            {"drug_name": "哌拉西林他唑巴坦", "drug_code": "J01CR02", "dosage": 4.5, "unit": "g", "route": "静脉滴注"},
        ],
        "violating": [
            {"drug_name": "碘普罗胺", "drug_code": "V08AB02", "dosage": 100, "unit": "mL", "route": "静脉注射", "violation": "AKI-001"},
            {"drug_name": "庆大霉素", "drug_code": "J01GB03", "dosage": 80, "unit": "mg", "route": "静脉滴注", "violation": "AKI-001"},
        ],
    },
    "O82.900": {
        "compliant": [
            {"drug_name": "缩宫素", "drug_code": "H01BB02", "dosage": 10, "unit": "U", "route": "子宫体注射"},
        ],
        "violating": [
            {"drug_name": "缩宫素", "drug_code": "H01BB02", "dosage": 25, "unit": "U", "route": "静脉滴注", "violation": "CS-001"},
            {"drug_name": "麦角新碱", "drug_code": "H01BA02", "dosage": 0.2, "unit": "mg", "route": "肌内注射", "violation": "CS-002"},
        ],
    },
}

# 检验结果模板
LAB_TEMPLATES = {
    "eGFR": {"unit": "ml/min/1.73m²", "reference_range": "≥90"},
    "血钾": {"unit": "mmol/L", "reference_range": "3.5-5.3"},
    "血小板计数": {"unit": "×10⁹/L", "reference_range": "100-300"},
    "白细胞计数": {"unit": "×10⁹/L", "reference_range": "3.5-9.5"},
    "中性粒细胞比例": {"unit": "%", "reference_range": "40-75"},
}

# 检验项目代码
LAB_CODES = {
    "eGFR": "eGFR",
    "血钾": "K",
    "血小板计数": "PLT",
    "白细胞计数": "WBC",
    "中性粒细胞比例": "NEUT%",
}


def generate_patient_id(index: int) -> str:
    """生成患者ID"""
    return f"GEN{index:05d}"


def generate_name() -> str:
    """生成随机姓名"""
    surname = random.choice(SURNAMES)
    given_name = random.choice(GIVEN_NAMES)
    return surname + given_name


def generate_age(disease_code: str) -> int:
    """根据病种生成随机年龄"""
    min_age, max_age = DISEASE_AGE_RANGES.get(disease_code, (20, 80))
    return random.randint(min_age, max_age)


def generate_gender() -> str:
    """生成随机性别"""
    return random.choice(["M", "F"])


def generate_datetime(base_date: Optional[datetime] = None, hour_range: int = 8) -> str:
    """生成随机时间"""
    if base_date is None:
        base_date = datetime.now()
    random_hours = random.randint(0, hour_range)
    random_minutes = random.randint(0, 59)
    random_seconds = random.randint(0, 59)
    result = base_date.replace(
        hour=0, minute=0, second=0
    ) + timedelta(hours=random_hours, minutes=random_minutes, seconds=random_seconds)
    return result.strftime("%Y-%m-%dT%H:%M:%S")


def generate_order(
    disease_code: str,
    base_time: datetime,
    include_violation: bool,
    violation_requirement: Optional[Dict] = None
) -> Dict[str, Any]:
    """生成单条医嘱"""
    drug_pool = DRUGS_BY_DISEASE.get(disease_code, {})

    if include_violation and drug_pool.get("violating"):
        drug = random.choice(drug_pool["violating"])
        order = {
            "order_id": f"ORD{uuid.uuid4().hex[:8].upper()}",
            "drug_code": drug["drug_code"],
            "drug_name": drug["drug_name"],
            "dosage": drug["dosage"],
            "dosage_unit": drug["unit"],
            "route": drug["route"],
            "department": random.choice(DEPARTMENTS),
            "doctor": random.choice(DOCTORS),
            "order_time": generate_datetime(base_time, 4),
        }
        order["_violation_id"] = drug.get("violation")
        if "lab" in drug:
            order["_lab_conditions"] = drug["lab"]
        return order
    elif drug_pool.get("compliant"):
        drug = random.choice(drug_pool["compliant"])
        return {
            "order_id": f"ORD{uuid.uuid4().hex[:8].upper()}",
            "drug_code": drug["drug_code"],
            "drug_name": drug["drug_name"],
            "dosage": drug["dosage"],
            "dosage_unit": drug["unit"],
            "route": drug["route"],
            "department": random.choice(DEPARTMENTS),
            "doctor": random.choice(DOCTORS),
            "order_time": generate_datetime(base_time, 4),
        }
    else:
        # 默认药物
        return {
            "order_id": f"ORD{uuid.uuid4().hex[:8].upper()}",
            "drug_code": "N02BA01",
            "drug_name": "阿司匹林",
            "dosage": 100,
            "dosage_unit": "mg",
            "route": "口服",
            "department": random.choice(DEPARTMENTS),
            "doctor": random.choice(DOCTORS),
            "order_time": generate_datetime(base_time, 4),
        }


def generate_lab_results(
    disease_code: str,
    base_time: datetime,
    violation_requirement: Optional[Dict] = None
) -> Dict[str, Dict[str, Any]]:
    """生成检验结果（返回dict格式以匹配solver期望）"""
    labs = {}  # 使用dict格式: {lab_test_name: {value, unit}}

    # 根据病种添加相关检验
    if disease_code in ["E11.900", "I50.900", "N17.900"]:
        eGFR_value = 85
        if violation_requirement and "eGFR" in violation_requirement:
            eGFR_value = violation_requirement["eGFR"]
        elif random.random() < 0.3:
            eGFR_value = random.randint(20, 29)  # 30%的概率eGFR<30
        labs["eGFR"] = {
            "value": eGFR_value,
            "unit": LAB_TEMPLATES["eGFR"]["unit"],
        }

    if disease_code == "I50.900":
        potassium_value = 4.2
        if violation_requirement and "血钾" in violation_requirement:
            potassium_value = violation_requirement["血钾"]
        elif random.random() < 0.3:
            potassium_value = round(random.uniform(2.5, 3.4), 1)  # 30%概率低钾
        labs["血钾"] = {
            "value": potassium_value,
            "unit": LAB_TEMPLATES["血钾"]["unit"],
        }

    if disease_code in ["K35.900", "Z01.801"]:
        labs["白细胞计数"] = {
            "value": round(random.uniform(4.0, 15.0), 1),
            "unit": LAB_TEMPLATES["白细胞计数"]["unit"],
        }
        labs["中性粒细胞比例"] = {
            "value": random.randint(50, 85),
            "unit": LAB_TEMPLATES["中性粒细胞比例"]["unit"],
        }

    if disease_code == "I21.000":
        labs["血小板计数"] = {
            "value": random.randint(150, 300),
            "unit": LAB_TEMPLATES["血小板计数"]["unit"],
        }
        labs["血钾"] = {
            "value": round(random.uniform(3.5, 5.0), 1),
            "unit": LAB_TEMPLATES["血钾"]["unit"],
        }

    return labs


def generate_patient(
    index: int,
    disease_code: str,
    violation_rate: float,
    base_time: Optional[datetime] = None
) -> Dict[str, Any]:
    """生成单个患者数据"""
    if base_time is None:
        base_time = datetime.now()

    patient_id = generate_patient_id(index)
    name = generate_name()
    age = generate_age(disease_code)
    gender = generate_gender()
    disease_name = DISEASE_NAMES.get(disease_code, disease_code)

    # 决定是否包含违规
    include_violation = random.random() < violation_rate

    # 生成医嘱
    order_count = random.randint(1, 4)
    orders = []
    for i in range(order_count):
        order = generate_order(disease_code, base_time, i == 0 and include_violation)
        orders.append(order)

    # 生成诊断
    diagnoses = [{
        "diagnosis_code": disease_code,
        "diagnosis_name": disease_name,
        "diagnosis_type": "PRIMARY",
        "diagnosis_time": generate_datetime(base_time, 1),
    }]

    # 生成检验结果
    lab_results = generate_lab_results(
        disease_code,
        base_time,
        violation_requirement=orders[0].get("_lab_conditions") if orders else None
    )

    patient = {
        "patient_id": patient_id,
        "name": name,
        "age": age,
        "gender": gender,
        "orders": orders,
        "diagnoses": diagnoses,
        "lab_results": lab_results,
    }

    return patient


def generate_demo_data(
    count: int,
    violation_rate: float = 0.3,
    seed: Optional[int] = None,
    disease_codes: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    生成演示数据

    Args:
        count: 生成患者数量
        violation_rate: 违规率（0.0-1.0）
        seed: 随机种子（用于复现）
        disease_codes: 指定病种编码列表

    Returns:
        包含患者数据的字典
    """
    if seed is not None:
        random.seed(seed)

    if disease_codes is None:
        disease_codes = DISEASE_CODES

    base_time = datetime.now() - timedelta(days=1)

    patients = []
    for i in range(1, count + 1):
        disease_code = random.choice(disease_codes)
        patient = generate_patient(i, disease_code, violation_rate, base_time)
        patients.append(patient)

    return {
        "patients": patients,
        "metadata": {
            "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "count": count,
            "violation_rate": violation_rate,
            "seed": seed,
            "disease_codes": disease_codes,
        }
    }


def save_to_file(data: Dict[str, Any], output_path: str) -> None:
    """保存数据到文件"""
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已生成 {data['metadata']['count']} 条患者数据")
    print(f"数据已保存至: {output_path}")
    print(f"生成时间: {data['metadata']['generated_at']}")
    print(f"随机种子: {data['metadata']['seed']}")


def load_rules_disease_codes(rules_file: str) -> List[str]:
    """从规则文件加载病种编码"""
    rules_path = Path(rules_file)
    if not rules_path.exists():
        print(f"警告: 规则文件不存在 {rules_file}，使用默认病种列表")
        return DISEASE_CODES

    try:
        with open(rules_path, "r", encoding="utf-8") as f:
            rules_data = json.load(f)

        disease_codes = []
        for disease in rules_data.get("diseases", []):
            disease_codes.append(disease["disease_code"])

        if disease_codes:
            return disease_codes
        else:
            print("警告: 规则文件中未找到病种，使用默认列表")
            return DISEASE_CODES
    except Exception as e:
        print(f"警告: 读取规则文件失败: {e}，使用默认病种列表")
        return DISEASE_CODES


# Click CLI
@click.command()
@click.option(
    "--count", "-c",
    type=int,
    default=100,
    help="生成患者数量（默认: 100）"
)
@click.option(
    "--output", "-o",
    type=click.Path(),
    default="data/generated.json",
    help="输出文件路径（默认: data/generated.json）"
)
@click.option(
    "--seed", "-s",
    type=int,
    default=None,
    help="随机种子（用于复现结果）"
)
@click.option(
    "--violation-rate", "-v",
    type=float,
    default=0.3,
    help="违规率 0.0-1.0（默认: 0.3，即30%%的患者包含违规医嘱）"
)
@click.option(
    "--rules-file", "-r",
    type=click.Path(exists=True),
    default="rules/single_disease_qc_rules.json",
    help="规则库文件路径"
)
@click.option(
    "--preview", "-p",
    is_flag=True,
    help="仅预览生成的数据结构，不写入文件"
)
def main(
    count: int,
    output: str,
    seed: Optional[int],
    violation_rate: float,
    rules_file: str,
    preview: bool
):
    """
    质控标准CSP拦截引擎 - 演示数据生成器

    生成大量模拟患者数据，用于演示和压力测试。
    """
    if violation_rate < 0 or violation_rate > 1:
        print("错误: violation-rate 必须在 0.0 到 1.0 之间")
        sys.exit(1)

    if count < 1:
        print("错误: count 必须大于 0")
        sys.exit(1)

    # 加载病种编码
    disease_codes = load_rules_disease_codes(rules_file)
    print(f"已加载 {len(disease_codes)} 个病种")

    # 生成数据
    data = generate_demo_data(
        count=count,
        violation_rate=violation_rate,
        seed=seed,
        disease_codes=disease_codes
    )

    if preview:
        print("\n=== 预览（仅显示第一条患者数据）===")
        if data["patients"]:
            print(json.dumps(data["patients"][0], ensure_ascii=False, indent=2))
        print(f"\n（共 {count} 条患者数据）")
    else:
        save_to_file(data, output)

        # 统计违规情况
        violation_count = sum(
            1 for p in data["patients"]
            if any("_violation_id" in o for o in p.get("orders", []))
        )
        print(f"预计包含违规医嘱的患者数: {violation_count} ({violation_count/count*100:.1f}%)")


def run_argparse():
    """使用 argparse 运行（当Click不可用时）"""
    parser = argparse.ArgumentParser(
        description="质控标准CSP拦截引擎 - 演示数据生成器"
    )
    parser.add_argument(
        "--count", "-c",
        type=int,
        default=100,
        help="生成患者数量（默认: 100）"
    )
    parser.add_argument(
        "--output", "-o",
        type=str,
        default="data/generated.json",
        help="输出文件路径（默认: data/generated.json）"
    )
    parser.add_argument(
        "--seed", "-s",
        type=int,
        default=None,
        help="随机种子（用于复现结果）"
    )
    parser.add_argument(
        "--violation-rate", "-v",
        type=float,
        default=0.3,
        help="违规率 0.0-1.0（默认: 0.3）"
    )
    parser.add_argument(
        "--rules-file", "-r",
        type=str,
        default="rules/single_disease_qc_rules.json",
        help="规则库文件路径"
    )
    parser.add_argument(
        "--preview", "-p",
        action="store_true",
        help="仅预览生成的数据结构，不写入文件"
    )

    args = parser.parse_args()

    if args.violation_rate < 0 or args.violation_rate > 1:
        print("错误: violation-rate 必须在 0.0 到 1.0 之间")
        sys.exit(1)

    if args.count < 1:
        print("错误: count 必须大于 0")
        sys.exit(1)

    disease_codes = load_rules_disease_codes(args.rules_file)
    print(f"已加载 {len(disease_codes)} 个病种")

    data = generate_demo_data(
        count=args.count,
        violation_rate=args.violation_rate,
        seed=args.seed,
        disease_codes=disease_codes
    )

    if args.preview:
        print("\n=== 预览（仅显示第一条患者数据）===")
        if data["patients"]:
            print(json.dumps(data["patients"][0], ensure_ascii=False, indent=2))
        print(f"\n（共 {args.count} 条患者数据）")
    else:
        save_to_file(data, args.output)

        violation_count = sum(
            1 for p in data["patients"]
            if any("_violation_id" in o for o in p.get("orders", []))
        )
        print(f"预计包含违规医嘱的患者数: {violation_count} ({violation_count/args.count*100:.1f}%)")


if __name__ == "__main__":
    if HAS_CLICK:
        main()
    else:
        run_argparse()
