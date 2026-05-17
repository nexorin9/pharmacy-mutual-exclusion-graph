# 数据格式说明

## 医嘱数据 (sample_orders.json)

### JSON 结构
```json
{
  "orders": [
    {
      "order_id": "ORD20240100",
      "patient_id": "P10000",
      "patient_name": "患者001",
      "department": "心内科",
      "doctor": "陈医生",
      "drug_code": "H02AB",
      "drug_name": "地塞米松",
      "diagnosis_codes": ["E11"],
      "diagnosis_names": ["糖尿病"],
      "test_codes": [],
      "test_names": [],
      "other_drugs": [],
      "order_time": "2026-05-11 01:16:57"
    }
  ]
}
```

### 字段说明
| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| order_id | string | 是 | 医嘱唯一编号 |
| patient_id | string | 是 | 患者ID |
| patient_name | string | 是 | 患者姓名 |
| department | string | 是 | 开方科室 |
| doctor | string | 是 | 开方医生 |
| drug_code | string | 是 | 药品编码（ATC编码） |
| drug_name | string | 是 | 药品名称 |
| diagnosis_codes | array | 否 | 诊断编码列表（ICD-10） |
| diagnosis_names | array | 否 | 诊断名称列表 |
| test_codes | array | 否 | 检验指标编码列表 |
| test_names | array | 否 | 检验指标名称列表 |
| other_drugs | array | 否 | 同时使用的其他药品，格式："编码:名称" |
| order_time | string | 是 | 医嘱开立时间（ISO格式） |

### CSV 格式
也支持 CSV 格式加载，字段名对应如下：
- order_id, patient_id, patient_name, department, doctor
- drug_code, drug_name
- diagnosis_codes（分号分隔或JSON数组格式）
- test_codes（分号分隔或JSON数组格式）
- other_drugs（分号分隔或JSON数组格式）
- order_time

## 互斥规则 (drug_contraindication_rules.json)

### JSON 结构
```json
{
  "metadata": {
    "version": "1.0",
    "description": "药品互斥规则库"
  },
  "drug_diagnosis_conflicts": [...],
  "drug_drug_conflicts": [...],
  "drug_test_conflicts": [...]
}
```

### 规则类型

#### 药品-诊断互斥 (drug_diagnosis_conflicts)
| 字段 | 类型 | 说明 |
|------|------|------|
| drug_code | string | 药品编码 |
| drug_name | string | 药品名称 |
| diagnosis_code | string | 禁忌诊断编码（ICD-10） |
| diagnosis_name | string | 禁忌诊断名称 |
| severity | string | 严重程度：high/medium/low/critical |
| description | string | 冲突描述 |

#### 药品-药品互斥 (drug_drug_conflicts)
| 字段 | 类型 | 说明 |
|------|------|------|
| drug1_code | string | 药品1编码 |
| drug1_name | string | 药品1名称 |
| drug2_code | string | 药品2编码 |
| drug2_name | string | 药品2名称 |
| severity | string | 严重程度 |
| description | string | 冲突描述 |
| interaction_type | string | 相互作用类型：药代动力学/药效动力学 |

#### 药品-检验指标互斥 (drug_test_conflicts)
| 字段 | 类型 | 说明 |
|------|------|------|
| drug_code | string | 药品编码 |
| drug_name | string | 药品名称 |
| test_code | string | 禁忌检验指标编码 |
| test_name | string | 禁忌检验指标名称 |
| severity | string | 严重程度 |
| description | string | 冲突描述 |

## 严重程度等级
- **critical**: 致命，必须阻止
- **high**: 高危，需要审查
- **medium**: 中危，建议关注
- **low**: 低危，提示信息

## 数据验证
- 药品编码采用 ATC 分类编码
- 诊断编码采用 ICD-10 编码
- 时间格式：YYYY-MM-DD HH:MM:SS