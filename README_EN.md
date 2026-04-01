# DRG Grouping Assistant

A rule-engine and medical record-based DRG grouping assistant that helps medical insurance offices and medical records departments quickly identify DRG grouping anomalies, output difference explanations, and generate appeal suggestions, conforming to domestic hospital practices.

## Features

- **DRG Grouping Verification**: DRG grouping validation based on rule engine for medical record front-page data
- **Difference Analysis**: Intelligent analysis of primary/secondary diagnosis combinations, surgical procedure impacts, and timeline anomalies
- **Appeal Assistance**: Generates appeal material drafts conforming to domestic medical insurance appeal practices
- **Multi-format Support**: Supports CSV, Excel, and JSON format medical record data import
- **CLI Tool**: Command-line batch processing of medical records with large file splitting and progress display
- **Web API**: FastAPI-based interface supporting HTTP requests with authentication and rate limiting
- **HTML Reports**: Generates visualized grouping reports with difference highlighting
- **Data Export**: Supports CSV, Excel, JSON, HTML, and Word format export
- **Data Desensitization**: Built-in patient information desensitization for data privacy protection

## Installation

### Requirements

- Python 3.9+
- Windows / Linux / macOS

### Installation Steps

1. **Clone the project**
   ```bash
   git clone <repository-url>
   cd drg-grouping-helper
   ```

2. **Create a virtual environment (recommended)**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Linux/macOS
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment (optional)**
   ```bash
   # Copy environment variable example file
   cp .env.example .env
   # Modify the configuration in .env as needed
   ```

## Quick Start

### 1. Prepare data files

Place your medical record data in the `data/` directory. Supported formats:
- CSV files (default encoding: UTF-8-BOM)
- Excel files (.xlsx / .xls)
- JSON files

Refer to `data/sample_medical_records.csv` for the data format.

### 2. Configure DRG rules

Edit `drg.rules_file` and `drg.groups_file` in `config.yaml` to specify your DRG rule file paths.

### 3. Run CLI commands

```bash
# Single record grouping query
python -m src.cli single --input data/sample_medical_records.csv --record-id 1

# Batch processing
python -m src.cli batch --input data/sample_medical_records.csv --output output/

# Difference analysis
python -m src.cli diff --input data/sample_medical_records.csv --record-id 1

# Generate appeal materials
python -m src.cli appeal --input data/sample_medical_records.csv --record-id 1
```

### 4. Start Web API service

```bash
# Start service (default port 8000)
python -m src.api

# Start on specific port
python -m src.api --port 8080
```

## Docker Deployment

### Requirements

- Docker 20.10+
- Docker Compose 2.0+

### Quick Start

1. **Start with Docker Compose (recommended)**

   ```bash
   # Run in project root directory
   docker-compose up -d

   # Check service status
   docker-compose ps

   # View logs
   docker-compose logs -f drg-api
   ```

2. **Build and run manually**

   ```bash
   # Build image
   docker build -t drg-grouping-helper:latest .

   # Run container
   docker run -d \
     --name drg-api \
     -p 8000:8000 \
     -v $(pwd)/data:/app/data \
     -v $(pwd)/logs:/app/logs \
     drg-grouping-helper:latest
   ```

### Accessing Services

- **API Service**: http://localhost:8000
- **API Documentation (Swagger UI)**: http://localhost:8000/docs
- **API Documentation (ReDoc)**: http://localhost:8000/redoc

### Configuration

Docker deployment can override default configuration via environment variables:

| Environment Variable | Default | Description |
|----------|--------|------|
| `API_HOST` | 0.0.0.0 | API listen address |
| `API_PORT` | 8000 | API listen port |
| `LOG_LEVEL` | INFO | Log level |
| `API_AUTH_ENABLED` | false | Enable API Key authentication |
| `RATE_LIMIT_PER_MINUTE` | 100 | Rate limit per minute |

### Data Persistence

It is recommended to mount the host's data directory to the container:

```yaml
volumes:
  - ./data:/app/data       # Medical record data directory
  - ./logs:/app/logs       # Log output directory
```

### Health Checks

Health checks are enabled by default:

```bash
# Check container health status
docker inspect --format='{{.State.Health.Status}}' drg-grouping-helper-api

# Manually check service availability
curl http://localhost:8000/health
```

### Stopping Services

