# DRG分组辅助核查工具

基于规则引擎与病案数据的DRG分组辅助核查工具，帮助医保办和病案室快速发现DRG分组异常，输出差异说明与申诉建议，符合国内医院实务习惯。

## 功能特性

- **DRG分组核查**：基于规则引擎对病案首页数据进行DRG分组校验
- **差异分析**：智能分析主诊/附诊组合差异、手术操作影响、时间线异常
- **申诉辅助**：生成符合国内医保申诉习惯的材料草稿
- **多格式支持**：支持CSV、Excel、JSON格式的病案数据导入
- **CLI工具**：命令行批量处理病案数据，支持大文件分片和进度显示
- **Web API**：提供FastAPI接口，支持HTTP请求，具备认证和限流功能
- **HTML报告**：生成可视化的分组报告，支持差异高亮显示
- **数据导出**：支持CSV、Excel、JSON、HTML、Word多种格式导出
- **数据脱敏**：内置患者信息脱敏功能，保障数据隐私安全

## 安装指南

### 环境要求

- Python 3.9+
- Windows / Linux / macOS

### 安装步骤

1. **克隆项目**
   ```bash
   git clone <repository-url>
   cd drg-grouping-helper
   ```

2. **创建虚拟环境（推荐）**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Linux/macOS
   source venv/bin/activate
   ```

3. **安装依赖**
   ```bash
   pip install -r requirements.txt
   ```

4. **配置环境（可选）**
   ```bash
   # 复制环境变量示例文件
   cp .env.example .env
   # 根据实际情况修改 .env 中的配置
   ```

## 快速开始

### 1. 准备数据文件

将您的病案数据放入 `data/` 目录，支持以下格式：
- CSV 文件（默认编码：UTF-8-BOM）
- Excel 文件（.xlsx / .xls）
- JSON 文件

参考 `data/sample_medical_records.csv` 的格式准备数据。

### 2. 配置DRG规则

编辑 `config.yaml` 中的 `drg.rules_file` 和 `drg.groups_file`，指定您的DRG规则文件路径。

### 3. 运行CLI命令

```bash
# 单条病案分组查询
python -m src.cli single --input data/sample_medical_records.csv --record-id 1

# 批量处理
python -m src.cli batch --input data/sample_medical_records.csv --output output/

# 差异分析
python -m src.cli diff --input data/sample_medical_records.csv --record-id 1

# 生成申诉材料
python -m src.cli appeal --input data/sample_medical_records.csv --record-id 1
```

### 4. 启动Web API服务

```bash
# 启动服务（默认端口8000）
python -m src.api

# 指定端口启动
python -m src.api --port 8080
```

## Docker 部署

### 环境要求

- Docker 20.10+
- Docker Compose 2.0+

### 快速启动

1. **使用 Docker Compose 启动（推荐）**

   ```bash
   # 在项目根目录下执行
   docker-compose up -d

   # 查看服务状态
   docker-compose ps

   # 查看日志
   docker-compose logs -f drg-api
   ```

2. **手动构建镜像**

   ```bash
   # 构建镜像
   docker build -t drg-grouping-helper:latest .

   # 运行容器
   docker run -d \
     --name drg-api \
     -p 8000:8000 \
     -v $(pwd)/data:/app/data \
     -v $(pwd)/logs:/app/logs \
     drg-grouping-helper:latest
   ```

### 访问服务

- **API 服务**：http://localhost:8000
- **API 文档（Swagger UI）**：http://localhost:8000/docs
- **API 文档（ReDoc）**：http://localhost:8000/redoc

### 配置说明

Docker 部署时可通过环境变量覆盖默认配置：

| 环境变量 | 默认值 | 说明 |
|----------|--------|------|
| `API_HOST` | 0.0.0.0 | API 监听地址 |
| `API_PORT` | 8000 | API 监听端口 |
| `LOG_LEVEL` | INFO | 日志级别 |
| `API_AUTH_ENABLED` | false | 是否启用 API Key 认证 |
| `RATE_LIMIT_PER_MINUTE` | 100 | 每分钟请求限流 |

### 数据持久化

建议将宿主机的数据目录挂载到容器内：

```yaml
volumes:
  - ./data:/app/data       # 病案数据目录
  - ./logs:/app/logs       # 日志输出目录
```

### 健康检查

服务默认开启健康检查：

```bash
# 检查容器健康状态
docker inspect --format='{{.State.Health.Status}}' drg-grouping-helper-api

