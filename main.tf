# ============================================================
# Cấu hình Remote Backend (S3 + DynamoDB)
# Terraform sẽ lưu state file lên S3 thay vì máy cục bộ.
# QUAN TRỌNG: Chỉ bỏ comment khối này SAU KHI đã chạy
#             terraform apply từ backend-setup.tf thành công.
# ============================================================
# terraform {
#   backend "s3" {
#     bucket         = "terraform-state-network-automation"
#     key            = "network-automation/terraform.tfstate"
#     region         = "ap-southeast-1"
#     dynamodb_table = "terraform-lock-network-automation"
#     encrypt        = true
#   }
# }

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

# 4. Tạo Subnet riêng tư (Private Subnet)
resource "aws_subnet" "private_subnet_1" {
  vpc_id                  = aws_vpc.main_network.id
  cidr_block              = "10.0.2.0/24"           # Dải IP riêng tư
  map_public_ip_on_launch = false                   # KHÔNG cấp IP công cộng
  availability_zone       = "ap-southeast-1a"       # Cùng Zone với Public

  tags = {
    Name = "${var.vpc_name}-private-subnet"         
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

# 4. Tạo Elastic IP cho NAT Gateway
resource "aws_eip" "nat_eip" {
  domain = "vpc"
  
  tags = {
    Name = "${var.vpc_name}-nat-eip"
  }
}

# 5. Tạo NAT Gateway tại Public Subnet
resource "aws_nat_gateway" "main_nat" {
  allocation_id = aws_eip.nat_eip.id
  subnet_id     = aws_subnet.public_subnet_1.id # Bắt buộc nằm ở mạng công cộng

  tags = {
    Name = "${var.vpc_name}-nat-gateway"
  }
  
  # Đảm bảo IGW được tạo trước NAT Gateway
  depends_on = [aws_internet_gateway.main_igw]
}

# 6. Tạo Route Table cho mạng riêng tư
resource "aws_route_table" "private_rt" {
  vpc_id = aws_vpc.main_network.id

  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.main_nat.id # Trỏ đi internet qua NAT
  }

  tags = {
    Name = "${var.vpc_name}-private-rt"
  }
}

# 7. Liên kết Private Route Table với Private Subnet
resource "aws_route_table_association" "private_assoc" {
  subnet_id      = aws_subnet.private_subnet_1.id
  route_table_id = aws_route_table.private_rt.id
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

# Tạo Security Group cho App Server (Trong vùng an toàn)
resource "aws_security_group" "app_sg" {
  name        = "app-server-sg"
  description = "Cho phep SSH tu Web Server SG"
  vpc_id      = aws_vpc.main_network.id

  # 1. Chỉ cho phép SSH TỪ CHÍNH máy chủ Web
  ingress {
    from_port       = 22
    to_port         = 22
    protocol        = "tcp"
    security_groups = [aws_security_group.web_sg.id] # Rất quan trọng!
  }

  # 2. Định tuyến ra ngoài tải dữ liệu băng NAT Gateway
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

# Khởi tạo máy chủ EC2 App Instance (Nằm trong vùng Private)
resource "aws_instance" "app_server" {
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = "t3.micro"

  # Đặt vào trong Private Subnet
  subnet_id              = aws_subnet.private_subnet_1.id
  vpc_security_group_ids = [aws_security_group.app_sg.id]
  
  key_name = "automation-key"

  tags = {
    Name        = "${var.vpc_name}-app-server"
    Environment = var.environment
  }
}
