# 1. Khai báo Nhà cung cấp (Provider)
# Đây là bước kết nối máy tính của bạn với AWS Singapore
provider "aws" {
  region = var.aws_region # Gọi biến từ file variables.tf
}

# 2. Khởi tạo tài nguyên VPC (Mạng ảo riêng)

resource "aws_vpc" "main_network" {
  cidr_block           = var.vpc_cidr           # Sử dụng dải IP 10.0.0.0/16 từ biến
  enable_dns_hostnames = true                   # Cho phép các máy trong mạng có tên miền riêng
  enable_dns_support   = true                   # Hỗ trợ phân giải tên miền trong VPC

  # Gắn nhãn (Tagging) - Bước cực kỳ quan trọng để quản lý chuyên nghiệp
  tags = {
    Name        = var.vpc_name                  # Lấy tên mạng từ biến
    Environment = var.environment               # Ghi chú đây là môi trường Dev
    Project     = "Network-Automation-IaC"      # Tên đồ án 
    ManagedBy   = "Terraform"                   # Khẳng định tài nguyên này do Code quản lý
  }
}

# 3. Tạo một Subnet (Phân khu mạng) đầu tiên
resource "aws_subnet" "public_subnet_1" {
  vpc_id                  = aws_vpc.main_network.id # Kết nối Subnet này vào VPC vừa tạo ở trên
  cidr_block              = "10.0.1.0/24"           # Chia nhỏ dải IP (10.0.1.x)
  map_public_ip_on_launch = true                    # Tự động cấp IP công cộng cho các máy trong khu này
  availability_zone       = "ap-southeast-1a"       # Đặt tại phân khu A của Singapore

  tags = {
    Name = "${var.vpc_name}-public-subnet"         # Cách viết nối chuỗi để tạo tên tự động
  }
}

#--------------------------------------------------------------------------------------------------------

# 1. Tạo Internet Gateway (Cổng kết nối Internet)
resource "aws_internet_gateway" "main_igw" {
  vpc_id = aws_vpc.main_network.id

  tags = {
    Name = "${var.vpc_name}-igw"
  }
}

# 2. Tạo Route Table (Bảng định tuyến)
resource "aws_route_table" "public_rt" {
  vpc_id = aws_vpc.main_network.id

  route {
    cidr_block = "0.0.0.0/0" # Cho phép mọi traffic đi ra...
    gateway_id = aws_internet_gateway.main_igw.id # ...thông qua cổng IGW vừa tạo
  }

  tags = {
    Name = "${var.vpc_name}-public-rt"
  }
}

# 3. Liên kết Route Table với Subnet (Để Subnet thực sự trở thành "Public")
resource "aws_route_table_association" "public_assoc" {
  subnet_id      = aws_subnet.public_subnet_1.id
  route_table_id = aws_route_table.public_rt.id
}

#--------------------------------------------------------------------------------------------------------

# Tạo Security Group cho Web Server
resource "aws_security_group" "web_sg" {
  name        = "web-server-sg"
  description = "Cho phep traffic HTTP va SSH"
  vpc_id      = aws_vpc.main_network.id

  # 1. Cho phép SSH (Port 22)
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"] # Lưu ý: Trong thực tế nên giới hạn IP cá nhân
  }

  # 2. Cho phép HTTP (Port 80) - Để người dùng truy cập Web
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # 3. Cho phép ra ngoài Internet (Egress)
  # Rất quan trọng để máy chủ có thể tải cập nhật, cài đặt phần mềm
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1" # Cho phép tất cả các giao thức
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.vpc_name}-web-sg"
  }
}

#--------------------------------------------------------------------------------------------------------

# 1. Tìm ID của Image (AMI) mới nhất của Amazon Linux 2023
data "aws_ami" "amazon_linux_2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

# 2. Khởi tạo máy chủ EC2 Web Instance
resource "aws_instance" "web_server" {
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = "t3.micro" # Loại máy nhỏ, phù hợp Lab

  # Gắn vào Subnet và Security Group chúng ta đã tạo trước đó
  subnet_id              = aws_subnet.public_subnet_1.id
  vpc_security_group_ids = [aws_security_group.web_sg.id]
  
  # Chìa khóa để truy cập (Thay "automation-key" bằng tên bạn vừa tạo trên Console)
  key_name = "automation-key"

  # Tự động thực thi lệnh khi máy vừa khởi động (User Data)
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