# 手动检查服务可用性
curl http://localhost:8000/health
```

### 停止服务

```bash
# 停止并移除容器
docker-compose down

# 停止并移除容器、数据卷
docker-compose down -v
```

### 常见问题

**Q: 容器内无法访问宿主机的数据文件？**

A: 确保使用绝对路径挂载数据卷，并检查文件权限：
```bash
chmod -R 755 ./data
```

**Q: 容器启动后立即退出？**

A: 检查日志定位问题：
```bash
docker-compose logs drg-api
```

**Q: 如何进入容器内部调试？**

A: 使用 `docker exec` 命令：
```bash
docker exec -it drg-grouping-helper-api /bin/bash
```

## CLI 使用详解

### 主命令

```bash
drg-helper [global-options] <subcommand> [subcommand-options]
```

### 全局参数

| 参数 | 说明 |
|------|------|
| `--config FILE` | 指定配置文件路径（默认：config.yaml） |
| `--log-level LEVEL` | 日志级别：DEBUG/INFO/WARNING/ERROR |

### single 子命令 - 单条病案查询

```bash
drg-helper single --input <file> --record-id <id> [options]
```

**参数说明：**

| 参数 | 必填 | 说明 |
|------|------|------|
| `--input, -i` | 是 | 输入病案数据文件路径 |
| `--record-id, -r` | 是 | 病案记录ID |
| `--output, -o` | 否 | 输出文件路径（默认输出到控制台） |
| `--format, -f` | 否 | 输出格式：json/table/csv（默认：json） |

**示例：**
```bash
# 查询并输出JSON格式
python -m src.cli single -i data/sample_medical_records.csv -r 1 -f json

# 查询并输出表格格式
python -m src.cli single -i data/sample_medical_records.csv -r 1 -f table
```

### batch 子命令 - 批量处理

```bash
drg-helper batch --input <file> --output <dir> [options]
```

**参数说明：**

| 参数 | 必填 | 说明 |
|------|------|------|
| `--input, -i` | 是 | 输入病案数据文件路径 |
| `--output, -o` | 是 | 输出目录路径 |
| `--format, -f` | 否 | 输出格式：json/csv/excel/html（默认：json） |
| `--batch-size` | 否 | 每批处理记录数（默认：100） |
| `--workers` | 否 | 并发工作线程数（默认：4） |
| `--checkpoint` | 否 | 启用断点续传功能 |

**示例：**
```bash
# 批量处理并输出HTML报告
python -m src.cli batch -i data/sample_medical_records.csv -o output/ -f html

# 使用8线程并发处理
python -m src.cli batch -i data/sample_medical_records.csv -o output/ --workers 8

# 启用断点续传
python -m src.cli batch -i data/sample_medical_records.csv -o output/ --checkpoint
```

### diff 子命令 - 差异分析

```bash
drg-helper diff --input <file> --record-id <id> [options]
```

**参数说明：**

| 参数 | 必填 | 说明 |
|------|------|------|
| `--input, -i` | 是 | 输入病案数据文件路径 |
| `--record-id, -r` | 是 | 病案记录ID |
| `--output, -o` | 否 | 输出文件路径 |
| `--format, -f` | 否 | 输出格式：json/text/markdown（默认：json） |

**示例：**
```bash
# 输出差异分析为Markdown格式
python -m src.cli diff -i data/sample_medical_records.csv -r 1 -f markdown
```

### appeal 子命令 - 生成申诉材料

```bash
drg-helper appeal --input <file> --record-id <id> [options]
```

**参数说明：**

| 参数 | 必填 | 说明 |
|------|------|------|
| `--input, -i` | 是 | 输入病案数据文件路径 |
| `--record-id, -r` | 是 | 病案记录ID |
| `--output, -o` | 否 | 输出文件路径（支持.docx/.txt/.json） |
| `--template` | 否 | 申诉材料模板文件路径 |

**示例：**
```bash
# 生成Word格式申诉材料
python -m src.cli appeal -i data/sample_medical_records.csv -r 1 -o output/appeal_1.docx

# 生成文本格式
python -m src.cli appeal -i data/sample_medical_records.csv -r 1 -f text
```

## API 调用详解

### 启动服务

```bash
# 默认配置启动（0.0.0.0:8000）
python -m src.api

