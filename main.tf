# ============================================================
# MAIN CONFIGURATION
# Cấu hình nòng cốt: Provider và Remote Backend
# ============================================================

terraform {
  required_version = ">= 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }

  backend "s3" {
    bucket       = "terraform-state-network-automation"
    key          = "network-automation/terraform.tfstate"
    region       = "ap-southeast-1"
    use_lockfile = true
    encrypt      = true
  }
}

# Khai báo Provider AWS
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

check "web_server_running" {
  assert {
    condition     = var.enable_instances == false || length(aws_instance.web_server) > 0
    error_message = "Web server instances are expected but none were created. Check enable_instances variable."
  }
}

module "aiops_engine" {
  count  = var.enable_aiops_engine ? 1 : 0
  source = "./modules/aiops_engine"

  environment           = var.environment
  vpc_id                = aws_vpc.main_network.id
  web_security_group_id = aws_security_group.web_sg.id
  enable_cloudtrail     = var.enable_cloudtrail
}
