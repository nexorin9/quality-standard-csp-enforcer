"""
系统自检脚本

检查 Python 版本、依赖包、数据目录、规则库等是否正确配置。

用法:
    python -m tools.verify_installation
"""

import importlib
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple


# 必需的依赖包
REQUIRED_PACKAGES = [
    ("python-constraint", "constraint"),
    ("click", "click"),
    ("flask", "flask"),
    ("pandas", "pandas"),
    ("jsonschema", "jsonschema"),
    ("reportlab", "reportlab"),
    ("python-dotenv", "dotenv"),
]

# 可选的依赖包
OPTIONAL_PACKAGES = [
    ("flask-socketio", "flask_socketio"),
    ("python-socketio", "socketio"),
    ("eventlet", "eventlet"),
    ("fhir.resources", "fhir.resources"),
]


class CheckResult:
    """检查结果"""

    def __init__(self):
        self.checks: List[Tuple[str, bool, str]] = []  # (name, passed, detail)

    def add(self, name: str, passed: bool, detail: str = ""):
        self.checks.append((name, passed, detail))

    def all_passed(self) -> bool:
        return all(passed for _, passed, _ in self.checks)

    def summary(self) -> str:
        lines = []
        passed_count = sum(1 for _, p, _ in self.checks if p)
        total_count = len(self.checks)
        lines.append(f"=" * 50)
        lines.append(f"  系统自检报告")
        lines.append(f"=" * 50)
        lines.append(f"")

        for name, passed, detail in self.checks:
            status = "✅ PASS" if passed else "❌ FAIL"
            lines.append(f"  [{status}] {name}")
            if detail:
                lines.append(f"         {detail}")

        lines.append("")
        lines.append("-" * 50)
        if self.all_passed():
            lines.append(f"  ✅ 所有检查通过 ({passed_count}/{total_count})")
        else:
            failed = [name for name, passed, _ in self.checks if not passed]
            lines.append(f"  ❌ 检查失败 ({passed_count}/{total_count})")
            lines.append(f"  失败项目: {', '.join(failed)}")
        lines.append("=" * 50)
        return "\n".join(lines)


def get_project_root() -> Path:
    """获取项目根目录"""
    return Path(__file__).parent.parent


def check_python_version() -> Tuple[bool, str]:
    """检查 Python 版本 >= 3.9"""
    version = sys.version_info
    if version.major == 3 and version.minor >= 9:
        return True, f"Python {version.major}.{version.minor}.{version.micro}"
    return False, f"Python {version.major}.{version.minor}.{version.micro} (需要 >= 3.9)"


def check_package(package_name: str, import_name: str) -> Tuple[bool, str]:
    """检查单个包是否已安装"""
    try:
        importlib.import_module(import_name)
        return True, f"{package_name} 已安装"
    except ImportError:
        return False, f"{package_name} 未安装"


def check_required_packages() -> Tuple[bool, str]:
    """检查所有必需依赖包"""
    results = []
    for package_name, import_name in REQUIRED_PACKAGES:
        passed, detail = check_package(package_name, import_name)
        results.append((passed, f"{package_name}: {detail}"))

    all_passed = all(r[0] for r in results)
    details = "; ".join(r[1] for r in results)
    return all_passed, details


def check_optional_packages() -> Tuple[bool, str]:
    """检查所有可选依赖包"""
    results = []
    installed = []
    missing = []
    for package_name, import_name in OPTIONAL_PACKAGES:
        passed, _ = check_package(package_name, import_name)
        if passed:
            installed.append(package_name)
        else:
            missing.append(package_name)

    if installed and not missing:
        return True, f"已安装: {', '.join(installed)}"
    elif installed and missing:
        return True, f"已安装: {', '.join(installed)}; 缺失(可选): {', '.join(missing)}"
    else:
        return False, f"缺失(可选): {', '.join(missing)}"


def check_rules_directory(project_root: Path) -> Tuple[bool, str]:
    """检查 rules/ 目录和规则文件是否存在"""
    rules_dir = project_root / "rules"
    if not rules_dir.exists():
        return False, "rules/ 目录不存在"

    rule_file = rules_dir / "single_disease_qc_rules.json"
    if not rule_file.exists():
        return False, "rules/single_disease_qc_rules.json 不存在"

    schema_file = rules_dir / "schema.json"
    if not schema_file.exists():
        return False, "rules/schema.json 不存在"

    return True, f"rules/ 目录、{rule_file.name}、{schema_file.name} 均存在"


