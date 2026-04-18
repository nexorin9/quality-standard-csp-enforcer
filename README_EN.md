# Quality Standard CSP Real-Time Enforcement Engine

Models prohibited clauses in single-disease quality management assessment standards as CSP (Constraint Satisfaction Problem) constraints, returning violation checks in real-time during prescription order entry, and outputting ledger-style violation lists for rectification by medical affairs and quality control departments.

## Project Background and Pain Points

Single-disease quality management is an important quality control measure promoted by the National Health Commission, but the prohibited clauses in assessment standards (such as contraindicated medications, dosage limits, and lab value conflicts) are scattered across various documents, making them difficult for clinicians to memorize, and lacking effective pre-interception methods for the IT department.

This project models quality control rules as CSP constraints, embedded in the physician workstation workflow, intercepting violations in real-time before prescription submission, shifting from "post-hoc inspection" to "prevention beforehand."

## Core Features

- **Pure Rule Engine**: No LLM hallucination risk, constraint logic fully controllable and explainable
- **Real-Time Interception**: Immediate verification results before prescription submission
- **Ledger-Style Output**: Violation lists conforming to hospital ledger conventions, facilitating rectification traceability
- **Multi-Platform Support**: CLI batch verification + Flask Web real-time verification + API integration
- **Dynamic Rule Library**: Hot-reload rules without service restart
- **Audit Trail**: Complete record of each verification request with statistical analysis support
- **Webhook Alerts**: Automatic POST alerts for critical violations (severity=critical) with retry support

## Technical Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      CLI / Web                          │
├─────────────────────────────────────────────────────────┤
│  src/cli/          │  src/web/                         │
│  - verify-order    │  - Flask API                       │
│  - batch-verify   │  - Jinja2 Templates                │
│  - rule-management│                                    │
├─────────────────────────────────────────────────────────┤
│  src/core/                                             │
│  - solver.py      CSP Solver (python-constraint)        │
│  - variables.py   CSP Variable Class Definitions         │
│  - constraints.py Constraint Type Implementations      │
│  - rule_parser.py Rule Loading and Parsing             │
│  - ledger_formatter.py Ledger Formatted Output         │
├─────────────────────────────────────────────────────────┤
│  rules/single_disease_qc_rules.json                    │
│  Rule Library (Single-Disease QC Prohibited Clauses)   │
└─────────────────────────────────────────────────────────┘
```

## Directory Structure

```
quality-standard-csp-enforcer/
├── README.md              # This file
├── .gitignore             # Git ignore configuration
├── requirements.txt       # Python dependencies
├── buymeacoffee.png       # Donation image
├── rules/                 # Rule library
│   ├── single_disease_qc_rules.json  # Single-disease QC rules
│   └── schema.json        # Rule JSON Schema
├── src/                   # Source code
│   ├── __init__.py
│   ├── main.py            # Main entry point
│   ├── core/              # Core modules
│   │   ├── __init__.py
│   │   ├── variables.py   # CSP variable classes
│   │   ├── constraints.py # Constraint types
│   │   ├── solver.py      # CSP solver
│   │   ├── rule_parser.py # Rule parser
│   │   ├── ledger_formatter.py # Ledger formatter
│   │   ├── webhook.py     # Webhook alert notifications
│   │   └── stats.py       # Audit logs and statistics
│   ├── cli/               # CLI commands
│   │   ├── __init__.py
│   │   ├── __main__.py
│   │   ├── verify_order.py
│   │   ├── batch_verify.py
│   │   └── rule_management.py
│   └── web/               # Web service
│       ├── __init__.py
│       ├── app.py         # Flask application
│       ├── static/        # Static files
│       │   ├── style.css
│       │   └── app.js
│       └── templates/      # Jinja2 templates
│           ├── base.html
│           ├── verify_form.html
│           ├── batch_verify.html
│           ├── ledger_detail.html
│           ├── rule_list.html
│           └── ledger_table_partial.html
├── data/                  # Data directory
│   └── samples/           # Sample data
│       ├── patient_orders.json
│       ├── patient_diagnoses.json
│       └── patient_lab_results.json
├── templates/             # Template directory (for CLI export)
│   └── ledger_template.html
└── tests/                 # Tests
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

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Install as CLI Tool (Optional)

