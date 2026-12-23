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
  default     = 300 # Gemini tối đa ~66s mỗi SG (3 lần x 20s + chờ) cộng các lệnh gọi GitHub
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

variable "github_repo" {
  description = "Target GitHub repository (owner/name) for automated remediation PRs"
  type        = string
  default     = "phanthanhphong253/NET_WORK_AUTOMATION_ON_AWS"
}

variable "github_base_branch" {
  description = "Base branch name for automated remediation Pull Requests"
  type        = string
  default     = "main"
}

variable "gemini_model" {
  description = "Gemini model identifier used by the AIOps code generator"
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "target_security_file" {
  description = "Path to the Terraform security configuration file in the repository"
  type        = string
  default     = "security.tf"
}

variable "auto_remediate" {
  description = "Enable or disable automated LLM patch generation and GitHub PR creation"
  type        = bool
  default     = true
}

variable "enable_auto_revoke" {
  description = "Enable or disable Fast Path automatic EC2 Security Group ingress revocation"
  type        = bool
  default     = true
}

variable "web_security_group_id" {
  description = "ID of web-server-sg, the only Security Group the engine may re-open"
  type        = string
}

variable "enable_auto_heal" {
  description = "Enable or disable automatic re-opening of public HTTPS (443) on web-server-sg"
  type        = bool
  default     = true
}

variable "enable_realtime_trigger" {
  description = "Enable or disable EventBridge real-time CloudTrail trigger for SG ingress changes"
  type        = bool
  default     = true
}

variable "enable_cloudtrail" {
  description = "Create a CloudTrail trail for the real-time trigger. Enable only if the account has no trail yet"
  type        = bool
  default     = false
}

variable "allowed_public_ports" {
  description = "Comma-separated public ingress ports allowed on web-server-sg"
  type        = string
  default     = "443"
}
variable "discord_webhook url" {
  type = string
  sensitive = true
  description = "https://discord.com/api/webhooks/1585304515861811270/_E80iS5TF_yoyAlpr2G-uxtE6bLGSaFevxcUwcoedsif5AwydIbXk6_XtyeK3tH4t2jS"
}

