# Pharmacy Prescription Mutual Exclusion Knowledge Graph Detection Engine

Models drug-contraindication relationships as an executable knowledge graph to detect whether new prescriptions reach contraindication nodes in real-time, **intercepting before the fact** rather than after, using a pure rule engine with no LLM in the main path.

## Core Features

- **Knowledge Graph Modeling**: Drug-diagnosis/drug-drug/drug-test mutual exclusion relationships implemented via NetworkX
- **Real-time Detection**: Detect contraindication nodes before prescription submission
- **Three Types of Mutual Exclusion Detection**:
  - Diagnosis × Drug exclusion (e.g., certain antibiotics prohibited during pregnancy)
  - Drug × Drug exclusion (e.g., two drugs interact to produce toxicity)
  - Drug × Test indicator exclusion (e.g., a drug affects the accuracy of liver function test results)
- **CLI Colorful Reports**: Beautiful terminal output based on the Rich library
- **HTML Visual Remediation Checklist**: Printable web report

## Quick Start

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Detect Prescription Conflicts

```bash
python -m src --input data/sample_orders.json --rules data/drug_contraindication_rules.json
```

### Generate HTML Report

```bash
python -m src --input data/sample_orders.json --rules data/drug_contraindication_rules.json --output-format html --output report.html
```

## Project Structure

```
pharmacy-mutual-exclusion-graph/
├── data/                          # Sample data
│   ├── drug_contraindication_rules.json  # Mutual exclusion rules
│   └── sample_orders.json          # Simulated prescription data
├── src/                           # Source code
│   ├── knowledge_graph.py         # Knowledge graph construction
│   ├── detection_engine.py        # Mutual exclusion detection engine
│   ├── data_adapter.py            # Data adapter layer
│   ├── cli_reporter.py            # CLI colorful report
│   └── html_exporter.py           # HTML report export
├── templates/                     # HTML templates
├── requirements.txt
└── README.md
```

## Data Format

### Mutual Exclusion Rule Example (`drug_contraindication_rules.json`)

```json
{
  "drug_diagnosis": [
    {"drug": "华法林", "diagnosis_code": "I80.2", "diagnosis_name": "下肢深静脉血栓", "severity": "critical", "description": "抗凝治疗期间深静脉血栓禁用"}
  ],
  "drug_drug": [
    {"drug1": "华法林", "drug2": "阿司匹林", "severity": "critical", "description": "联用增加出血风险"}
  ],
  "drug_test": [
    {"drug": "甲氨蝶呤", "test_code": "ALT", "test_name": "谷丙转氨酶", "severity": "warning", "description": "该药可导致ALT假性升高"}
  ]
}
```

### Prescription Data Example (`sample_orders.json`)

```json
{
  "orders": [
    {
      "order_id": "ORD20240101001",
      "patient_id": "P001",
      "drug": "华法林",
      "diagnosis_codes": ["I80.2"],
      "timestamp": "2024-01-01T08:00:00"
    }
  ]
}
```

## Configuration

Detection thresholds and exclusion rules can be configured via `config/default_config.json`.

## CLI Usage Details

### Subcommand Overview

This project provides 4 subcommands: `detect`, `stats`, `export`, `graph`.

### detect — Detect Prescription Conflicts

```bash
# Use default data (sample_orders.json + drug_contraindication_rules.json)
python -m src detect

# Specify prescription data and rules file
python -m src detect --input data/sample_orders.json --rules data/drug_contraindication_rules.json

# Output JSON format
python -m src detect --format json

# Save to file
python -m src detect --format json --output conflicts.json

# Show remediation suggestions
python -m src detect --show-guide

# Use configuration file
python -m src detect --config config/default_config.json

# Quiet mode (output results only)
python -m src --quiet detect

# Verbose mode
python -m src --verbose detect
```

### stats — Display Conflict Statistics

```bash
# Basic statistics
python -m src stats

# By department
python -m src stats --by-department

# By drug
python -m src stats --by-drug

# Specify data source
python -m src stats --input data/sample_orders.json --rules data/drug_contraindication_rules.json
```

### export — Export Reports

```bash
# Export HTML report
python -m src export --format html --output report.html

# Export JSON report
python -m src export --format json --output report.json

# Export CSV report
python -m src export --format csv --output report.csv

# Specify data source
python -m src export --input data/sample_orders.json --rules data/drug_contraindication_rules.json --format html --output report.html
```

### graph — Graph Statistics

```bash
# Basic statistics
python -m src graph

# Detailed information
python -m src graph --detail

# Specify rules file
python -m src graph --rules data/drug_contraindication_rules.json
```

## Input Data Format

### Prescription Data (JSON)