After installation, you can use the `qsce` command directly:

```bash
pip install -e .
# or
python setup.py install
```

### Installation Verification

After installing or cloning the project, you can run the system self-check script to verify the configuration:

```bash
python -m tools.verify_installation
```

Self-check items include:

| Check Item | Description |
|------------|-------------|
| Python Version | >= 3.9 |
| Required Dependencies | python-constraint, click, flask, pandas, jsonschema, reportlab, python-dotenv |
| Optional Dependencies | flask-socketio, python-socketio, eventlet, fhir.resources |
| Rule File Existence | rules/single_disease_qc_rules.json, rules/schema.json |
| Data Directory | data/ directory exists and is writable |
| Rule Library JSON Format | Format is correct and contains valid constraints |
| Rule Library Loadability | RuleLoader can load normally |
| Sample Data Files | patient_orders.json, patient_diagnoses.json, patient_lab_results.json |
| Sample Data Format | JSON format is correct |
| Full Process Self-Test | Verify a complete flow with sample data |

All checks passing will output `✅ All checks passed (10/10)`.

## Complete CLI Usage

### Main Command Help

```bash
qsce --help
# Output:
# Usage: qsce [OPTIONS] COMMAND [ARGS]...
#   Quality Standard CSP Enforcement Engine
#   Used to verify if prescription orders violate single-disease quality management standards.
# Options:
#   --version  Show the version and exit.
#   --help     Show this message and exit.
# Commands:
#   batch-verify     Batch verify patient records for QC constraint violations
#   rule-management  Rule library management command group
#   serve            Start QC Standard CSP Enforcement Engine Web service
#   verify-order     Verify a single prescription order for QC constraint violations
```

### verify-order: Verify Single Prescription Order

Verify if a single prescription order violates quality control constraints, outputting a ledger-style violation list.

```bash
qsce verify-order --help
```

**Required Parameters:**

| Parameter | Short | Description | Example |
|-----------|-------|-------------|---------|
| --patient-id | -p | Patient ID | P001 |
| --diagnosis-code | -d | Diagnosis code | I21.000, STEMI |
| --drug-name | - | Drug name | Warfarin, Clopidogrel |
| --dosage | -dos | Dosage value | 75 |
| --unit | -u | Dosage unit | mg, mg/kg |
| --route | -r | Administration route | Oral, IV push |

**Common Options:**

| Parameter | Description |
|-----------|-------------|
| -f, --format [table\|json\|csv] | Output format (default: table) |
| -o, --output FILE | Output to file |
| --export-pdf FILE | Export as PDF |
| --rules-file FILE | Specify rule library file |
| --load-context | Load patient context from sample data |
| --egfr FLOAT | Patient eGFR value (kidney function) |
| --potassium FLOAT | Patient potassium value (electrolyte) |
| --webhook-url URL | Alert webhook address |
| -if, --input-format [json\|fhir] | Input format (default: json) |
| --fhir-file FILE | FHIR format prescription file |

**Examples:**

```bash
# Basic usage (table output)
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral

# Specify eGFR value (trigger kidney function related constraints)
qsce verify-order -p P002 -d E11.900 --drug-name Metformin --dosage 500 --unit mg --route Oral --egfr 25

# Specify potassium value (trigger electrolyte related constraints)
qsce verify-order -p P003 -d I50.900 --drug-name Digoxin --dosage 0.25 --unit mg --route Oral --potassium 3.0

# JSON format output
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral -f json

# Save to file
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral -o result.txt

# Export as PDF
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral --export-pdf ledger.pdf

# Load patient diagnosis and lab results from sample data
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral --load-context

# Use FHIR format input
qsce verify-order -p P001 -d I21.000 --input-format fhir --fhir-file medication_request.json

# Specify custom rule library file
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral --rules-file rules/custom_rules.json

# Trigger webhook alert
qsce verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral --webhook-url https://webhook.example.com/alarm
```

### batch-verify: Batch Verify Patient Records

Batch verify patient records, outputting summary ledgers and statistical summaries.

```bash
qsce batch-verify --help
```

**Required Parameters:**

| Parameter | Short | Description | Example |
|-----------|-------|-------------|---------|
| --data-file | -f | Patient records JSON file path | data/patients.json |

**Common Options:**

