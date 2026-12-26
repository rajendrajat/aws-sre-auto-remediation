output "vpc_id" {
  value = aws_vpc.main.id
}

output "public_subnet_id" {
  value = aws_subnet.public.id
}

output "private_subnet_id" {
  value = aws_subnet.private.id
}

output "instance_id" {
  value = aws_instance.sre_host.id
}

output "public_ip" {
  value = aws_instance.sre_host.public_ip
}

output "ssm_connect_command" {
  value = "aws ssm start-session --target ${aws_instance.sre_host.id} --region ${var.aws_region}"
}

output "grafana_url" {
  value = "http://${aws_instance.sre_host.public_ip}:3000"
}

output "prometheus_alerts_url" {
  value = "http://${aws_instance.sre_host.public_ip}:9090/alerts"
}

output "alertmanager_url" {
  value = "http://${aws_instance.sre_host.public_ip}:9093"
}

output "app_health_url" {
  value = "http://${aws_instance.sre_host.public_ip}:5000/health"
}

output "simulate_error_url" {
  value = "http://${aws_instance.sre_host.public_ip}:5000/simulate-error"
}

output "auto_rca_reports_url" {
  value = "http://${aws_instance.sre_host.public_ip}:8080/reports"
}
