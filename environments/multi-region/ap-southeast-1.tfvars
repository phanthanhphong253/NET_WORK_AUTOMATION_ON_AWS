aws_region  = "ap-southeast-1"
environment = "ScaleDemo"

vpcs = {
  scale-sg-vpc-a = {
    cidr               = "10.10.0.0/16"
    az_index           = 0
    enable_nat_gateway = false
    enable_flow_logs   = false
  }
  scale-sg-vpc-b = {
    cidr               = "10.11.0.0/16"
    az_index           = 1
    enable_nat_gateway = false
    enable_flow_logs   = false
  }
}
