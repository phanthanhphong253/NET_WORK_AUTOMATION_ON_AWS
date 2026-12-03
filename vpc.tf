# ============================================================
# VPC & NETWORKING CONFIGURATION
# Quản lý mạng ảo, phân khu và các cổng kết nối Internet
# ============================================================

# 1. Khởi tạo tài nguyên VPC (Mạng ảo riêng)
resource "aws_vpc" "main_network" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name        = var.vpc_name
    Environment = var.environment
    Project     = "Network-Automation-IaC"
    ManagedBy   = "Terraform"
  }
}

# 2. Tạo Subnet Công cộng (Public Subnet)
resource "aws_subnet" "public_subnet_1" {
  vpc_id                  = aws_vpc.main_network.id
  cidr_block              = "10.0.1.0/24"
  map_public_ip_on_launch = false
  availability_zone       = "ap-southeast-1a"

  tags = {
    Name = "${var.vpc_name}-public-subnet"
  }
}

# 3. Tạo Subnet Riêng tư (Private Subnet)
resource "aws_subnet" "private_subnet_1" {
  vpc_id                  = aws_vpc.main_network.id
  cidr_block              = "10.0.2.0/24"
  map_public_ip_on_launch = false
  availability_zone       = "ap-southeast-1a"

  tags = {
    Name = "${var.vpc_name}-private-subnet"
  }
}

# 4. Cổng kết nối Internet (Internet Gateway)
resource "aws_internet_gateway" "main_igw" {
  vpc_id = aws_vpc.main_network.id

  tags = {
    Name = "${var.vpc_name}-igw"
  }
}

# 5. Bảng định tuyến Công cộng (Public Route Table)
resource "aws_route_table" "public_rt" {
  vpc_id = aws_vpc.main_network.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main_igw.id
  }

  tags = {
    Name = "${var.vpc_name}-public-rt"
  }
}

# 6. Liên kết Route Table với Public Subnet
resource "aws_route_table_association" "public_assoc" {
  subnet_id      = aws_subnet.public_subnet_1.id
  route_table_id = aws_route_table.public_rt.id
}

# 7. Elastic IP cho NAT Gateway (Chỉ tạo khi enable_nat_gateway = true)
resource "aws_eip" "nat_eip" {
  count  = var.enable_nat_gateway ? 1 : 0
  domain = "vpc"

  tags = {
    Name = "${var.vpc_name}-nat-eip"
  }
}

# 8. NAT Gateway (Chỉ tạo khi enable_nat_gateway = true)
resource "aws_nat_gateway" "main_nat" {
  count         = var.enable_nat_gateway ? 1 : 0
  allocation_id = aws_eip.nat_eip[0].id
  subnet_id     = aws_subnet.public_subnet_1.id

  tags = {
    Name = "${var.vpc_name}-nat-gateway"
  }

  depends_on = [aws_internet_gateway.main_igw]
}

# 9. Bảng định tuyến Riêng tư (Private Route Table)
resource "aws_route_table" "private_rt" {
  vpc_id = aws_vpc.main_network.id

  tags = {
    Name = "${var.vpc_name}-private-rt"
  }
}

# 10. Tuyến đường đi Internet cho mạng riêng (Chỉ tạo khi bật NAT)
resource "aws_route" "private_internet_route" {
  count                  = var.enable_nat_gateway ? 1 : 0
  route_table_id         = aws_route_table.private_rt.id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = aws_nat_gateway.main_nat[0].id
}

# 11. Liên kết Route Table với Private Subnet
resource "aws_route_table_association" "private_assoc" {
  subnet_id      = aws_subnet.private_subnet_1.id
  route_table_id = aws_route_table.private_rt.id
}

# 12. VPC Flow Logs & CloudWatch Log Group (FinOps On-Demand)
resource "aws_cloudwatch_log_group" "vpc_flow_logs" {
  count             = var.enable_flow_logs ? 1 : 0
  name              = "/aws/vpc/flow-logs/${var.vpc_name}"
  retention_in_days = 7

  tags = {
    Name = "${var.vpc_name}-flow-logs"
  }
}

resource "aws_iam_role" "vpc_flow_logs_role" {
  count = var.enable_flow_logs ? 1 : 0
  name  = "${var.vpc_name}-flow-logs-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "vpc-flow-logs.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name = "${var.vpc_name}-flow-logs-role"
  }
}

resource "aws_iam_role_policy" "vpc_flow_logs_policy" {
  count = var.enable_flow_logs ? 1 : 0
  name  = "${var.vpc_name}-flow-logs-policy"
  role  = aws_iam_role.vpc_flow_logs_role[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams"
        ]
        Resource = [
          aws_cloudwatch_log_group.vpc_flow_logs[0].arn,
          "${aws_cloudwatch_log_group.vpc_flow_logs[0].arn}:*"
        ]
      }
    ]
  })
}

resource "aws_flow_log" "vpc_flow_log" {
  count                = var.enable_flow_logs ? 1 : 0
  iam_role_arn         = aws_iam_role.vpc_flow_logs_role[0].arn
  log_destination      = aws_cloudwatch_log_group.vpc_flow_logs[0].arn
  log_destination_type = "cloud-watch-logs"
  traffic_type         = "ALL"
  vpc_id               = aws_vpc.main_network.id

  tags = {
    Name = "${var.vpc_name}-vpc-flow-log"
  }
}
