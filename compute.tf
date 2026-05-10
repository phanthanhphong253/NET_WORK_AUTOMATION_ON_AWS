# ============================================================
# COMPUTE RESOURCES (EC2 INSTANCES)
# Quản lý các máy chủ ảo và cấu hình khởi chạy
# ============================================================

# 1. Lấy thông tin Image Amazon Linux 2023 mới nhất
data "aws_ami" "amazon_linux_2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

# 2. Khởi tạo máy chủ Web (Chỉ tạo khi enable_instances = true)
resource "aws_instance" "web_server" {
  count         = var.enable_instances ? 1 : 0
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = "t3.micro"

  subnet_id              = aws_subnet.public_subnet_1.id
  vpc_security_group_ids = [aws_security_group.web_sg.id]
  
  key_name = "automation-key"

  # User Data: Tự động cài đặt Apache khi khởi động
  user_data = <<-EOF
              #!/bin/bash
              dnf update -y
              dnf install -y httpd
              systemctl start httpd
              systemctl enable httpd
              echo "<h1>Hello - Automation AWS</h1>" > /var/www/html/index.html
              EOF

  tags = {
    Name        = "${var.vpc_name}-web-server"
    Environment = var.environment
  }
}

# 3. Khởi tạo máy chủ App (Chỉ tạo khi enable_instances = true)
resource "aws_instance" "app_server" {
  count         = var.enable_instances ? 1 : 0
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = "t3.micro"

  subnet_id              = aws_subnet.private_subnet_1.id
  vpc_security_group_ids = [aws_security_group.app_sg.id]
  
  key_name = "automation-key"

  tags = {
    Name        = "${var.vpc_name}-app-server"
    Environment = var.environment
  }
}
