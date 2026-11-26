# ============================================================
# SECURITY GROUPS CONFIGURATION
# Quản lý các quy tắc tường lửa cho Web và App Server
# ============================================================

# Security Group for Web Server (Public Access)
resource "aws_security_group" "web_sg" {
  name        = "web-server-sg"
  description = "Allow inbound HTTP traffic and outbound management via SSM"
  vpc_id      = aws_vpc.main_network.id

  # Cho phép HTTP (Port 80)
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Cho phép HTTPS (Port 443) - Chống timeout khi trình duyệt tự động nâng cấp HTTPS
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  ingress {
  from_port   = 22
  to_port     = 22
  protocol    = "tcp"
  cidr_blocks = ["0.0.0.0/0"]
  }

  # Cho phép ra ngoài Internet (Egress(lối ra))
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1" # Tất cả các giao thức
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
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.vpc_name}-app-sg"
  }
}
