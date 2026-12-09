# ============================================================
# SECURITY GROUPS CONFIGURATION
# Quản lý các quy tắc tường lửa cho Web và App Server
# ============================================================

# Security Group for Web Server (Public Access)
resource "aws_security_group" "web_sg" {
  name        = "web-server-sg"
  description = "Allow inbound HTTP/HTTPS traffic and outbound management via SSM"
  vpc_id      = aws_vpc.main_network.id

  # Cho phép HTTP (Port 80)
  ingress {
    description = "Allow public HTTP traffic to web showcase"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    #trivy:ignore:AVD-AWS-0107
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Cho phép HTTPS (Port 443) - Chống timeout khi trình duyệt tự động nâng cấp HTTPS
  ingress {
    description = "Allow public HTTPS traffic to web showcase"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    #trivy:ignore:AVD-AWS-0107
    cidr_blocks = ["0.0.0.0/0"]
  }
  # test sự cố port 22
  #--------------------------------------------
    ingress {
    description = "Allow public HTTPS traffic to web showcase"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    #trivy:ignore:AVD-AWS-0107
    cidr_blocks = ["0.0.0.0/0"]
  }
  #-------------------------------------------
  # Cho phép ra ngoài Internet (Egress) cho OS packages và AWS SSM
  egress {
    description = "Allow outbound traffic for OS updates and AWS SSM API"
    from_port   = 0
    to_port     = 0
    protocol    = "-1" # Tất cả các giao thức
    #trivy:ignore:AVD-AWS-0104
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.vpc_name}-web-sg"
  }
}

# 2. Security Group cho App Server (Internal Only - Zero Trust)
resource "aws_security_group" "app_sg" {
  name        = "app-server-sg"
  description = "No inbound traffic - managed securely via AWS Systems Manager (SSM)"
  vpc_id      = aws_vpc.main_network.id

  # Cho phép ra ngoài (qua NAT) để cập nhật phần mềm và giao tiếp dịch vụ AWS (SSM)
  egress {
    description = "Allow outbound traffic via NAT Gateway for AWS SSM and patches"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    #trivy:ignore:AVD-AWS-0104
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.vpc_name}-app-sg"
  }
}
