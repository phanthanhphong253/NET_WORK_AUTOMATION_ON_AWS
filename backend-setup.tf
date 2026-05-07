# ============================================================
# BACKEND SETUP - Bootstrap file cho Remote State
# Chạy file này TRƯỚC khi cấu hình remote backend trong main.tf
# Mục đích: Tạo S3 Bucket và DynamoDB Table để lưu trữ Terraform State
# ============================================================

# -----------------------------------------------------------
# 1. S3 Bucket - Kho lưu trữ Terraform State file
# -----------------------------------------------------------
resource "aws_s3_bucket" "terraform_state" {
  bucket = "terraform-state-network-automation-dev"

  # Ngăn chặn việc xóa nhầm bucket có chứa state
  lifecycle {
    prevent_destroy = true
  }

  tags = {
    Name        = "terraform-state-network-automation-dev"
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
# 5. DynamoDB Table - Cơ chế khóa trạng thái (State Locking)
#    Ngăn chặn nhiều tiến trình ghi đồng thời vào state
# -----------------------------------------------------------
resource "aws_dynamodb_table" "terraform_lock" {
  name         = "terraform-lock-network-automation-dev"
  billing_mode = "PAY_PER_REQUEST" # Tiết kiệm chi phí cho Lab
  hash_key     = "LockID"          # Đây là Partition Key bắt buộc của Terraform

  attribute {
    name = "LockID"
    type = "S" # String
  }

  lifecycle {
    prevent_destroy = true
  }

  tags = {
    Name        = "terraform-lock-network-automation-dev"
    Purpose     = "Terraform State Locking"
    ManagedBy   = "Terraform"
    Environment = var.environment
  }
}

# -----------------------------------------------------------
# 6. Outputs để xác nhận tài nguyên backend đã được tạo
# -----------------------------------------------------------
output "backend_s3_bucket_name" {
  description = "Tên S3 Bucket lưu trữ Terraform State"
  value       = aws_s3_bucket.terraform_state.bucket
}

output "backend_s3_bucket_arn" {
  description = "ARN của S3 Bucket"
  value       = aws_s3_bucket.terraform_state.arn
}

output "backend_dynamodb_table_name" {
  description = "Tên DynamoDB Table cho State Locking"
  value       = aws_dynamodb_table.terraform_lock.name
}