```json
{
  "orders": [
    {
      "order_id": "ORD20240101001",
      "patient_id": "P001",
      "patient_name": "张三",
      "drug": "华法林",
      "drug_code": "N001",
      "diagnosis_codes": ["I80.2", "I10"],
      "diagnosis_names": ["下肢深静脉血栓", "高血压"],
      "department": "心内科",
      "doctor": "李医生",
      "timestamp": "2024-01-01T08:00:00"
    }
  ]
}
```

**Field Description**:
| Field | Type | Required | Description |
|------|------|----------|-------------|
| order_id | string | Yes | Prescription unique identifier |
| patient_id | string | Yes | Patient ID |
| drug | string | Yes | Drug name |
| diagnosis_codes | array | No | Diagnosis code list (ICD-10) |
| department | string | No | Prescribing department |
| doctor | string | No | Prescribing doctor |

### Prescription Data (CSV)

CSV format is supported, requiring columns: `order_id,patient_id,patient_name,drug,drug_code,department,doctor,timestamp`

### Mutual Exclusion Rules (JSON)

```json
{
  "drug_diagnosis": [
    {"drug": "华法林", "diagnosis_code": "I80.2", "diagnosis_name": "下肢深静脉血栓", "severity": "critical", "description": "抗凝治疗期间深静脉血栓禁用"}
  ],
  "drug_drug": [
    {"drug1": "华法林", "drug2": "阿司匹林", "severity": "critical", "description": "联用增加出血风险"}
  ],
  "drug_test": [
    {"drug": "甲氨蝶呤", "test_code": "ALT", "test_name": "谷丙转氨酶", "severity": "warning", "description": "该药可导致ALT假性升高"}
  ]
}
```

**Conflict Type Description**:
- `drug_diagnosis`: Drug × Diagnosis exclusion (e.g., drug prohibited during pregnancy)
- `drug_drug`: Drug × Drug exclusion (e.g., drug-drug interaction)
- `drug_test`: Drug × Test indicator exclusion (e.g., affecting test accuracy)

**Severity Levels**: critical > high > medium > low

## Configuration

Configure via `config/default_config.json`:

```json
{
  "detection": {
    "severity_threshold": "medium",  // Minimum reported severity
    "enable_drug_diagnosis": true,   // Enable drug-diagnosis exclusion detection
    "enable_drug_drug": true,        // Enable drug-drug exclusion detection
    "enable_drug_test": true,       // Enable drug-test exclusion detection
    "allow_whitelist_bypass": false  // Allow whitelist bypass
  },
  "output": {
    "default_format": "table",       // Default output format
    "include_remediation": true,      // Include remediation suggestions
    "max_conflicts_per_order": 10,   // Max reported conflicts per prescription
    "sort_by": "severity"            // Sort method
  },
  "thresholds": {
    "high_conflict_min": 1,           // HIGH level threshold
    "critical_conflict_min": 1,       // CRITICAL level threshold
    "max_conflicts_per_run": 10000   // Max conflicts per run
  }
}
```

## Output Report Format

### JSON Output

```json
{
  "summary": {
    "total_conflicts": 36,
    "orders_with_conflicts": 36,
    "by_type": {"drug_diagnosis": 18, "drug_drug": 12, "drug_test": 6},
    "by_severity": {"CRITICAL": 1, "HIGH": 26, "MEDIUM": 9},
    "by_department": {"心内科": 5, "呼吸科": 7}
  },
  "conflicts": [
    {
      "order_id": "ORD20240101001",
      "patient_id": "P001",
      "drug_name": "华法林",
      "conflict_type": "drug_drug",
      "conflicting_code": "阿司匹林",
      "severity": "critical",
      "description": "联用增加出血风险"
    }
  ]
}
```

### HTML Report

Generates printable HTML reports containing:
- Conflict summary table (by type, severity, department)
- Conflict detail list
- Remediation suggestions

## FAQ

### Q: How to handle "unrecognized argument" errors?

Make sure to use `python -m src` instead of `python src/__main__.py`.

### Q: How to specify non-default data files?

Use `--input` and `--rules` parameters:
```bash
python -m src detect --input your_orders.json --rules your_rules.json
```

### Q: How to batch process multiple files?

Use `--batch` parameter (supported after Task 39):
```bash
python -m src --batch /path/to/orders/
```

### Q: How to export reports in different formats?

```bash
# HTML (printable)
python -m src export --format html --output report.html

# JSON (for program processing)
python -m src export --format json --output report.json

# CSV (for data analysis)
python -m src export --format csv --output report.csv
```

### Q: How to view graph statistics?

```bash
python -m src graph
python -m src graph --detail  # Detailed information
```

### Q: How to ignore conflicts for certain departments/doctors?

Set in the configuration file's `exclusion_rules`:
```json
{
  "exclusion_rules": {
    "exclude_departments": ["急诊科"],
    "exclude_drugs": [],
    "exclude_doctors": []
  }
}
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