```bash
# Stop and remove containers
docker-compose down

# Stop and remove containers and data volumes
docker-compose down -v
```

## Troubleshooting

**Q: Container cannot access host data files?**

A: Ensure absolute paths are used for volume mounts and check file permissions:
```bash
chmod -R 755 ./data
```

**Q: Container exits immediately after starting?**

A: Check logs to locate the issue:
```bash
docker-compose logs drg-api
```

**Q: How to debug inside the container?**

A: Use `docker exec` command:
```bash
docker exec -it drg-grouping-helper-api /bin/bash
```

## CLI Usage

### Main Command

```bash
drg-helper [global-options] <subcommand> [subcommand-options]
```

### Global Options

| Option | Description |
|------|------|
| `--config FILE` | Specify config file path (default: config.yaml) |
| `--log-level LEVEL` | Log level: DEBUG/INFO/WARNING/ERROR |

### single Subcommand - Single Record Query

```bash
drg-helper single --input <file> --record-id <id> [options]
```

**Parameters:**

| Parameter | Required | Description |
|------|------|------|
| `--input, -i` | Yes | Input medical record data file path |
| `--record-id, -r` | Yes | Medical record ID |
| `--output, -o` | No | Output file path (default: console) |
| `--format, -f` | No | Output format: json/table/csv (default: json) |

**Examples:**
```bash
# Query and output JSON format
python -m src.cli single -i data/sample_medical_records.csv -r 1 -f json

# Query and output table format
python -m src.cli single -i data/sample_medical_records.csv -r 1 -f table
```

### batch Subcommand - Batch Processing

```bash
drg-helper batch --input <file> --output <dir> [options]
```

**Parameters:**

| Parameter | Required | Description |
|------|------|------|
| `--input, -i` | Yes | Input medical record data file path |
| `--output, -o` | Yes | Output directory path |
| `--format, -f` | No | Output format: json/csv/excel/html (default: json) |
| `--batch-size` | No | Records per batch (default: 100) |
| `--workers` | No | Concurrent worker threads (default: 4) |
| `--checkpoint` | No | Enable checkpoint resume |

**Examples:**
```bash
# Batch process and output HTML report
python -m src.cli batch -i data/sample_medical_records.csv -o output/ -f html

# Process with 8 concurrent threads
python -m src.cli batch -i data/sample_medical_records.csv -o output/ --workers 8

# Enable checkpoint resume
python -m src.cli batch -i data/sample_medical_records.csv -o output/ --checkpoint
```

### diff Subcommand - Difference Analysis

```bash
drg-helper diff --input <file> --record-id <id> [options]
```

**Parameters:**

| Parameter | Required | Description |
|------|------|------|
| `--input, -i` | Yes | Input medical record data file path |
| `--record-id, -r` | Yes | Medical record ID |
| `--output, -o` | No | Output file path |
| `--format, -f` | No | Output format: json/text/markdown (default: json) |

**Examples:**
```bash
# Output difference analysis in Markdown format
python -m src.cli diff -i data/sample_medical_records.csv -r 1 -f markdown
```

### appeal Subcommand - Generate Appeal Materials

```bash
drg-helper appeal --input <file> --record-id <id> [options]
```

**Parameters:**

| Parameter | Required | Description |
|------|------|------|
| `--input, -i` | Yes | Input medical record data file path |
| `--record-id, -r` | Yes | Medical record ID |
| `--output, -o` | No | Output file path (supports .docx/.txt/.json) |
| `--template` | No | Appeal material template file path |

**Examples:**
```bash
# Generate Word format appeal material
python -m src.cli appeal -i data/sample_medical_records.csv -r 1 -o output/appeal_1.docx

# Generate text format
python -m src.cli appeal -i data/sample_medical_records.csv -r 1 -f text
```

## API Usage

### Starting the Service

```bash
# Start with default config (0.0.0.0:8000)
python -m src.api

# Custom config
python -m src.api --host 127.0.0.1 --port 8080 --workers 2
```

### Endpoints

#### Health Check

```
GET /health
```

**Response Example:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### Single Record Grouping

```
POST /drg/classify
Content-Type: application/json
X-API-Key: <your-api-key>  # If API Key auth is configured
```

