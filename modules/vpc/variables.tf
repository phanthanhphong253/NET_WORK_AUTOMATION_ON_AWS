variable "vpc_name" {
  description = "Identifier name tag for the VPC and child networking resources"
  type        = string
}

variable "vpc_cidr" {
  description = "Non-overlapping IPv4 CIDR block for the VPC (for example 10.10.0.0/16)"
  type        = string
}

variable "environment" {
  description = "Deployment environment label"
  type        = string
  default     = "Dev"
}

variable "az_index" {
  description = "Zero-based index into the target region's available AZ list"
  type        = number
  default     = 0

  validation {
    condition     = var.az_index >= 0
    error_message = "az_index must be a non-negative integer."
  }
}

variable "enable_nat_gateway" {
  description = "Enable NAT Gateway provisioning for private subnet egress"
  type        = bool
  default     = false
}

variable "enable_flow_logs" {
  description = "Enable VPC Flow Logs ingestion into CloudWatch Logs"
  type        = bool
  default     = false
}

variable "tags" {
  description = "Additional tags merged into every resource created by the module"
  type        = map(string)
  default     = {}
}
