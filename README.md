# AWS SRE Auto-Remediation & Auto-RCA Pipeline

An automated incident-response and self-healing SRE lab deployed on AWS (`ap-south-1`) using **Terraform (Custom VPC + S3 Remote State + IAM SSM)**, **Ansible**, **Docker Compose**, **Prometheus**, **Alertmanager**, **Grafana**, and a **Python Auto-RCA Webhook**.

## Architecture

```text
Terraform (S3 Remote State) + Ansible
      │
      ▼
AWS Custom VPC (10.0.0.0/16) — Public & Private Subnets + IGW
  └── EC2 Ubuntu 24.04 (t3.micro) + IAM SSM Role (Port 22 Closed)
        ├── order-api (:5000)      ──▶ /health, /metrics, /simulate-error, /simulate-crash
        ├── prometheus (:9090)     ──▶ Evaluates OrderApiUnhealthy rule (15s)
        ├── alertmanager (:9093)   ──▶ Fires webhook POST to auto-rca:8080/alert
        ├── auto-rca (:8080)       ──▶ Saves RCA bundle + restarts container (60s cooldown)
        └── grafana (:3000)        ──▶ Auto-provisioned SRE Incident & Recovery dashboard
```

## Incident Flow
1. Trigger a simulated fault via `/simulate-error` (returns `503`) or `/simulate-crash` (container exit).
2. Prometheus detects `app_up == 0` or `up == 0` for `15s` and triggers `OrderApiUnhealthy`.
3. Alertmanager delivers the firing alert payload to `auto-rca:8080/alert`.
4. `auto-rca` inspects container state (`ExitCode`, `OOMKilled`, `RestartCount`), captures the last 40 container log lines and host disk usage into `rca_reports/incident_<timestamp>.txt`, restarts `order-api` (respecting a 60s cooldown guard), and verifies `/health` returns `200 OK`.

## Deploy on AWS (Terraform + S3 Backend + SSM + Ansible)

1. Bootstrap S3 remote state bucket (one-time):
   ```bash
   aws s3api create-bucket --bucket rajendra-sre-tfstate-590434739955 --region ap-south-1 --create-bucket-configuration LocationConstraint=ap-south-1
   aws s3api put-bucket-versioning --bucket rajendra-sre-tfstate-590434739955 --versioning-configuration Status=Enabled
   ```
2. Provision Custom VPC, IAM SSM Role, Security Group (No Port 22), and EC2:
   ```bash
   cd infra
   terraform init
   terraform apply
   ```
3. Connect via AWS Systems Manager Session Manager (Console or CLI) and deploy via Ansible:
   ```bash
   git clone https://github.com/rajendrajat/aws-sre-auto-remediation.git
   cd aws-sre-auto-remediation
   ansible-playbook -i ansible/inventory.ini ansible/playbook.yml
   ```
4. Clean up all AWS resources when finished:
   ```bash
   cd infra
   terraform destroy
   ```
