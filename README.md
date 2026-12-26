# AWS SRE Auto-Remediation & Auto-RCA Pipeline

An automated incident-response and self-healing SRE lab deployed on **AWS (`ap-south-1`)** using **Terraform (Custom VPC + S3 Remote State + IAM SSM)**, **Ansible**, **Docker Compose**, **Prometheus**, **Alertmanager**, **Grafana**, and a **Python Auto-RCA Webhook**.

![SRE Auto-Remediation Workflow](docs/auto-remediation-demo.gif)

---

## Why I Built This

In production support, restarting a stuck container or service is easy—the real problem is **losing the logs and diagnostic context the moment the container restarts**. Also, standard Docker restart policies (`restart: unless-stopped`) only trigger when a process crashes, **not** when an application stays alive and returns `HTTP 503`.

This project solves both problems automatically:
1. Detects unhealthy `503` responses *and* hard process crashes within 15 seconds via Prometheus.
2. Captures container state (`ExitCode`, `OOMKilled`, `RestartCount`), the last 40 container log lines, host disk usage, and pre-remediation `/health` output into a timestamped RCA report **before** restarting.
3. Safely restarts the unhealthy container (with a **60-second cooldown guard** to prevent infinite crash loops) and verifies recovery (`HTTP 200`).

---

## Architecture

```text
Terraform (S3 Remote State + use_lockfile) + Ansible
      │
      ▼
AWS Custom VPC (10.0.0.0/16) — Public (10.0.1.0/24) & Private (10.0.2.0/24) Subnets + IGW
  └── EC2 Ubuntu 24.04 (t3.micro) + IAM SSM Role (SSH Port 22 Closed)
        ├── order-api (:5000)      ──▶ /health, /metrics, /simulate-error, /simulate-crash
        ├── prometheus (:9090)     ──▶ Scrapes every 10s; evaluates OrderApiUnhealthy (15s)
        ├── alertmanager (:9093)   ──▶ Sends firing webhook POST to auto-rca:8080/alert
        ├── auto-rca (:8080)       ──▶ Saves RCA report + restarts container (60s cooldown)
        └── grafana (:3000)        ──▶ Auto-provisioned SRE Incident & Recovery dashboard
```

---

## Complete Repository Structure

```text
aws-sre-auto-remediation/
├── .github/
│   └── workflows/
│       └── ci.yml                       # pytest + Ansible syntax check + Terraform validate + Docker + Trivy
├── ansible/
│   ├── inventory.ini                    # Localhost SSM execution inventory
│   └── playbook.yml                     # Installs Docker Engine/Compose, launches stack & verifies /health 200
├── app/
│   ├── Dockerfile                       # Slim non-root Python 3.12 container for order-api
│   ├── app.py                           # Flask service with /health, /metrics, /simulate-error, /simulate-crash
│   └── requirements.txt                 # flask, prometheus-client
├── auto_rca/
│   ├── Dockerfile                       # Auto-RCA & Self-Healing webhook container
│   ├── requirements.txt                 # flask, docker, requests, prometheus-client
│   └── webhook.py                       # Captures RCA logs, restarts container (60s cooldown), exposes /reports & /metrics
├── docs/
│   ├── auto-remediation-demo.gif        # Animated 4-step workflow & live recovery demo
│   ├── grafana-sre-dashboard.png        # Live AWS Grafana screenshot showing 6 auto-remediations & 503->200 recovery
│   ├── rca-terminal-logs.png            # Captured AWS SSM terminal output of RCA report & auto-rca logs
│   ├── sample_auto_rca_logs.txt         # Sample docker ps & auto-rca recovery log output
│   └── sample_rca_report.txt            # Sample timestamped RCA report captured before restart
├── infra/
│   ├── .terraform.lock.hcl              # Locked provider versions (aws ~> 5.0, http ~> 3.4)
│   ├── backend.tf                       # S3 remote state backend with native use_lockfile locking
│   ├── main.tf                          # Custom VPC, subnets, IGW, route tables, IAM SSM role, IP-locked SG, EC2
│   ├── outputs.tf                       # Outputs VPC/subnet IDs, SSM command, and monitoring URLs
│   ├── user_data.sh                     # Bootstraps Ansible and Git on Ubuntu 24.04
│   └── variables.tf                     # Region, instance_type, VPC/subnet CIDRs, allowed_ip_cidr
├── monitoring/
│   ├── alertmanager/
│   │   └── alertmanager.yml             # Webhook routing to http://auto-rca:8080/alert
│   ├── grafana/
│   │   └── provisioning/
│   │       ├── dashboards/
│   │       │   ├── dashboard.yml        # Auto-loads dashboard JSON on startup
│   │       │   └── sre-dashboard.json   # Health, Auto-Remediation Actions, Firing Alerts, HTTP Status Rates
│   │       └── datasources/
│   │           └── datasource.yml       # Auto-provisions Prometheus datasource
│   └── prometheus/
│       ├── alert_rules.yml              # OrderApiUnhealthy rule (app_up == 0 or up == 0 for 15s)
│       └── prometheus.yml               # Scrape jobs for order-api:5000 & auto-rca:8080
├── tests/
│   └── test_auto_rca.py                 # Unit tests for /simulate-error, resolved ignore, RCA bundle & cooldown
├── .gitignore
├── docker-compose.yml                   # Orchestrates all 5 services + mounts Docker socket & rca_reports
└── README.md
```

