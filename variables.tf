# AWS Region configuration
variable "aws_region" {
  description = "Target AWS Region for infrastructure deployment"
  type        = string
  default     = "ap-southeast-1"
}

# VPC CIDR block configuration
variable "vpc_cidr" {
  description = "CIDR IP block range for the Virtual Private Cloud"
  type        = string
  default     = "10.0.0.0/16"
}

# VPC name tag
variable "vpc_name" {
  description = "Identifier name tag for the VPC network"
  type        = string
  default     = "My-Automation-Network"
}

# Deployment environment
variable "environment" {
  description = "Deployment environment name (Dev, Staging, or Prod)"
  type        = string
  default     = "Dev"
}

# Web Server EC2 instance type
variable "web_instance_type" {
  description = "EC2 instance type for Web Server"
  type        = string
  default     = "t3.micro"
}

# App Server EC2 instance type
variable "app_instance_type" {
  description = "EC2 instance type for App Server"
  type        = string
  default     = "t3.micro"
}

# Cost Optimization Toggles (FinOps On-Demand)
variable "enable_nat_gateway" {
  description = "Toggle for NAT Gateway provisioning to optimize idle costs"
  type        = bool
  default     = false
}

variable "enable_instances" {
  description = "Toggle for EC2 instance fleet provisioning"
  type        = bool
  default     = false
}

variable "enable_aiops_engine" {
  description = "Toggle for AIOps Engine module deployment (Lambda and EventBridge)"
  type        = bool
  default     = false
}

variable "enable_flow_logs" {
  description = "Toggle for VPC Flow Logs provisioning to optimize ingestion costs"
  type        = bool
  default     = false
}

variable "enable_cloudtrail" {
  description = "Toggle for creating a CloudTrail trail (enable only if the AWS account has no trail yet)"
  type        = bool
  default     = false
}
