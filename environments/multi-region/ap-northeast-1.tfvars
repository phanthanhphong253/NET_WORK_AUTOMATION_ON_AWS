aws_region  = "ap-northeast-1"
environment = "ScaleDemo"

vpcs = {
  scale-jp-vpc-a = {
    cidr               = "10.20.0.0/16"
    az_index           = 0
    enable_nat_gateway = false
    enable_flow_logs   = false
  }
  scale-jp-vpc-b = {
    cidr               = "10.21.0.0/16"
    az_index           = 1
    enable_nat_gateway = false
    enable_flow_logs   = false
  }
}
