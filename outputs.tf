# Public IP of the Web Server instance
output "web_server_public_ip" {
  description = "Public IP address of the Web Server"
  value       = try(aws_instance.web_server[0].public_ip, "Server is stopped")
}

# Private IP of the App Server instance
output "app_server_private_ip" {
  description = "Private IP address of the App Server"
  value       = try(aws_instance.app_server[0].private_ip, "Server is stopped")
}

# Operational status of the NAT Gateway
output "nat_gateway_status" {
  description = "Operational status of the NAT Gateway"
  value       = var.enable_nat_gateway ? "Active" : "Disabled"
}

# AIOps Lambda function name
output "aiops_lambda_function_name" {
  description = "Name of the AIOps Engine Lambda function"
  value       = var.enable_aiops_engine ? module.aiops_engine[0].lambda_function_name : null
}

# AIOps EventBridge rule ARN
output "aiops_eventbridge_rule_arn" {
  description = "ARN of the EventBridge rule triggering the AIOps Engine"
  value       = var.enable_aiops_engine ? module.aiops_engine[0].eventbridge_rule_arn : null
}

# Operational status of VPC Flow Logs
output "vpc_flow_logs_status" {
  description = "Operational status of VPC Flow Logs"
  value       = var.enable_flow_logs ? "Active" : "Disabled"
}
