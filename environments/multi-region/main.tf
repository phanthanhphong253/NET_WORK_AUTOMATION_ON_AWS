terraform {
  required_version = ">= 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Inject a region-specific key at init time via -backend-config:
  #   key=multi-region/<region>/terraform.tfstate
  backend "s3" {
    bucket       = "terraform-state-network-automation"
    region       = "ap-southeast-1"
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      ManagedBy = "Terraform"
      Project   = "network-automation-on-aws"
      Stack     = "multi-region-vpc"
      Region    = var.aws_region
    }
  }
}

module "vpcs" {
  for_each = var.vpcs
  source   = "../../modules/vpc"

  vpc_name           = each.key
  vpc_cidr           = each.value.cidr
  environment        = var.environment
  az_index           = each.value.az_index
  enable_nat_gateway = each.value.enable_nat_gateway
  enable_flow_logs   = each.value.enable_flow_logs
}
