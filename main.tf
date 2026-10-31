# ============================================================
# MAIN CONFIGURATION
# Cấu hình nòng cốt: Provider và Remote Backend
# ============================================================

terraform {
  required_version = ">= 1.17.0"

  backend "s3" {
    bucket       = "terraform-state-network-automation"
    key          = "network-automation/terraform.tfstate"
    region       = "ap-southeast-1"
    use_lockfile = true
    encrypt      = true
  }
}

# Khai báo Provider AWS
# default_tags: Tự động gắn tag vào mọi resource AWS do Terraform tạo.
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      ManagedBy   = "Terraform"
      Environment = var.environment
      Project     = "network-automation-on-aws"
      AIOpsTier   = "Telemetry-Enabled"
      TFVersion   = "1.17"
    }
  }
}

# check block: Cảnh báo khi Web Server chưa được tạo dù enable_instances = true.
check "web_server_running" {
  assert {
    condition     = var.enable_instances == false || length(aws_instance.web_server) > 0
    error_message = "Web server instances are expected but none were created. Check enable_instances variable."
  }
}