---

## Live AWS Verification Screenshots

### 1. Grafana Incident & Recovery Dashboard
Shows **`order-api Health: UP`**, **`Auto-Remediation Actions: 6`**, firing alert markers, and **`/health [503]`** spikes recovering back to **`/health [200]`**:

![Live Grafana Dashboard](docs/grafana-sre-dashboard.png)

### 2. Auto-RCA Incident Report & Recovery Logs (AWS SSM)
Captured directly on the AWS host (`10.0.1.0/24`) before `order-api` was restarted:

![Auto-RCA Logs](docs/rca-terminal-logs.png)

* Full sanitized sample RCA bundle: [docs/sample_rca_report.txt](docs/sample_rca_report.txt)
* Full sample `auto-rca` container log output: [docs/sample_auto_rca_logs.txt](docs/sample_auto_rca_logs.txt)

---

## Deploy Step-by-Step on AWS Free Tier

### 1. Bootstrap S3 Remote State Bucket (One-Time)
```bash
aws s3api create-bucket --bucket rajendra-sre-tfstate-590434739955 --region ap-south-1 --create-bucket-configuration LocationConstraint=ap-south-1
aws s3api put-bucket-versioning --bucket rajendra-sre-tfstate-590434739955 --versioning-configuration Status=Enabled
```

### 2. Provision Custom VPC, IAM SSM Role & EC2 With Terraform
```bash
cd infra
terraform init
terraform plan
terraform apply
```
*(SSH port `22` is intentionally closed; management access uses AWS SSM Session Manager.)*

### 3. Connect via AWS SSM & Deploy With Ansible
Open **AWS Console → EC2 → `sre-auto-remediation-host` → Connect → Session Manager**, then run:
```bash
sudo su - ubuntu
git clone https://github.com/rajendrajat/aws-sre-auto-remediation.git
cd aws-sre-auto-remediation
ansible-playbook -i ansible/inventory.ini ansible/playbook.yml
```

### 4. Simulate an Outage & Watch Self-Healing
1. Trigger `http://<PUBLIC_IP>:5000/simulate-error` (returns `503` on `/health`).
2. Wait ~25–35 seconds for Prometheus → Alertmanager → `auto-rca` to fire.
3. Verify `/health` automatically recovers to `200 healthy`, check `http://<PUBLIC_IP>:8080/reports`, and view Grafana (`http://<PUBLIC_IP>:3000`, `admin`/`admin`).

### 5. Clean Up AWS Resources
```bash
cd infra
terraform destroy
```

---

## Running Unit Tests Locally

```bash
python -m pip install -r app/requirements.txt -r auto_rca/requirements.txt pytest
python -m pytest -v
```
