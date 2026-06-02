# ============================================================
# SECURITY GROUPS CONFIGURATION
# Quản lý các quy tắc tường lửa cho Web và App Server
# ============================================================

# 1. Security Group cho Web Server (Public Access)
resource "aws_security_group" "web_sg" {
  name        = "web-server-sg"
  description = "Cho phep traffic HTTP va SSH tu ngoai vao"
  vpc_id      = aws_vpc.main_network.id

  # Cho phép SSH (Port 22) 
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Cho phép HTTP (Port 80)
  ingress {
    from_port   = 80
    to_port     = 80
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

# 2. Security Group cho App Server (Internal Only)
resource "aws_security_group" "app_sg" {
  name        = "app-server-sg"
  description = "Chi cho phep SSH tu Web Server"
  vpc_id      = aws_vpc.main_network.id

  # Chỉ cho phép SSH TỪ CHÍNH Security Group của Web Server
  ingress {
    from_port       = 22
    to_port         = 22
    protocol        = "tcp"
    security_groups = [aws_security_group.web_sg.id]
  }

  # Cho phép ra ngoài (qua NAT) để cập nhật phần mềm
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