| Parameter | Description |
|-----------|-------------|
| -o, --output-dir DIR | Save each patient's ledger to a separate file |
| --summary-only | Output only statistical summary |
| -d, --filter-disease CODE | Verify only specified disease |
| -fmt, --format [table\|json\|csv] | Output format (default: table) |
| -p, --page-size N | Paginate display with N records per page |
| --rules-file FILE | Specify rule library file |
| --webhook-url URL | Alert webhook address |

**Examples:**

```bash
# Basic usage
qsce batch-verify -f data/samples/patient_orders.json

# Show only statistical summary
qsce batch-verify -f data/samples/patient_orders.json --summary-only

# Output to directory (separate file per patient)
qsce batch-verify -f data/samples/patient_orders.json -o output/

# Verify only STEMI disease
qsce batch-verify -f data/samples/patient_orders.json --filter-disease STEMI

# JSON format output
qsce batch-verify -f data/samples/patient_orders.json -fmt json

# Paginated display (5 records per page)
qsce batch-verify -f data/samples/patient_orders.json -p 5

# Trigger webhook alert
qsce batch-verify -f data/samples/patient_orders.json --webhook-url https://webhook.example.com/alarm
```

### serve: Start Web Service

Start Flask Web server, providing real-time prescription verification API and web interface.

```bash
qsce serve --help
```

**Options:**

| Parameter | Default | Description |
|-----------|---------|-------------|
| --host | 127.0.0.1 | Server listen address |
| --port | 5000 | Server listen port |
| --debug | False | Enable debug mode |

**Examples:**

```bash
# Default start (127.0.0.1:5000)
qsce serve

# Listen on all addresses
qsce serve --host 0.0.0.0

# Use port 8080
qsce serve --port 8080

# Enable debug mode
qsce serve --debug

# Combined usage
qsce serve --host 0.0.0.0 --port 8080 --debug
```

**Web Service Access:**

- Prescription verification form: http://localhost:5000/
- Batch verification: http://localhost:5000/batch
- Rule library management: http://localhost:5000/rules
- Health check: http://localhost:5000/health
- API documentation: http://localhost:5000/api (see next section)

### rule-management: Rule Library Management

Rule library management command group, containing 7 subcommands.

```bash
qsce rule-management --help
```

#### rule-list: List All Rules

```bash
# List all rules
qsce rule-management rule-list

# List rules for specified disease
qsce rule-management rule-list -d I21.000

# Specify custom rule library file
qsce rule-management rule-list --rules-file rules/custom_rules.json
```

#### rule-add: Add New Rule

```bash
# Add from JSON file
qsce rule-management rule-add -d I21.000 -n "ST-Elevation Myocardial Infarction" -f new_constraint.json

# Add from standard input
cat new_constraint.json | qsce rule-management rule-add -d I21.000 -n "ST-Elevation Myocardial Infarction" --stdin

# Preview mode (no save)
qsce rule-management rule-add -d I21.000 -n "ST-Elevation Myocardial Infarction" -f new_constraint.json --dry-run
```

#### rule-add-interactive: Interactive Rule Addition

```bash
qsce rule-management rule-add-interactive
# Interactive input: disease code, disease name, constraint ID, constraint type, severity, description...
# Supports medication_contraindication, dosage_limit, lab_value_conflict, time_window four types
```

#### rule-validate: Validate Rule Format

```bash
# Validate default rule library
qsce rule-management rule-validate

# Validate with detailed output
qsce rule-management rule-validate -v

# Validate specified file
qsce rule-management rule-validate -f rules/custom_rules.json
```

#### rule-stats: Display Statistics

```bash
# Table format output
qsce rule-management rule-stats

# JSON format output
qsce rule-management rule-stats -f json
```

#### rule-export: Export Rules

```bash
qsce rule-management rule-export -o exported_rules.json
```

#### rule-inspect: Rule Health Check

```bash
# Check default rule library
qsce rule-management rule-inspect

# JSON format output
qsce rule-management rule-inspect -f json

# Show only error-level issues
qsce rule-management rule-inspect -s error

# Show only warning-level issues
qsce rule-management rule-inspect -s warning
```

## API Usage

### Verify Single Prescription Order

