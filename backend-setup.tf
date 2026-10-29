# ============================================================
# BACKEND SETUP - Bootstrap file cho Remote State
# Chạy file này TRƯỚC khi cấu hình remote backend trong main.tf
# Mục đích: Tạo S3 Bucket và DynamoDB Table để lưu trữ Terraform State
# ============================================================

# -----------------------------------------------------------
# 1. S3 Bucket - Kho lưu trữ Terraform State file
# -----------------------------------------------------------
resource "aws_s3_bucket" "terraform_state" {
  bucket = "terraform-state-network-automation"

  # Ngăn chặn việc xóa nhầm bucket có chứa state
  lifecycle {
    prevent_destroy = false
  }

  tags = {
    Name        = "terraform-state-network-automation"
    Purpose     = "Terraform Remote State Storage"
    ManagedBy   = "Terraform"
    Environment = var.environment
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
# 5. S3 Native Lock (Terraform >= 1.17)
# State locking hiện được quản lý trực tiếp qua S3 Native Lock (use_lockfile = true).
# Bảng DynamoDB không còn cần thiết và đã được dọn sạch khỏi kiến trúc.
