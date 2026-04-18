# 质控标准CSP实时拦截引擎

单病种质量管理考核标准中的禁止类条款建模为CSP（约束满足问题）约束，在医嘱开立时实时返回是否违反约束，输出Ledger式违规清单供医务科和质控科整改。

## 项目背景与痛点

单病种质量管理是国家卫健委推行的重要质控手段，但考核标准中的禁止类条款（如禁忌用药、剂量上限、检验值冲突）散落在各类文档中，临床医生难以记忆，信息科也缺乏有效的事前拦截手段。

本项目将质控规则建模为CSP约束，嵌入医生工作站流程，在医嘱提交前实时拦截违规项，从「事后检查」变为「事前预防」。

## 核心特性

- **纯规则引擎**：无LLM幻觉风险，约束逻辑完全可控可解释
- **实时拦截**：医嘱提交前即时返回验证结果
- **Ledger式输出**：符合医院台账习惯的违规清单，便于整改追溯
- **多端支持**：CLI批量验证 + Flask Web实时验证 + API集成
- **动态规则库**：热重载规则，无须重启服务
- **审计追溯**：完整记录每次验证请求，支持统计分析
- **Webhook告警**：严重违规（severity=critical）自动POST告警通知，支持重试

## 技术架构

```
┌─────────────────────────────────────────────────────────┐
│                      CLI / Web                          │
├─────────────────────────────────────────────────────────┤
│  src/cli/          │  src/web/                         │
│  - verify-order    │  - Flask API                       │
│  - batch-verify   │  - Jinja2 Templates                 │
│  - rule-management│                                    │
├─────────────────────────────────────────────────────────┤
│  src/core/                                             │
│  - solver.py      CSP求解器（python-constraint）         │
│  - variables.py   CSP变量类定义                         │
│  - constraints.py 约束类型实现                          │
│  - rule_parser.py 规则加载与解析                        │
│  - ledger_formatter.py Ledger格式化输出                 │
├─────────────────────────────────────────────────────────┤
│  rules/single_disease_qc_rules.json                    │
│  规则库（单病种质控禁止条款）                            │
└─────────────────────────────────────────────────────────┘
```

## 目录结构

```
quality-standard-csp-enforcer/
├── README.md              # 本文件
├── .gitignore             # Git忽略配置
├── requirements.txt       # Python依赖
├── buymeacoffee.png       # 打赏图片
├── rules/                 # 规则库
│   ├── single_disease_qc_rules.json  # 单病种质控规则
│   └── schema.json        # 规则JSON Schema
├── src/                   # 源代码
│   ├── __init__.py
│   ├── main.py            # 主入口
│   ├── core/              # 核心模块
│   │   ├── __init__.py
│   │   ├── variables.py   # CSP变量类
│   │   ├── constraints.py # 约束类型
│   │   ├── solver.py      # CSP求解器
│   │   ├── rule_parser.py # 规则解析器
│   │   ├── ledger_formatter.py # Ledger格式化
│   │   ├── webhook.py     # Webhook告警通知
│   │   └── stats.py       # 审计日志与统计
│   ├── cli/               # CLI命令
│   │   ├── __init__.py
│   │   ├── __main__.py
│   │   ├── verify_order.py
│   │   ├── batch_verify.py
│   │   └── rule_management.py
│   └── web/               # Web服务
│       ├── __init__.py
│       ├── app.py         # Flask应用
│       ├── static/        # 静态文件
│       │   ├── style.css
│       │   └── app.js
│       └── templates/      # Jinja2模板
│           ├── base.html
│           ├── verify_form.html
│           ├── batch_verify.html
│           ├── ledger_detail.html
│           ├── rule_list.html
│           └── ledger_table_partial.html
├── data/                  # 数据目录
│   └── samples/           # 示例数据
│       ├── patient_orders.json
│       ├── patient_diagnoses.json
│       └── patient_lab_results.json
├── templates/             # 模板目录（CLI导出用）
│   └── ledger_template.html
└── tests/                 # 测试
    ├── __init__.py
    ├── conftest.py
    ├── test_variables.py
    ├── test_constraints.py
    ├── test_solver.py
    ├── test_rule_parser.py
    ├── test_ledger_formatter.py
    ├── test_webhook.py
    ├── test_cli_verify_order.py
    ├── test_cli_batch_verify.py
    ├── test_web_api.py
    └── test_rule_sanity.py
```

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 安装为命令行工具（可选）