```bash
curl -X POST http://localhost:5000/api/verify-order \
  -H "Content-Type: application/json" \
  -d '{
    "patient_id": "P001",
    "diagnosis_code": "I21.000",
    "diagnosis_name": "ST-Elevation Myocardial Infarction (STEMI)",
    "orders": [
      {"drug_name": "Warfarin", "dosage": 3, "unit": "mg", "route": "Oral"}
    ]
  }'
```

### Batch Verification

```bash
curl -X POST http://localhost:5000/api/batch-verify \
  -H "Content-Type: application/json" \
  -d '{
    "patients": [
      {"patient_id": "P001", "diagnosis_code": "I21.000", "orders": [{"drug_name": "Warfarin", "dosage": 3, "unit": "mg", "route": "Oral"}]},
      {"patient_id": "P002", "diagnosis_code": "E11.900", "orders": [{"drug_name": "Metformin", "dosage": 500, "unit": "mg", "route": "Oral"}]}
    ]
  }'
```

### Query Rule List

```bash
# Get all rules
curl http://localhost:5000/api/rules

# Filter by disease
curl "http://localhost:5000/api/rules?disease_code=I21.000"

# Get specific rule details
curl http://localhost:5000/api/rules/STEMI-001
```

### Hot-Reload Rules

```bash
curl -X POST http://localhost:5000/api/rules/reload
```

### Webhook Alerts (severity=critical)

When critical violations are detected, automatically send a POST request to the configured Webhook URL.

```json
{
  "alert_type": "quality_violation_critical",
  "timestamp": "2026-04-18 15:30:00",
  "patient_id": "P001",
  "disease_code": "I21.000",
  "disease_name": "ST-Elevation Myocardial Infarction (STEMI)",
  "user_ip": "192.168.1.100",
  "department": "Cardiology",
  "critical_violations_count": 2,
  "violations": [
    {
      "constraint_id": "STEMI-001",
      "severity": "critical",
      "description": "Thrombolytic drugs prohibited during acute STEMI",
      "violated_items": ["Warfarin", "Dual antiplatelet"]
    }
  ],
  "message": "2 critical violations detected, requiring immediate attention"
}
```

## Rule Description

The rule library is located at `rules/single_disease_qc_rules.json`, supporting the following constraint types:

| Constraint Type | Description | Example |
|----------------|-------------|---------|
| medication_contraindication | Medication contraindication | eGFR<30 prohibits nephrotoxic drugs |
| dosage_limit | Dosage limit | Maximum single morphine dose |
| lab_value_conflict | Lab value conflict | Potassium>5.5 prohibits digitalis |

## Configuration

Two configuration methods are supported:

### Method 1: .env File (Recommended)

Copy `.env.example` to `.env` and fill in actual values:

```bash
# Basic Configuration
LOG_LEVEL=INFO

# Flask Web Service Configuration
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
FLASK_DEBUG=false

# Data Directory Configuration
RULE_FILE_PATH=rules/single_disease_qc_rules.json
DATA_DIR=data

# Webhook Alert Configuration
WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
WEBHOOK_RETRY=3

# Cache Configuration
CACHE_TTL=300
```

### Method 2: Environment Variables

| Environment Variable | Description | Default |
|---------------------|-------------|---------|
| LOG_LEVEL | Log level (DEBUG/INFO/WARNING/ERROR/CRITICAL) | INFO |
| FLASK_HOST | Web service listen address | 127.0.0.1 |
| FLASK_PORT | Web service listen port | 5000 |
| FLASK_DEBUG | Enable debug mode (true/false) | false |
| RULE_FILE_PATH | Rule library file path (absolute or relative to project root) | rules/single_disease_qc_rules.json |
| DATA_DIR | Data directory (for audit logs etc.) | data |
| WEBHOOK_URL | Alert webhook address (auto-POST on critical violations) | - |
| WEBHOOK_RETRY | Webhook retry count | 3 |
| CACHE_TTL | Batch verification cache TTL (seconds) | 300 |

### Configuration Priority

CLI arguments > Environment variables/.env > Code defaults

## Webhook Alerts

When critical violations (severity=critical) are detected, automatically send a POST request to the configured Webhook URL.

### Configuration Methods

**Method 1: Environment Variable**
```bash
export WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
```

