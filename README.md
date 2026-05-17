# 药房处方互斥知识图谱检测引擎

将药品-禁忌证关系建模为可执行知识图谱，实时检测新开医嘱是否触达禁忌节点，**事前拦截**而非事后拦截，纯规则引擎无 LLM 主路径。

## 核心特性

- **知识图谱建模**：基于 NetworkX 实现药品-诊断/药品-药品/药品-检验指标三类互斥关系
- **实时检测**：医嘱提交前即可检测是否触达禁忌节点
- **三类互斥检测**：
  - 诊断 × 药品互斥（如：妊娠期禁用某抗菌药物）
  - 药品 × 药品互斥（如：两药相互作用产生毒性）
  - 药品 × 检验指标互斥（如：某药影响肝功能指标检测准确性）
- **CLI 彩色报告**：基于 Rich 库的美观终端输出
- **HTML 可视化整改清单**：可直接打印的网页报告

## 快速开始

### 安装依赖

```bash
pip install -r requirements.txt
```

### 检测医嘱冲突

```bash
python -m src --input data/sample_orders.json --rules data/drug_contraindication_rules.json
```

### 生成 HTML 报告

```bash
python -m src --input data/sample_orders.json --rules data/drug_contraindication_rules.json --output-format html --output report.html
```

## 项目结构

```
pharmacy-mutual-exclusion-graph/
├── data/                          # 示例数据
│   ├── drug_contraindication_rules.json  # 互斥规则
│   └── sample_orders.json          # 模拟医嘱数据
├── src/                           # 源代码
│   ├── knowledge_graph.py         # 知识图谱构建
│   ├── detection_engine.py        # 互斥检测引擎
│   ├── data_adapter.py            # 数据适配层
│   ├── cli_reporter.py            # CLI 彩色报告
│   └── html_exporter.py           # HTML 报告导出
├── templates/                     # HTML 模板
├── requirements.txt
└── README.md
```

## 数据格式

### 互斥规则示例 (`drug_contraindication_rules.json`)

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

### 医嘱数据示例 (`sample_orders.json`)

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

## 配置说明

支持通过 `config/default_config.json` 配置检测阈值和排除规则。

## CLI 用法详解

### 子命令概览

本项目提供 4 个子命令：`detect`、`stats`、`export`、`graph`。

### detect — 检测医嘱冲突

```bash
# 使用默认数据（sample_orders.json + drug_contraindication_rules.json）
python -m src detect

# 指定医嘱数据和规则文件
python -m src detect --input data/sample_orders.json --rules data/drug_contraindication_rules.json

# 输出 JSON 格式
python -m src detect --format json

# 保存到文件
python -m src detect --format json --output conflicts.json

# 显示整改建议
python -m src detect --show-guide

# 使用配置文件
python -m src detect --config config/default_config.json

# 静默模式（只输出结果）
python -m src --quiet detect

# 详细输出模式
python -m src --verbose detect
```

### stats — 显示冲突统计

```bash
# 基本统计
python -m src stats

# 按科室统计
python -m src stats --by-department

# 按药品统计
python -m src stats --by-drug

# 指定数据源
python -m src stats --input data/sample_orders.json --rules data/drug_contraindication_rules.json
```

### export — 导出报告

```bash
# 导出 HTML 报告
python -m src export --format html --output report.html

# 导出 JSON 报告
python -m src export --format json --output report.json

# 导出 CSV 报告
python -m src export --format csv --output report.csv

# 指定数据源
python -m src export --input data/sample_orders.json --rules data/drug_contraindication_rules.json --format html --output report.html
```

### graph — 图谱统计信息

```bash
# 基本统计
python -m src graph

# 详细信息
python -m src graph --detail

# 指定规则文件
python -m src graph --rules data/drug_contraindication_rules.json
```

## 输入数据格式

### 医嘱数据 (JSON)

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

**字段说明**：
| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| order_id | string | 是 | 医嘱唯一标识 |
| patient_id | string | 是 | 患者ID |
| drug | string | 是 | 药品名称 |
| diagnosis_codes | array | 否 | 诊断编码列表（ICD-10） |
| department | string | 否 | 开具科室 |
| doctor | string | 否 | 开具医生 |

### 医嘱数据 (CSV)

支持 CSV 格式，需包含以下列：`order_id,patient_id,patient_name,drug,drug_code,department,doctor,timestamp`

### 互斥规则 (JSON)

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

**冲突类型说明**：
- `drug_diagnosis`：药品 × 诊断互斥（如妊娠期禁用某药）
- `drug_drug`：药品 × 药品互斥（如两药相互作用）
- `drug_test`：药品 × 检验指标互斥（如影响检测准确性）

**严重程度等级**：critical（严重）> high（高）> medium（中）> low（低）

## 配置说明

通过 `config/default_config.json` 配置文件：

```json
{
  "detection": {
    "severity_threshold": "medium",  // 最低报告严重程度
    "enable_drug_diagnosis": true,   // 是否检测药品-诊断互斥
    "enable_drug_drug": true,        // 是否检测药品-药品互斥
    "enable_drug_test": true,       // 是否检测药品-检验互斥
    "allow_whitelist_bypass": false  // 是否允许白名单绕过
  },
  "output": {
    "default_format": "table",       // 默认输出格式
    "include_remediation": true,      // 是否包含整改建议
    "max_conflicts_per_order": 10,   // 每条医嘱最大报告冲突数
    "sort_by": "severity"            // 排序方式
  },
  "thresholds": {
    "high_conflict_min": 1,           // HIGH 级别阈值
    "critical_conflict_min": 1,       // CRITICAL 级别阈值
    "max_conflicts_per_run": 10000   // 单次最大冲突数
  }
}
```

## 输出报告格式

### JSON 输出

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

### HTML 报告

生成可打印的 HTML 报告，包含：
- 冲突汇总表（按类型、严重程度、科室）
- 冲突详情列表
- 整改建议

## 常见问题 FAQ

### Q: 如何处理「无法识别的参数」错误？

确保使用 `python -m src` 而非 `python src/__main__.py`。

### Q: 如何指定非默认数据文件？

使用 `--input` 和 `--rules` 参数：
```bash
python -m src detect --input your_orders.json --rules your_rules.json
```

### Q: 如何批量处理多个文件？

使用 `--batch` 参数（Task 39 实现后支持）：
```bash
python -m src --batch /path/to/orders/
```

### Q: 如何导出不同格式的报告？

```bash
# HTML（可打印）
python -m src export --format html --output report.html

# JSON（便于程序处理）
python -m src export --format json --output report.json

# CSV（便于数据分析）
python -m src export --format csv --output report.csv
```

### Q: 如何查看图谱统计信息？

```bash
python -m src graph
python -m src graph --detail  # 详细信息
```

### Q: 如何忽略某些科室/医生的冲突？

在配置文件的 `exclusion_rules` 中设置：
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