安装后可直接使用 `qsce` 命令：

```bash
pip install -e .
# 或
python setup.py install
```

### 安装验证

安装或克隆项目后，可运行系统自检脚本验证配置是否正确：

```bash
python -m tools.verify_installation
```

自检项目包括：

| 检查项 | 说明 |
|--------|------|
| Python 版本 | >= 3.9 |
| 必需依赖包 | python-constraint, click, flask, pandas, jsonschema, reportlab, python-dotenv |
| 可选依赖包 | flask-socketio, python-socketio, eventlet, fhir.resources |
| 规则文件存在性 | rules/single_disease_qc_rules.json, rules/schema.json |
| 数据目录 | data/ 目录存在且可写 |
| 规则库 JSON 格式 | 格式正确且包含有效约束 |
| 规则库可加载性 | RuleLoader 可正常加载 |
| 示例数据文件 | patient_orders.json, patient_diagnoses.json, patient_lab_results.json |
| 示例数据格式 | JSON 格式正确 |
| 完整流程自测 | 用示例数据验证一次完整流程 |

所有检查通过后会输出 `✅ 所有检查通过 (10/10)`。

## CLI完整用法

### 主命令帮助

```bash
qsce --help
# 输出：
# Usage: qsce [OPTIONS] COMMAND [ARGS]...
#   质控标准CSP拦截引擎（Quality Standard CSP Enforcer）
#   用于验证医嘱是否违反单病种质量管理考核标准。
# Options:
#   --version  Show the version and exit.
#   --help     Show this message and exit.
# Commands:
#   batch-verify     批量验证患者记录是否违反质控约束
#   rule-management  规则库管理命令组
#   serve            启动质控标准CSP拦截引擎Web服务
#   verify-order     验证单条医嘱是否违反质控约束
```

### verify-order：验证单条医嘱

验证单条医嘱是否违反质控约束，输出Ledger式违规清单。

```bash
qsce verify-order --help
```

**必填参数：**

| 参数 | 短选项 | 说明 | 示例 |
|------|--------|------|------|
| --patient-id | -p | 患者ID | P001 |
| --diagnosis-code | -d | 诊断编码 | I21.000、STEMI |
| --drug-name | - | 药品名称 | 华法林、氯吡格雷 |
| --dosage | -dos | 剂量数值 | 75 |
| --unit | -u | 剂量单位 | mg、mg/kg |
| --route | -r | 给药途径 | 口服、静脉推注 |

**常用选项：**

| 参数 | 说明 |
|------|------|
| -f, --format [table\|json\|csv] | 输出格式（默认table） |
| -o, --output FILE | 输出到文件 |
| --export-pdf FILE | 导出为PDF |
| --rules-file FILE | 指定规则库文件 |
| --load-context | 从样本数据加载患者上下文 |
| --egfr FLOAT | 患者eGFR值（肾功能） |
| --potassium FLOAT | 患者血钾值（电解质） |
| --webhook-url URL | 告警Webhook地址 |
| -if, --input-format [json\|fhir] | 输入格式（默认json） |
| --fhir-file FILE | FHIR格式医嘱文件 |

**示例：**

```bash
# 基本用法（表格输出）
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服

# 指定eGFR值（触发肾功能相关约束）
qsce verify-order -p P002 -d E11.900 --drug-name 二甲双胍 --dosage 500 --unit mg --route 口服 --egfr 25

# 指定血钾值（触发电解质相关约束）
qsce verify-order -p P003 -d I50.900 --drug-name 地高辛 --dosage 0.25 --unit mg --route 口服 --potassium 3.0

# JSON格式输出
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 -f json

# 保存到文件
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 -o result.txt

# 导出为PDF
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 --export-pdf ledger.pdf

# 从样本数据加载患者诊断和检验结果
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 --load-context

# 使用FHIR格式输入
qsce verify-order -p P001 -d I21.000 --input-format fhir --fhir-file medication_request.json

# 指定规则库文件
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 --rules-file rules/custom_rules.json

# 触发Webhook告警
qsce verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 --webhook-url https://webhook.example.com/alarm
```

### batch-verify：批量验证患者记录

批量验证患者记录，输出汇总Ledger和统计摘要。

```bash
qsce batch-verify --help
```

**必填参数：**

