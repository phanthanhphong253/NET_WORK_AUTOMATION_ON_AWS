# Custom IAM Policy: Terraform GitHub Actions OIDC Least-Privilege
# 
# Ngày soạn thảo: 31/10/2026
# Nguồn gốc: Phiên Party Mode (Code Review Crew) - Phân tích IAM OIDC hiện trạng
# Áp dụng cho: Role GitHubAction-Terraform-Role (OIDC với GitHub Actions)
#
# HƯỚNG DẪN ÁP DỤNG:
# 1. Vào AWS Console -> IAM -> Roles -> GitHubAction-Terraform-Role
# 2. Click "Add permissions" -> "Create inline policy" hoặc "Create managed policy"
# 3. Chọn tab JSON, paste nội dung file iam-policy-terraform-oidc.json bên dưới
# 4. Sau khi tạo xong, xóa 4 policy FullAccess cũ đi
#
# SAU KHI ÁP DỤNG (bước Wave B hoàn tất, tách bootstrap/):
# - Cân nhắc bổ sung thêm quyền cho EC2/VPC vào policy này
#   thay thế cho AmazonEC2FullAccess và AmazonVPCFullAccess.

## Tại sao phân quyền này là đủ?

Terraform với S3 Native Lock cần:
1. `s3:ListBucket` + `s3:GetBucketLocation` → để khởi tạo backend (terraform init)
2. `s3:GetObject` + `s3:PutObject` + `s3:DeleteObject` trên:
   - `terraform.tfstate` → đọc/ghi file state
   - `terraform.tfstate.tflock` → tạo/xóa file lock (S3 Native Locking, Terraform >= 1.10)

Các quyền DynamoDB cũ (GetItem, PutItem, DeleteItem) đã bị loại bỏ hoàn toàn.