**Request Body:**
```json
{
  "patient_id": "MR001",
  "admission_date": "2024-01-01",
  "discharge_date": "2024-01-10",
  "diagnoses": [
    {
      "code": "J18.900",
      "name": "Pneumonia",
      "type": "primary",
      "is_primary": true
    },
    {
      "code": "E11.900",
      "name": "Type 2 Diabetes",
      "type": "secondary",
      "is_primary": false
    }
  ],
  "operations": [
    {
      "code": "33.5101",
      "name": "Bronchoscopy",
      "date": "2024-01-03"
    }
  ]
}
```

**Response Example:**
```json
{
  "record_id": "MR001",
  "drg_code": "ES1",
  "drg_name": "Respiratory System Infection/Inflammation with Complications",
  "mdc_code": "E",
  "alternative_groups": [
    {
      "code": "KS2",
      "name": "Endocrine Diseases with Severe Complications",
      "reason": "Secondary diagnosis of diabetes affects grouping"
    }
  ],
  "confidence": 0.85
}
```

#### Batch Grouping

```
POST /drg/batch-classify
Content-Type: application/json
```

**Request Body:**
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

**Response Example:**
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

#### Difference Analysis

```
POST /drg/diff
Content-Type: application/json
```

**Request Body:**
```json
{
  "record_id": "MR001",
  "expected_drg": "ES1",
  "actual_drg": "KS2"
}
```

**Response Example:**
```json
{
  "record_id": "MR001",
  "diagnosis_diff": {
    "primary": "Primary diagnosis correct: J18.900 (Pneumonia)",
    "secondary": "Secondary diagnosis affects grouping: E11.900 (Diabetes) shifts grouping toward endocrine direction"
  },
  "operation_diff": {
    "analyzed": true,
    "impact": "Surgical procedure has no significant impact on current grouping"
  },
  "timeline_diff": {
    "has_issue": false,
    "details": "Timeline is normal"
  },
  "explanation": "The primary diagnosis for this record is pneumonia, which should be grouped into the respiratory system group. However, due to the complication of diabetes (E11.900), according to DRG rules, it may be grouped into the endocrine group. It is recommended to verify the primary and secondary diagnosis order."
}
```

#### Generate Appeal Draft

```
POST /drg/appeal
Content-Type: application/json
```

**Request Body:**
```json
{
  "record_id": "MR001",
  "expected_drg": "ES1",
  "actual_drg": "KS2",
  "reason": "Primary diagnosis is correct and grouping basis is sufficient"
}
```

**Response Example:**
```json
{
  "record_id": "MR001",
  "appeal_material": {
    "title": "DRG Grouping Objection Appeal",
    "patient_info": "Medical Record No.: MR001",
    "original_drg": "KS2 (Endocrine Diseases with Complications)",
    "expected_drg": "ES1 (Respiratory System Infection/Inflammation with Complications)",
    "appeal_reasons": [
      "1. Primary diagnosis J18.900 (Pneumonia) is the main cause of this hospitalization",
      "2. Secondary diagnosis E11.900 (Type 2 Diabetes) is a past medical history and should not affect this primary grouping",
      "3. Surgical procedure 33.5101 (Bronchoscopy) is related to the primary diagnosis"
    ],
    "supporting_materials": [
      "Copy of medical record front page",
      "Copy of physician orders",
      "Copy of surgical records"
    ]
  },
  "generated_at": "2024-01-15T10:30:00Z"
}
```

### API Authentication and Rate Limiting

#### API Key Authentication

Configure `api.api_key` in `config.yaml`:
```yaml
api:
  api_key: "your-secret-api-key"
```

Add to request header:
```
X-API-Key: your-secret-api-key
```

#### Rate Limiting

Enable rate limiting in `config.yaml`:
```yaml
api:
  rate_limit:
    enabled: true
    requests_per_minute: 60
```

## Project Structure

```
drg-grouping-helper/
├── data/                       # Sample data directory
│   ├── sample_medical_records.csv   # Desensitized medical record samples
│   ├── sample_drg_rules.yaml        # DRG rules sample
│   └── sample_drg_groups.yaml       # DRG grouping definition sample
├── src/                        # Source code directory
│   ├── __init__.py
│   ├── models.py               # Data models
│   ├── rules_engine.py         # DRG rules engine
│   ├── data_parser.py          # Data parser
│   ├── diff_analyzer.py        # Difference analyzer
│   ├── batch_processor.py      # Batch processor
│   ├── cli.py                  # Command-line tool
│   ├── api.py                  # Web API service
│   ├── auth.py                 # Authentication and rate limiting
│   ├── report_generator.py     # HTML report generator
│   └── logger.py               # Logging system
├── tests/                      # Test directory
│   ├── test_models.py
│   ├── test_rules_engine.py
│   ├── test_data_parser.py
│   └── test_diff_analyzer.py
├── templates/                  # Appeal material templates (optional)
├── config.yaml                 # Main configuration file
├── .env.example               # Environment variable example
├── .gitignore                  # Git ignore configuration
├── requirements.txt            # Python dependencies
└── README.md                   # Project documentation
```