| 参数 | 短选项 | 说明 | 示例 |
|------|--------|------|------|
| --data-file | -f | 患者记录JSON文件路径 | data/patients.json |

**常用选项：**

| 参数 | 说明 |
|------|------|
| -o, --output-dir DIR | 每个患者Ledger保存到单独文件 |
| --summary-only | 只输出统计摘要 |
| -d, --filter-disease CODE | 只验证指定病种 |
| -fmt, --format [table\|json\|csv] | 输出格式（默认table） |
| -p, --page-size N | 分页显示每页记录数 |
| --rules-file FILE | 指定规则库文件 |
| --webhook-url URL | 告警Webhook地址 |

**示例：**

```bash
# 基本用法
qsce batch-verify -f data/samples/patient_orders.json

# 只显示统计摘要
qsce batch-verify -f data/samples/patient_orders.json --summary-only

# 输出到目录（每个患者单独文件）
qsce batch-verify -f data/samples/patient_orders.json -o output/

# 只验证STEMI病种
qsce batch-verify -f data/samples/patient_orders.json --filter-disease STEMI

# JSON格式输出
qsce batch-verify -f data/samples/patient_orders.json -fmt json

# 分页显示（每页5条）
qsce batch-verify -f data/samples/patient_orders.json -p 5

# 触发Webhook告警
qsce batch-verify -f data/samples/patient_orders.json --webhook-url https://webhook.example.com/alarm
```

### serve：启动Web服务

启动Flask Web服务器，提供医嘱实时验证API和Web界面。

```bash
qsce serve --help
```

**选项：**

| 参数 | 默认值 | 说明 |
|------|--------|------|
| --host | 127.0.0.1 | 服务器监听地址 |
| --port | 5000 | 服务器监听端口 |
| --debug | False | 启用调试模式 |

**示例：**

```bash
# 默认启动（127.0.0.1:5000）
qsce serve

# 监听所有地址
qsce serve --host 0.0.0.0

# 使用8080端口
qsce serve --port 8080

# 启用调试模式
qsce serve --debug

# 组合使用
qsce serve --host 0.0.0.0 --port 8080 --debug
```

**Web服务访问：**

- 医嘱验证表单：http://localhost:5000/
- 批量验证：http://localhost:5000/batch
- 规则库管理：http://localhost:5000/rules
- 健康检查：http://localhost:5000/health
- API文档：http://localhost:5000/api（见下节）

### rule-management：规则库管理

规则库管理命令组，包含7个子命令。

```bash
qsce rule-management --help
```

#### rule-list：列出所有规则

```bash
# 列出所有规则
qsce rule-management rule-list

# 列出指定病种规则
qsce rule-management rule-list -d I21.000

# 指定规则库文件
qsce rule-management rule-list --rules-file rules/custom_rules.json
```

#### rule-add：添加新规则

```bash
# 从JSON文件添加
qsce rule-management rule-add -d I21.000 -n "ST段抬高型心肌梗死" -f new_constraint.json

# 从标准输入添加
cat new_constraint.json | qsce rule-management rule-add -d I21.000 -n "ST段抬高型心肌梗死" --stdin

# 预览模式（不保存）
qsce rule-management rule-add -d I21.000 -n "ST段抬高型心肌梗死" -f new_constraint.json --dry-run
```

#### rule-add-interactive：交互式添加规则

```bash
qsce rule-management rule-add-interactive
# 交互输入：病种编码、病种名称、约束ID、约束类型、严重程度、描述...
# 支持 medication_contraindication、dosage_limit、lab_value_conflict、time_window 四种类型
```

#### rule-validate：验证规则格式

```bash
# 验证默认规则库
qsce rule-management rule-validate

# 验证并显示详细信息
qsce rule-management rule-validate -v

# 验证指定文件
qsce rule-management rule-validate -f rules/custom_rules.json
```

#### rule-stats：显示统计信息

```bash
# 表格格式输出
qsce rule-management rule-stats

# JSON格式输出
qsce rule-management rule-stats -f json
```

#### rule-export：导出规则

```bash
qsce rule-management rule-export -o exported_rules.json
```

#### rule-inspect：规则健康检查

```bash
# 检查默认规则库
qsce rule-management rule-inspect

# JSON格式输出
qsce rule-management rule-inspect -f json

# 只显示错误级别问题
qsce rule-management rule-inspect -s error

# 只显示警告级别问题
qsce rule-management rule-inspect -s warning
```