def check_data_directory(project_root: Path) -> Tuple[bool, str]:
    """检查 data/ 目录是否存在且可写"""
    data_dir = project_root / "data"
    if not data_dir.exists():
        return False, "data/ 目录不存在"

    # 检查目录是否可写（尝试创建测试文件）
    test_file = data_dir / ".write_test"
    try:
        test_file.touch()
        test_file.unlink()
        return True, "data/ 目录存在且可写"
    except (OSError, PermissionError):
        return False, "data/ 目录存在但不可写"


def check_rules_json_valid(project_root: Path) -> Tuple[bool, str]:
    """尝试加载规则库验证 JSON 格式正确"""
    rule_file = project_root / "rules" / "single_disease_qc_rules.json"
    try:
        with open(rule_file, "r", encoding="utf-8") as f:
            rules_data = json.load(f)

        # 检查基本结构
        if not isinstance(rules_data, dict):
            return False, "规则库根节点应为 dict"

        if "diseases" not in rules_data:
            return False, "规则库缺少 'diseases' 字段"

        diseases = rules_data["diseases"]
        if not isinstance(diseases, list):
            return False, "'diseases' 应为列表"

        disease_count = len(diseases)
        constraint_count = sum(len(d.get("constraints", [])) for d in diseases)

        return True, f"规则库格式正确: {disease_count} 个病种, {constraint_count} 条约束"

    except json.JSONDecodeError as e:
        return False, f"JSON 格式错误: {e}"
    except Exception as e:
        return False, f"加载失败: {e}"


def check_rules_loadable(project_root: Path) -> Tuple[bool, str]:
    """尝试使用 RuleLoader 加载规则库"""
    try:
        sys.path.insert(0, str(project_root / "src"))
        from core.rule_parser import RuleLoader

        rule_file = project_root / "rules" / "single_disease_qc_rules.json"
        loader = RuleLoader(str(rule_file))
        constraints = loader.get_all_constraints()

        if constraints:
            return True, f"RuleLoader 加载成功: {len(constraints)} 条约束"
        else:
            return False, "RuleLoader 加载成功但未找到约束"

    except Exception as e:
        return False, f"RuleLoader 加载失败: {e}"
    finally:
        if str(project_root / "src") in sys.path:
            sys.path.remove(str(project_root / "src"))


def check_sample_data(project_root: Path) -> Tuple[bool, str]:
    """检查示例数据文件是否存在"""
    samples_dir = project_root / "data" / "samples"
    if not samples_dir.exists():
        return False, "data/samples/ 目录不存在"

    required_files = [
        "patient_orders.json",
        "patient_diagnoses.json",
        "patient_lab_results.json",
    ]

    missing = []
    for fname in required_files:
        if not (samples_dir / fname).exists():
            missing.append(fname)

    if missing:
        return False, f"缺失示例数据文件: {', '.join(missing)}"

    return True, f"所有示例数据文件存在"


def check_sample_data_valid(project_root: Path) -> Tuple[bool, str]:
    """验证示例数据 JSON 格式正确"""
    samples_dir = project_root / "data" / "samples"

    for fname in ["patient_orders.json", "patient_diagnoses.json", "patient_lab_results.json"]:
        filepath = samples_dir / fname
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            # 数据格式为 {"patients": [...]} 或 [{"patient_id": ...}, ...]
            if isinstance(data, dict):
                if "patients" not in data:
                    return False, f"{fname}: 缺少 'patients' 字段"
                if not isinstance(data["patients"], list):
                    return False, f"{fname}: 'patients' 应为列表"
            elif isinstance(data, list):
                pass  # 也接受直接是列表的格式
            else:
                return False, f"{fname}: 根节点应为 dict 或 list"
        except json.JSONDecodeError as e:
            return False, f"{fname}: JSON 格式错误 - {e}"
        except Exception as e:
            return False, f"{fname}: 读取失败 - {e}"

    return True, "所有示例数据 JSON 格式正确"


