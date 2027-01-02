variable "aws_region" {
  description = "Target AWS region for this isolated state stack"
  type        = string
  default     = "ap-southeast-1"
}

variable "environment" {
  description = "Environment tag applied to provisioned VPCs"
  type        = string
  default     = "ScaleDemo"
}

variable "vpcs" {
  description = "Map of VPC names to CIDR blocks and optional networking toggles"
  type = map(object({
    cidr               = string
    az_index           = optional(number, 0)
    enable_nat_gateway = optional(bool, false)
    enable_flow_logs   = optional(bool, false)
  }))
}