## API调用

### 验证单条医嘱

```bash
curl -X POST http://localhost:5000/api/verify-order \
  -H "Content-Type: application/json" \
  -d '{
    "patient_id": "P001",
    "diagnosis_code": "I21.000",
    "diagnosis_name": "ST段抬高型心肌梗死（STEMI）",
    "orders": [
      {"drug_name": "华法林", "dosage": 3, "unit": "mg", "route": "口服"}
    ]
  }'
```

### 批量验证

```bash
curl -X POST http://localhost:5000/api/batch-verify \
  -H "Content-Type: application/json" \
  -d '{
    "patients": [
      {"patient_id": "P001", "diagnosis_code": "I21.000", "orders": [{"drug_name": "华法林", "dosage": 3, "unit": "mg", "route": "口服"}]},
      {"patient_id": "P002", "diagnosis_code": "E11.900", "orders": [{"drug_name": "二甲双胍", "dosage": 500, "unit": "mg", "route": "口服"}]}
    ]
  }'
```

### 查询规则列表

```bash
# 获取所有规则
curl http://localhost:5000/api/rules

# 按病种过滤
curl "http://localhost:5000/api/rules?disease_code=I21.000"

# 获取指定规则详情
curl http://localhost:5000/api/rules/STEMI-001
```

### 热重载规则

```bash
curl -X POST http://localhost:5000/api/rules/reload
```

### Webhook告警（severity=critical）

当检测到严重违规时，自动向配置的 Webhook URL 发送 POST 请求。

```json
{
  "alert_type": "quality_violation_critical",
  "timestamp": "2026-04-18 15:30:00",
  "patient_id": "P001",
  "disease_code": "I21.000",
  "disease_name": "ST段抬高型心肌梗死（STEMI）",
  "user_ip": "192.168.1.100",
  "department": "心内科",
  "critical_violations_count": 2,
  "violations": [
    {
      "constraint_id": "STEMI-001",
      "severity": "critical",
      "description": "STEMI急性期禁用溶栓药物",
      "violated_items": ["华法林", "双联抗血小板"]
    }
  ],
  "message": "检测到 2 条严重违规，需要立即处理"
}
```

## 规则说明

规则库位于 `rules/single_disease_qc_rules.json`，支持以下约束类型：

| 约束类型 | 说明 | 示例 |
|---------|------|------|
| medication_contraindication | 用药禁忌 | eGFR<30禁用肾毒性药物 |
| dosage_limit | 剂量上限 | 吗啡单次最大剂量 |
| lab_value_conflict | 检验值冲突 | 血钾>5.5禁用洋地黄 |

## 配置说明

支持两种配置方式：

### 方式1：.env 文件（推荐）

复制 `.env.example` 为 `.env` 并填入实际值：

```bash
# 基础配置
LOG_LEVEL=INFO

# Flask Web 服务配置
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
FLASK_DEBUG=false

# 数据目录配置
RULE_FILE_PATH=rules/single_disease_qc_rules.json
DATA_DIR=data

# Webhook 告警配置
WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
WEBHOOK_RETRY=3

# 缓存配置
CACHE_TTL=300
```

### 方式2：环境变量

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| LOG_LEVEL | 日志级别 (DEBUG/INFO/WARNING/ERROR/CRITICAL) | INFO |
| FLASK_HOST | Web服务监听地址 | 127.0.0.1 |
| FLASK_PORT | Web服务监听端口 | 5000 |
| FLASK_DEBUG | 启用调试模式 (true/false) | false |
| RULE_FILE_PATH | 规则库文件路径 (绝对路径或相对于项目根目录) | rules/single_disease_qc_rules.json |
| DATA_DIR | 数据目录 (用于存储审计日志等) | data |
| WEBHOOK_URL | 告警Webhook地址（严重违规时自动POST） | - |
| WEBHOOK_RETRY | Webhook重试次数 | 3 |
| CACHE_TTL | 批量验证缓存有效期（秒） | 300 |

### 配置优先级

命令行参数 > 环境变量/.env > 代码默认值

## Webhook告警

当检测到严重违规（severity=critical）时，自动向配置的 Webhook URL 发送 POST 请求。

### 配置方式

**方式1：环境变量**
```bash
export WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
```

