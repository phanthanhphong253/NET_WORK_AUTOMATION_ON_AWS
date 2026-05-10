# ============================================================
# MAIN CONFIGURATION
# Cấu hình nòng cốt: Provider và Remote Backend
# ============================================================

terraform {
  backend "s3" {
    bucket         = "terraform-state-network-automation"
    key            = "network-automation/terraform.tfstate"
    region         = "ap-southeast-1"
    dynamodb_table = "terraform-lock-network-automation"
    encrypt        = true
  }
}

# Khai báo Nhà cung cấp (Provider)
provider "aws" {
  region = var.aws_region
}
