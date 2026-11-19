variable "environment" {
  description = "Deployment environment name"
  type        = string
  default     = "Dev"
}

variable "vpc_id" {
  description = "Target VPC ID to be monitored by AIOps engine"
  type        = string
}

variable "schedule_expression" {
  description = "EventBridge cron or rate expression for automated scans"
  type        = string
  default     = "rate(15 minutes)"
}

variable "lambda_timeout" {
  description = "Timeout in seconds for Lambda function execution"
  type        = number
  default     = 30
}

variable "lambda_memory_size" {
  description = "Memory allocated for Lambda function in MB"
  type        = number
  default     = 128
}

variable "log_retention_days" {
  description = "Retention period for CloudWatch Logs in days"
  type        = number
  default     = 7
}