**方式2：CLI参数**
```bash
# 单条验证
python -m src.cli verify-order -p P001 -d I21.000 --drug-name 华法林 --dosage 3 --unit mg --route 口服 --webhook-url https://your-webhook-endpoint.com/alarm

# 批量验证
python -m src.cli batch-verify -f data/patients.json --webhook-url https://your-webhook-endpoint.com/alarm
```

### 告警格式

```json
{
  "alert_type": "quality_violation_critical",
  "timestamp": "2026-04-18 15:30:00",
  "patient_id": "P001",
  "disease_code": "I21.000",
  "disease_name": "ST段抬高型心肌梗死（STEMI）",
  "user_ip": "192.168.1.100",
  "department": "心内科",
  "critical_violations_count": 2,
  "violations": [
    {
      "constraint_id": "STEMI-001",
      "severity": "critical",
      "description": "STEMI急性期禁用溶栓药物",
      "violated_items": ["华法林", "双联抗血小板"]
    }
  ],
  "message": "检测到 2 条严重违规，需要立即处理"
}
```

### 重试机制

Webhook 发送失败时会自动重试，最多 3 次，重试间隔 1 秒。

## 支持病种

当前支持以下单病种质控：

- STEMI/NSTEMI（急性ST段抬高/非抬高心肌梗死）
- 围手术期抗菌药物管理
- 糖尿病（eGFR<30禁用二甲双胍）
- 急性阑尾炎（穿孔保守治疗）
- 心力衰竭（容量管理）
- 急性脑梗死（溶栓时间窗）
- 社区获得性肺炎
- 急性肾损伤（肾毒性药物禁忌）
- 剖宫产（缩宫素剂量上限）

## Docker部署

支持通过Docker容器化部署，便于快速启动和横向扩展。

### 前置要求

- Docker Engine >= 20.10
- Docker Compose >= 2.0（或 docker-compose）

### 快速启动

```bash
# 构建镜像并启动服务
docker-compose up -d

# 查看服务状态
docker-compose ps

# 查看日志
docker-compose logs -f csp-enforcer
```

### 访问服务

- Web界面：http://localhost:5000
- API端点：http://localhost:5000/api
- 健康检查：http://localhost:5000/health

### 使用Mock HIS数据（可选）

```bash
# 启动包含Mock HIS数据服务的完整环境
docker-compose --profile mock up -d
```

### 配置说明

可通过环境变量或 `.env` 文件配置：

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| FLASK_PORT | Web服务端口 | 5000 |
| WEBHOOK_URL | 告警Webhook地址 | - |
| DATA_DIR | 数据目录 | /app/data |
| LOG_LEVEL | 日志级别 | INFO |

创建 `.env` 文件示例：

```bash
FLASK_PORT=5000
WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
```

### 数据持久化

审计日志和数据文件存储在 Docker volume `csp-enforcer-data` 中，即使容器删除也不会丢失。

```bash
# 查看数据卷
docker volume ls | grep csp-enforcer

# 备份数据
docker run --rm -v csp-enforcer-data:/data -v $(pwd):/backup alpine tar czf /backup/csp-data-backup.tar.gz /data
```

### 停止服务

```bash
# 停止服务（保留数据）
docker-compose down

# 停止服务并删除数据卷
docker-compose down -v
```

### 手动构建

```bash
# 构建镜像
docker build -t csp-enforcer:latest .

# 运行容器
docker run -d -p 5000:5000 \
  -e FLASK_HOST=0.0.0.0 \
  -e FLASK_PORT=5000 \
  -v $(pwd)/rules:/app/rules:ro \
  csp-enforcer:latest
```

## 常见问题

**Q: 规则库如何扩展？**
A: 参考 `rules/schema.json` 格式，在 `rules/single_disease_qc_rules.json` 中添加新病种规则，然后使用 `python -m src.cli rule-management rule-validate` 验证格式。

**Q: 如何对接HIS系统？**
A: 通过 Flask API 集成，传入JSON格式医嘱数据即可。FHIR格式支持正在开发中。

**Q: 严重违规如何通知？**
A: 配置 `WEBHOOK_URL` 环境变量，严重违规（severity=critical）会自动POST告警JSON到指定URL。

**Q: Docker构建失败怎么办？**
A: 确保Docker版本 >= 20.10，检查是否有足够的磁盘空间。如遇网络问题，可配置国内镜像源。

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