# 自定义配置
python -m src.api --host 127.0.0.1 --port 8080 --workers 2
```

### 接口列表

#### 健康检查

```
GET /health
```

**响应示例：**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### 单条病案分组

```
POST /drg/classify
Content-Type: application/json
X-API-Key: <your-api-key>  # 如果配置了API Key认证
```

**请求体：**
```json
{
  "patient_id": "MR001",
  "admission_date": "2024-01-01",
  "discharge_date": "2024-01-10",
  "diagnoses": [
    {
      "code": "J18.900",
      "name": "肺炎",
      "type": "primary",
      "is_primary": true
    },
    {
      "code": "E11.900",
      "name": "2型糖尿病",
      "type": "secondary",
      "is_primary": false
    }
  ],
  "operations": [
    {
      "code": "33.5101",
      "name": "支气管镜检查",
      "date": "2024-01-03"
    }
  ]
}
```

**响应示例：**
```json
{
  "record_id": "MR001",
  "drg_code": "ES1",
  "drg_name": "呼吸系统感染/炎症，伴合并症",
  "mdc_code": "E",
  "alternative_groups": [
    {
      "code": "KS2",
      "name": "内分泌疾病，伴严重合并症",
      "reason": "次要诊断糖尿病对分组有影响"
    }
  ],
  "confidence": 0.85
}
```

#### 批量分组

```
POST /drg/batch-classify
Content-Type: application/json
```

**请求体：**
```json
{
  "file_path": "data/sample_medical_records.csv",
  "format": "csv",
  "options": {
    "batch_size": 100,
    "output_format": "json"
  }
}
```

**响应示例：**
```json
{
  "task_id": "batch_20240115_103000",
  "status": "completed",
  "total_records": 100,
  "success_count": 98,
  "failed_count": 2,
  "output_file": "output/batch_results.json"
}
```

#### 差异分析

```
POST /drg/diff
Content-Type: application/json
```

**请求体：**
```json
{
  "record_id": "MR001",
  "expected_drg": "ES1",
  "actual_drg": "KS2"
}
```

**响应示例：**
```json
{
  "record_id": "MR001",
  "diagnosis_diff": {
    "primary": "主诊断正确：J18.900（肺炎）",
    "secondary": "次要诊断影响分组：E11.900（糖尿病）导致分组向内分泌方向偏移"
  },
  "operation_diff": {
    "analyzed": true,
    "impact": "手术操作对当前分组无显著影响"
  },
  "timeline_diff": {
    "has_issue": false,
    "details": "时间线正常"
  },
  "explanation": "该病案主诊断为肺炎，应入呼吸系统组。但因合并糖尿病（E11.900），根据DRG规则，可能被分入内分泌组。建议核实主诊断与次诊顺序。"
}
```

#### 生成申诉草稿

```
POST /drg/appeal
Content-Type: application/json
```

**请求体：**
```json
{
  "record_id": "MR001",
  "expected_drg": "ES1",
  "actual_drg": "KS2",
  "reason": "主诊断选择正确，分组依据充分"
}
```

**响应示例：**
```json
{
  "record_id": "MR001",
  "appeal_material": {
    "title": "DRG分组异议申诉书",
    "patient_info": "病案号：MR001",
    "original_drg": "KS2（内分泌疾病，伴合并症）",
    "expected_drg": "ES1（呼吸系统感染/炎症，伴合并症）",
    "appeal_reasons": [
      "1. 主诊断J18.900（肺炎）为患者本次住院主要原因",
      "2. 次要诊断E11.900（2型糖尿病）为既往史，不应影响本次主要分组",
      "3. 手术操作33.5101（支气管镜检查）与主诊断相关"
    ],
    "supporting_materials": [
      "病案首页复印件",
      "医嘱单复印件",
      "手术记录复印件"
    ]
  },
  "generated_at": "2024-01-15T10:30:00Z"
}
```

### API 认证与限流

#### API Key 认证

在 `config.yaml` 中配置 `api.api_key`：
```yaml
api:
  api_key: "your-secret-api-key"
```

请求时在Header中添加：
```
X-API-Key: your-secret-api-key
```

#### 请求限流

在 `config.yaml` 中启用限流：
```yaml
api:
  rate_limit:
    enabled: true
    requests_per_minute: 60