def run_self_test(project_root: Path) -> Tuple[bool, str]:
    """运行自测：用示例数据验证一次完整流程"""
    try:
        sys.path.insert(0, str(project_root / "src"))
        from core.solver import Solver
        from core.rule_parser import RuleLoader
        from core.variables import (
            create_order_from_dict,
            create_diagnosis_from_dict,
            create_patient_state_from_lab
        )

        rule_file = project_root / "rules" / "single_disease_qc_rules.json"
        loader = RuleLoader(str(rule_file))
        solver = Solver(str(rule_file))

        # 测试单条医嘱验证
        orders_file = project_root / "data" / "samples" / "patient_orders.json"
        diagnoses_file = project_root / "data" / "samples" / "patient_diagnoses.json"
        lab_results_file = project_root / "data" / "samples" / "patient_lab_results.json"

        with open(orders_file, "r", encoding="utf-8") as f:
            orders_data = json.load(f)
        with open(diagnoses_file, "r", encoding="utf-8") as f:
            diagnoses_data = json.load(f)
        with open(lab_results_file, "r", encoding="utf-8") as f:
            lab_results_data = json.load(f)

        # 处理 {"patients": [...]} 或直接是 [...]
        def get_patients(data):
            if isinstance(data, dict) and "patients" in data:
                return data["patients"]
            return data

        orders_patients = get_patients(orders_data)
        diagnoses_patients = get_patients(diagnoses_data)
        lab_patients = get_patients(lab_results_data)

        # 获取第一个患者进行测试
        if not orders_patients:
            return False, "示例数据为空"

        patient = orders_patients[0]
        patient_id = patient["patient_id"]
        raw_orders = patient["orders"]

        # 转换为 OrderVar 对象
        orders = [create_order_from_dict(o) for o in raw_orders]

        # 查找对应诊断
        diagnosis_info = next(
            (d for d in diagnoses_patients if d["patient_id"] == patient_id), None
        )
        raw_diagnoses = diagnosis_info["diagnoses"] if diagnosis_info else []
        diagnoses = [create_diagnosis_from_dict(d) for d in raw_diagnoses]

        # 查找对应检验结果（list格式需转换为dict格式）
        lab_info = next(
            (l for l in lab_patients if l["patient_id"] == patient_id), None
        )
        raw_lab_results = lab_info["lab_results"] if lab_info else []

        # 将 list 格式转换为 dict 格式（与 batch_verify CLI 相同逻辑）
        lab_dict = {}
        for lab in raw_lab_results:
            lab_dict[lab["lab_test_name"]] = {
                "value": lab["value"],
                "unit": lab.get("unit")
            }

        # 创建 PatientStateVar 字典
        patient_state = {}
        for lab_name, lab_value_dict in lab_dict.items():
            patient_state[lab_name] = create_patient_state_from_lab(
                lab_name,
                lab_value_dict.get("value"),
                lab_value_dict.get("unit")
            )

        # 执行验证
        violations = solver.verify_order(
            patient_state=patient_state,
            orders=orders,
            diagnoses=diagnoses
        )

        return True, f"自测通过: 患者 {patient_id} 验证完成, 发现 {len(violations)} 条违规"

    except Exception as e:
        return False, f"自测失败: {e}"
    finally:
        if str(project_root / "src") in sys.path:
            sys.path.remove(str(project_root / "src"))


def main():
    """执行所有检查并输出报告"""
    print()
    print("🔍 正在检查系统配置...")
    print()

    project_root = get_project_root()
    os.chdir(project_root)

    result = CheckResult()

    # 1. 检查 Python 版本
    passed, detail = check_python_version()
    result.add("Python 版本 (>= 3.9)", passed, detail)

    # 2. 检查必需依赖包
    passed, detail = check_required_packages()
    result.add("必需依赖包", passed, detail)

    # 3. 检查可选依赖包
    passed, detail = check_optional_packages()
    result.add("可选依赖包", passed, detail)

    # 4. 检查 rules/ 目录和规则文件
    passed, detail = check_rules_directory(project_root)
    result.add("规则文件存在性", passed, detail)

    # 5. 检查 data/ 目录
    passed, detail = check_data_directory(project_root)
    result.add("数据目录", passed, detail)

    # 6. 验证规则库 JSON 格式
    passed, detail = check_rules_json_valid(project_root)
    result.add("规则库 JSON 格式", passed, detail)

    # 7. 验证规则库可加载
    passed, detail = check_rules_loadable(project_root)
    result.add("规则库可加载性", passed, detail)

    # 8. 检查示例数据文件
    passed, detail = check_sample_data(project_root)
    result.add("示例数据文件", passed, detail)

    # 9. 验证示例数据格式
    passed, detail = check_sample_data_valid(project_root)
    result.add("示例数据格式", passed, detail)

    # 10. 运行自测
    passed, detail = run_self_test(project_root)
    result.add("完整流程自测", passed, detail)

    # 输出报告
    print(result.summary())

    # 返回退出码
    return 0 if result.all_passed() else 1


if __name__ == "__main__":
    sys.exit(main())