**Method 2: CLI Argument**
```bash
# Single verification
python -m src.cli verify-order -p P001 -d I21.000 --drug-name Warfarin --dosage 3 --unit mg --route Oral --webhook-url https://your-webhook-endpoint.com/alarm

# Batch verification
python -m src.cli batch-verify -f data/patients.json --webhook-url https://your-webhook-endpoint.com/alarm
```

### Alert Format

```json
{
  "alert_type": "quality_violation_critical",
  "timestamp": "2026-04-18 15:30:00",
  "patient_id": "P001",
  "disease_code": "I21.000",
  "disease_name": "ST-Elevation Myocardial Infarction (STEMI)",
  "user_ip": "192.168.1.100",
  "department": "Cardiology",
  "critical_violations_count": 2,
  "violations": [
    {
      "constraint_id": "STEMI-001",
      "severity": "critical",
      "description": "Thrombolytic drugs prohibited during acute STEMI",
      "violated_items": ["Warfarin", "Dual antiplatelet"]
    }
  ],
  "message": "2 critical violations detected, requiring immediate attention"
}
```

### Retry Mechanism

If webhook delivery fails, it automatically retries up to 3 times with a 1-second interval.

## Supported Diseases

Currently supported single-disease quality control:

- STEMI/NSTEMI (Acute ST-elevation/non-ST-elevation myocardial infarction)
- Perioperative antimicrobial management
- Diabetes (Metformin prohibited when eGFR<30)
- Acute appendicitis (conservative treatment for perforation)
- Heart failure (volume management)
- Acute cerebral infarction (thrombolysis time window)
- Community-acquired pneumonia
- Acute kidney injury (nephrotoxic drug contraindications)
- Cesarean section (oxytocin dosage limit)

## Docker Deployment

Docker containerized deployment is supported for quick startup and horizontal scaling.

### Prerequisites

- Docker Engine >= 20.10
- Docker Compose >= 2.0 (or docker-compose)

### Quick Start

```bash
# Build image and start service
docker-compose up -d

# View service status
docker-compose ps

# View logs
docker-compose logs -f csp-enforcer
```

### Access Services

- Web interface: http://localhost:5000
- API endpoint: http://localhost:5000/api
- Health check: http://localhost:5000/health

### Using Mock HIS Data (Optional)

```bash
# Start complete environment with Mock HIS data service
docker-compose --profile mock up -d
```

### Configuration

Configure via environment variables or `.env` file:

| Environment Variable | Description | Default |
|---------------------|-------------|---------|
| FLASK_PORT | Web service port | 5000 |
| WEBHOOK_URL | Alert webhook address | - |
| DATA_DIR | Data directory | /app/data |
| LOG_LEVEL | Log level | INFO |

Create `.env` file example:

```bash
FLASK_PORT=5000
WEBHOOK_URL=https://your-webhook-endpoint.com/alarm
```

### Data Persistence

Audit logs and data files are stored in Docker volume `csp-enforcer-data`, and will not be lost even after container deletion.

```bash
# View volumes
docker volume ls | grep csp-enforcer

# Backup data
docker run --rm -v csp-enforcer-data:/data -v $(pwd):/backup alpine tar czf /backup/csp-data-backup.tar.gz /data
```

### Stop Services

```bash
# Stop services (keep data)
docker-compose down

# Stop services and delete data volumes
docker-compose down -v
```

### Manual Build

```bash
# Build image
docker build -t csp-enforcer:latest .

# Run container
docker run -d -p 5000:5000 \
  -e FLASK_HOST=0.0.0.0 \
  -e FLASK_PORT=5000 \
  -v $(pwd)/rules:/app/rules:ro \
  csp-enforcer:latest
```

## FAQ

**Q: How to extend the rule library?**
A: Refer to the `rules/schema.json` format, add new disease rules in `rules/single_disease_qc_rules.json`, then validate the format using `python -m src.cli rule-management rule-validate`.

**Q: How to integrate with HIS systems?**
A: Integrate via Flask API, pass JSON format prescription data. FHIR format support is under development.

**Q: How are critical violations notified?**
A: Configure `WEBHOOK_URL` environment variable; critical violations (severity=critical) will automatically POST alert JSON to the specified URL.

**Q: What if Docker build fails?**
A: Ensure Docker version >= 20.10 and check if there is sufficient disk space. If you encounter network issues, configure domestic mirror sources.

## License

MIT License
