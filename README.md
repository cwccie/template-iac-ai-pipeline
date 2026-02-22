# template-iac-ai-pipeline

AI-enhanced Infrastructure-as-Code pipeline: generate Terraform/Ansible from
natural language intent, security scanning with Checkov-style patterns, drift
detection, and cost forecasting.

## Architecture

```
+------------------+     +------------------+     +------------------+
|  Natural Language |---->|  Intent Parser   |---->|  IaC Generator   |
|  Intent           |     |  (NLP patterns)  |     |  (TF / Ansible)  |
+------------------+     +------------------+     +--------+---------+
                                                           |
                          +--------------------------------+
                          |
              +-----------v-----------+
              |   Pipeline Workflow   |
              |   (stage gates)       |
              +-----------+-----------+
                          |
         +----------------+----------------+
         |                |                |
+--------v------+  +------v-------+  +----v-----------+
| Security Scan |  | Cost Estimate|  | Drift Detection|
| (15+ rules)   |  | (AWS pricing)|  | (state compare)|
+--------+------+  +------+-------+  +----+-----------+
         |                |                |
         v                v                v
+--------+------+  +------+-------+  +----+-----------+
| Remediation   |  | Optimization |  | Reconciliation |
| (auto-fix)    |  | (right-size) |  | (drift plan)   |
+---------------+  +--------------+  +----------------+
```

## Features

- **Generation**: Convert structured intent into Terraform HCL or Ansible
  playbooks. Supports common AWS resources (EC2, VPC, S3, security groups)
  and Ansible tasks (packages, services, files, users, firewall).
- **Security Scanning**: 15+ built-in rules checking for public S3 buckets,
  open security groups, missing encryption, hardcoded secrets, and more.
  Auto-remediation suggestions with patched IaC output.
- **Drift Detection**: Compare intended IaC state against actual
  infrastructure state. Field-level diffs with reconciliation plans
  classified as safe-to-fix, needs-review, or manual-only.
- **Cost Forecasting**: Estimate hourly/monthly/yearly costs for AWS
  resources. Optimization recommendations for right-sizing, spot instances,
  and reserved instance savings. Budget alerting with growth projections.
- **Pipeline Workflow**: End-to-end IaC pipeline with stage gates
  (generate, scan, estimate, plan, apply). Dependency resolution and
  circular dependency detection.

## Quick Start

```bash
pip install -e ".[dev]"

# Generate Terraform from intent
iac-pipeline generate --intent "Deploy an EC2 web server named app-server" --format terraform

# Security scan
iac-pipeline scan --file main.tf

# Estimate costs
iac-pipeline cost --file main.tf

# Detect drift
iac-pipeline drift --intended main.tf --actual state.json

# Run full pipeline
iac-pipeline pipeline --intent "Deploy a VPC with public subnet"

# Validate IaC syntax
iac-pipeline validate --file main.tf
```

## Docker

```bash
docker compose up -d
```

Services:
- **pipeline-api** (port 8000) -- Full pipeline REST API
- **scanner** (port 8001) -- Security scanning service
- **cost-engine** (port 8002) -- Cost estimation service
- **dashboard** (port 8080) -- Web dashboard

## Development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Run tests
pytest -v

# Lint
ruff check src/ tests/
```

## Project Structure

```
src/template_iac_ai_pipeline/
  generation/        Intent parsing and IaC generation
    intent_parser.py   Natural language to structured intent
    terraform.py       Terraform HCL generator
    ansible.py         Ansible playbook generator
  security/          Security scanning and remediation
    scanner.py         IaC security scanner
    rules.py           15+ built-in security rules
    remediation.py     Auto-remediation suggestions
  drift/             Drift detection and reconciliation
    detector.py        State comparison and field-level diff
    reconciler.py      Drift reconciliation planning
    monitor.py         Continuous drift monitoring
  cost/              Cost estimation and optimization
    estimator.py       AWS resource cost calculation
    optimizer.py       Right-sizing and savings recommendations
    forecast.py        Cost projection and budget alerting
  pipeline/          Workflow orchestration
    workflow.py        Stage-gated pipeline execution
    validator.py       Syntax and dependency validation
  cli.py             Click CLI entry point
```

## License

MIT License -- Copyright (c) 2026 Corey Wade