```

## 项目结构

```
drg-grouping-helper/
├── data/                       # 示例数据目录
│   ├── sample_medical_records.csv   # 脱敏病案示例
│   ├── sample_drg_rules.yaml        # DRG规则示例
│   └── sample_drg_groups.yaml       # DRG分组定义示例
├── src/                        # 源代码目录
│   ├── __init__.py
│   ├── models.py               # 数据模型定义
│   ├── rules_engine.py         # DRG规则引擎
│   ├── data_parser.py          # 数据解析器
│   ├── diff_analyzer.py        # 差异分析器
│   ├── batch_processor.py      # 批量处理器
│   ├── cli.py                  # 命令行工具
│   ├── api.py                  # Web API服务
│   ├── auth.py                 # 认证与限流
│   ├── report_generator.py     # HTML报告生成
│   └── logger.py               # 日志系统
├── tests/                      # 测试目录
│   ├── test_models.py
│   ├── test_rules_engine.py
│   ├── test_data_parser.py
│   └── test_diff_analyzer.py
├── templates/                  # 申诉材料模板（可选）
├── config.yaml                 # 主配置文件
├── .env.example               # 环境变量示例
├── .gitignore                  # Git忽略配置
├── requirements.txt            # Python依赖
└── README.md                   # 项目文档
```

## 配置说明

所有配置项均在 `config.yaml` 中定义，主要配置段说明如下：

### DRG规则配置

```yaml
drg:
  rules_file: "data/sample_drg_rules.yaml"   # 规则文件路径
  groups_file: "data/sample_drg_groups.yaml" # 分组定义文件路径
  enable_cache: true                          # 是否启用缓存
  cache_ttl: 3600                             # 缓存过期时间（秒）
```

### 数据字段映射

```yaml
data_field_mapping:
  patient:
    patient_id: ["patient_id", "patientid", "病案号"]  # 支持的字段名列表
    gender: ["gender", "sex", "性别"]
  diagnosis:
    code: ["diagnosis_code", "icd10", "诊断编码"]
    is_primary: ["is_primary", "primary", "主诊"]
```

### API配置

```yaml
api:
  host: "0.0.0.0"
  port: 8000
  workers: 4
  api_key: ""              # API Key，留空则不启用认证
  rate_limit:
    enabled: false
    requests_per_minute: 60
```

### 申诉材料配置

```yaml
appeal:
  template_dir: "templates"
  default_reasons:         # 默认申诉理由
    - "主诊断选择正确，分组依据充分"
  auto_generate: false
```

### 脱敏配置

```yaml
desensitization:
  enabled: false            # 是否启用脱敏
  rules:
    name: true              # 姓名脱敏：保留姓氏
    id_card: true           # 身份证脱敏：保留前3后4
    phone: true             # 手机号脱敏：保留前3后4
    address: true           # 地址脱敏：保留省市区
```

## 常见问题

### Q: DRG分组结果是否100%准确？

**A:** 本工具基于规则引擎进行辅助核查，最终分组结果需由医保办或病案室人工确认。工具仅提供参考意见，不替代专业判断。建议将工具作为初筛和异常检测手段，对疑似问题病案进行人工复核。

### Q: 支持哪些DRG版本？

**A:** 工具支持配置不同地区的DRG分组规则，通过修改 `config.yaml` 中的规则文件路径，可适配：
- 国家医保局发布的CHS-DRG分组方案
- 各省市地区DRG版本
- 特定医院的本地化规则

### Q: 如何处理数据格式不标准的问题？

**A:** 工具支持字段映射配置，可在 `config.yaml` 的 `data_field_mapping` 段定义多种可能的字段名，程序会自动匹配。例如：
```yaml
diagnosis:
  code: ["diagnosis_code", "icd10", "诊断编码", "zdcode"]
```

### Q: 批量处理大文件时内存不足怎么办？

**A:** 批量处理默认启用分片功能，建议：
1. 使用 `--batch-size` 参数调小每批处理量
2. 使用 `--workers` 参数增加并发数
3. 确保有足够的磁盘空间用于临时文件

### Q: API服务的并发能力有限制吗？

**A:** 默认配置下：
- 单进程模式：约100并发请求
- 多进程模式（`workers > 1`）：约 `workers × 100` 并发
- 如需更高并发，建议使用反向代理（Nginx）和多实例部署

### Q: 申诉材料格式不符合医院要求怎么办？

**A:** 申诉材料支持自定义模板：
1. 在 `templates/` 目录创建模板文件
2. 使用 Jinja2 语法编写模板变量
3. 运行 `appeal` 命令时通过 `--template` 参数指定

### Q: 如何获取API Key？

**A:** 在 `config.yaml` 的 `api.api_key` 字段中设置您自己的密钥，建议使用至少32位的随机字符串。

### Q: 工具是否支持数据脱敏？

**A:** 是的，在 `config.yaml` 中启用 `desensitization.enabled` 即可自动对导入的病案数据进行脱敏处理，确保测试/演示数据不泄露真实患者隐私。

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
