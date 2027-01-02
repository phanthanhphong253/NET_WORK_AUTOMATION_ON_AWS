output "vpc_id" {
  description = "ID of the provisioned VPC"
  value       = aws_vpc.this.id
}

output "vpc_cidr" {
  description = "CIDR block assigned to the VPC"
  value       = aws_vpc.this.cidr_block
}

output "availability_zone" {
  description = "Dynamically selected Availability Zone in the target region"
  value       = local.selected_az
}

output "public_subnet_id" {
  description = "ID of the public subnet"
  value       = aws_subnet.public.id
}

output "private_subnet_id" {
  description = "ID of the private subnet"
  value       = aws_subnet.private.id
}

output "internet_gateway_id" {
  description = "ID of the attached Internet Gateway"
  value       = aws_internet_gateway.this.id
}

output "nat_gateway_enabled" {
  description = "Whether a NAT Gateway is provisioned for this VPC"
  value       = var.enable_nat_gateway
}
