output "region" {
  description = "AWS region managed by this state file"
  value       = var.aws_region
}

output "vpc_count" {
  description = "Total number of VPCs provisioned in this region"
  value       = length(module.vpcs)
}

output "vpcs" {
  description = "Details of provisioned VPCs keyed by VPC name"
  value = {
    for name, mod in module.vpcs : name => {
      vpc_id            = mod.vpc_id
      vpc_cidr          = mod.vpc_cidr
      az                = mod.availability_zone
      public_subnet_id  = mod.public_subnet_id
      private_subnet_id = mod.private_subnet_id
    }
  }
}
