# ============================================================
# BOOTSTRAP - Khởi tạo S3 Backend cho Remote State
#
# ⚠️  QUAN TRỌNG: Chỉ chạy thư mục này MỘT LẦN DUY NHẤT để tạo S3 bucket.
#     Sau khi bucket đã tồn tại trên AWS, không cần chạy lại.
#     Thư mục hạ tầng chính (NET_WORK_AUTOMATION_ON_AWS/) chỉ sử dụng
#     bucket này thông qua backend "s3" trong main.tf, KHÔNG quản lý
#     lifecycle của bucket.
#
# Ngày tạo:    31/10/2026
# Nguồn gốc:  Tách từ NET_WORK_AUTOMATION_ON_AWS/backend-setup.tf
#             (Party Mode Code Review Crew - giải quyết Chicken-and-Egg)
# ============================================================

terraform {
  required_version = ">= 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Bootstrap dùng LOCAL STATE - không có remote backend ở đây!
  # File terraform.tfstate của thư mục này phải được lưu an toàn
  # (ví dụ: commit vào private repo hoặc giữ ở máy local bảo mật).
  backend "local" {}
}

provider "aws" {
  region = "ap-southeast-1"
}

# -----------------------------------------------------------
# 1. S3 Bucket - Kho lưu trữ Terraform State file
# -----------------------------------------------------------
resource "aws_s3_bucket" "terraform_state" {
  bucket = "terraform-state-network-automation"

  # ⚠️  prevent_destroy = true: BẢO VỆ TUYỆT ĐỐI - không bao giờ
  #     cho phép Terraform xóa bucket này (dù có chạy terraform destroy).
  lifecycle {
    prevent_destroy = true
  }

  tags = {
    Name        = "terraform-state-network-automation"
    Purpose     = "Terraform Remote State Storage"
    ManagedBy   = "Terraform"
    Environment = "shared"
    CreatedAt   = "2026-10-31"
  }
}

# -----------------------------------------------------------
# 2. Bật Versioning - Bảo vệ state file khỏi bị ghi đè/xóa
# -----------------------------------------------------------
resource "aws_s3_bucket_versioning" "terraform_state_versioning" {
  bucket = aws_s3_bucket.terraform_state.id

  versioning_configuration {
    status = "Enabled"
  }
}

# -----------------------------------------------------------
# 3. Mã hóa phía máy chủ (SSE-S3) - Bảo mật nội dung state
# -----------------------------------------------------------
resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state_sse" {
  bucket = aws_s3_bucket.terraform_state.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# -----------------------------------------------------------
# 4. Chặn mọi truy cập công cộng vào bucket
# -----------------------------------------------------------
resource "aws_s3_bucket_public_access_block" "terraform_state_public_access" {
  bucket = aws_s3_bucket.terraform_state.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# -----------------------------------------------------------
# 5. S3 Native Lock (Terraform >= 1.10 / chính thức 1.17)
# State locking quản lý trực tiếp qua file .tflock trên S3.
# Không cần DynamoDB table - đã loại bỏ hoàn toàn khỏi kiến trúc.
# -----------------------------------------------------------

# -----------------------------------------------------------
# Outputs
# -----------------------------------------------------------
output "backend_s3_bucket_name" {
  description = "Tên S3 Bucket lưu trữ Terraform State"
  value       = aws_s3_bucket.terraform_state.bucket
}

output "backend_s3_bucket_arn" {
  description = "ARN của S3 Bucket"
  value       = aws_s3_bucket.terraform_state.arn
}

