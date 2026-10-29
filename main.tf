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

# Khai báo Nhà cung cấp (Provider)
provider "aws" {
  region = var.aws_region
}