## Configuration

All configuration items are defined in `config.yaml`. Main configuration sections:

### DRG Rules Configuration

```yaml
drg:
  rules_file: "data/sample_drg_rules.yaml"   # Rules file path
  groups_file: "data/sample_drg_groups.yaml" # Grouping definition file path
  enable_cache: true                          # Enable caching
  cache_ttl: 3600                             # Cache expiration time (seconds)
```

### Data Field Mapping

```yaml
data_field_mapping:
  patient:
    patient_id: ["patient_id", "patientid", "病案号"]  # Supported field names
    gender: ["gender", "sex", "性别"]
  diagnosis:
    code: ["diagnosis_code", "icd10", "诊断编码"]
    is_primary: ["is_primary", "primary", "主诊"]
```

### API Configuration

```yaml
api:
  host: "0.0.0.0"
  port: 8000
  workers: 4
  api_key: ""              # API Key, leave empty to disable auth
  rate_limit:
    enabled: false
    requests_per_minute: 60
```

### Appeal Material Configuration

```yaml
appeal:
  template_dir: "templates"
  default_reasons:         # Default appeal reasons
    - "Primary diagnosis is correct and grouping basis is sufficient"
  auto_generate: false
```

### Desensitization Configuration

```yaml
desensitization:
  enabled: false            # Enable desensitization
  rules:
    name: true              # Name desensitization: keep surname
    id_card: true           # ID card desensitization: keep first 3 last 4
    phone: true             # Phone desensitization: keep first 3 last 4
    address: true           # Address desensitization: keep province/city/district
```

## FAQ

### Q: Is DRG grouping 100% accurate?

**A:** This tool uses a rule engine for auxiliary verification. The final grouping result must be confirmed by the medical insurance office or medical records department. The tool only provides reference opinions and does not replace professional judgment. It is recommended to use the tool as a preliminary screening and anomaly detection method, with manual review of suspected problematic records.

### Q: Which DRG versions are supported?

**A:** The tool supports configuring DRG grouping rules for different regions. By modifying the rule file paths in `config.yaml`, it can adapt to:
- CHS-DRG grouping scheme published by the National Medical Insurance Administration
- Regional DRG versions from various provinces and cities
- Localized rules for specific hospitals

### Q: How to handle non-standard data formats?

**A:** The tool supports field mapping configuration. In the `data_field_mapping` section of `config.yaml`, you can define multiple possible field names and the program will match automatically. For example:
```yaml
diagnosis:
  code: ["diagnosis_code", "icd10", "诊断编码", "zdcode"]
```

### Q: What if memory runs out during large file batch processing?

**A:** Batch processing has chunking enabled by default. Recommended solutions:
1. Use `--batch-size` parameter to reduce batch size
2. Use `--workers` parameter to increase concurrency
3. Ensure sufficient disk space for temporary files

### Q: Are there limitations on API service concurrency?

**A:** With default configuration:
- Single-process mode: ~100 concurrent requests
- Multi-process mode (`workers > 1`): ~ `workers × 100` concurrent
- For higher concurrency, reverse proxy (Nginx) and multi-instance deployment are recommended

### Q: What if the appeal material format doesn't meet hospital requirements?

**A:** Appeal materials support custom templates:
1. Create a template file in the `templates/` directory
2. Use Jinja2 syntax for template variables
3. Specify the template via `--template` parameter when running the `appeal` command

### Q: How to obtain an API Key?

**A:** Set your own secret key in the `api.api_key` field of `config.yaml`. It is recommended to use a random string of at least 32 characters.

### Q: Does the tool support data desensitization?

**A:** Yes, enable `desensitization.enabled` in `config.yaml` to automatically desensitize imported medical record data, ensuring that test/demo data does not leak real patient privacy.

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
