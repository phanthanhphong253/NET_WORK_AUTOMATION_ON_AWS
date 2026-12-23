# ============================================================
# COMPUTE RESOURCES (EC2 INSTANCES)
# Quản lý các máy chủ ảo và cấu hình khởi chạy
# ============================================================

# 1. Lấy thông tin Image Amazon Linux 2023 mới nhất
data "aws_ami" "amazon_linux_2023" {
  most_recent = true
  owners      = ["amazon"]

  # "al2023-ami-2023.*" chỉ khớp bản chuẩn (có sẵn SSM Agent),
  # loại các bản "al2023-ami-minimal-*" và "al2023-ami-ecs-*"
  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-x86_64"]
  }
}

# 1.1 IAM Role & Instance Profile cho AWS Systems Manager (SSM)
resource "aws_iam_role" "ec2_ssm_role" {
  name = "${var.vpc_name}-ec2-ssm-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name        = "${var.vpc_name}-ec2-ssm-role"
    Environment = var.environment
  }
}

resource "aws_iam_role_policy_attachment" "ssm_managed_instance_core" {
  role       = aws_iam_role.ec2_ssm_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "ec2_ssm_profile" {
  name = "${var.vpc_name}-ec2-ssm-profile"
  role = aws_iam_role.ec2_ssm_role.name

  tags = {
    Name        = "${var.vpc_name}-ec2-ssm-profile"
    Environment = var.environment
  }
}

# 2. Khởi tạo máy chủ Web (Chỉ tạo khi enable_instances = true)
resource "aws_instance" "web_server" {
  count         = var.enable_instances ? 1 : 0
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = var.web_instance_type

  subnet_id                   = aws_subnet.public_subnet_1.id
  vpc_security_group_ids      = [aws_security_group.web_sg.id]
  associate_public_ip_address = true

  # Nâng cấp bảo mật: IMDSv2 
  metadata_options {
    http_tokens = "required"
  }

  iam_instance_profile = aws_iam_instance_profile.ec2_ssm_profile.name

  # Nâng cấp lưu trữ: gp3 + mã hóa EBS
  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  # User Data: Cài đặt Apache và Dashboard UI
  user_data_base64 = base64gzip(templatefile("${path.module}/templates/user_data.tftpl", {
    vpc_name    = var.vpc_name
    environment = var.environment
    infra_info = jsonencode({ #truyền dữ liệu từ Terraform vào user_data
      vpc_name            = aws_vpc.main_network.tags["Name"]
      vpc_id              = aws_vpc.main_network.id
      public_subnet_name  = "${var.vpc_name}-public-subnet"
      public_subnet_id    = aws_subnet.public_subnet_1.id
      private_subnet_name = "${var.vpc_name}-private-subnet"
      private_subnet_id   = aws_subnet.private_subnet_1.id
      instance_type       = var.web_instance_type
      az                  = aws_subnet.public_subnet_1.availability_zone
    })
  }))

  user_data_replace_on_change = true

  tags = {
    Name        = "${var.vpc_name}-web-server"
    Environment = var.environment
  }
}

# 3. Khởi tạo máy chủ App (Chỉ tạo khi enable_instances = true)
resource "aws_instance" "app_server" {
  count         = var.enable_instances ? 1 : 0
  ami           = data.aws_ami.amazon_linux_2023.id
  instance_type = var.app_instance_type

  subnet_id              = aws_subnet.private_subnet_1.id
  vpc_security_group_ids = [aws_security_group.app_sg.id]

  # Nâng cấp bảo mật: IMDSv2
  metadata_options {
    http_tokens = "required"
  }

  iam_instance_profile = aws_iam_instance_profile.ec2_ssm_profile.name

  root_block_device {
    volume_type = "gp3"
    volume_size = 30
    encrypted   = true
  }

  tags = {
    Name        = "${var.vpc_name}-app-server"
    Environment = var.environment
  }
}
