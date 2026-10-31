#!/usr/bin/env bash
# ============================================================
# SCRIPT: Gỡ bỏ S3 backend resources khỏi state thư mục chính
#
# Mục đích: Sau khi di chuyển backend-setup.tf sang bootstrap/,
#           phải gỡ bỏ các resource S3 ra khỏi state của thư mục
#           NET_WORK_AUTOMATION_ON_AWS/ để Terraform không cố xóa
#           S3 bucket khi chạy plan/apply/destroy.
#
# Lưu ý:   Lệnh này KHÔNG xóa bucket trên AWS thật.
#           Nó chỉ "quên" đi resource trong local state tracking.
#
# Ngày tạo: 31/10/2026
# Chạy TẠI: NET_WORK_AUTOMATION_ON_AWS/
# ============================================================

set -euo pipefail

echo "=================================================="
echo "  BƯỚC 0: Tạo snapshot state dự phòng trước"
echo "=================================================="
aws s3 cp \
  s3://terraform-state-network-automation/network-automation/terraform.tfstate \
  ./backup-pre-bootstrap-$(date +%Y%m%d-%H%M%S).tfstate

echo "✅ Snapshot đã được tạo tại thư mục hiện hành."

echo ""
echo "=================================================="
echo "  BƯỚC 1: Gỡ S3 resources khỏi state"
echo "=================================================="

terraform state rm aws_s3_bucket.terraform_state
terraform state rm aws_s3_bucket_versioning.terraform_state_versioning
terraform state rm aws_s3_bucket_server_side_encryption_configuration.terraform_state_sse
terraform state rm aws_s3_bucket_public_access_block.terraform_state_public_access

echo ""
echo "✅ Đã gỡ xong 4 resources S3 khỏi state."

echo ""
echo "=================================================="
echo "  BƯỚC 2: Kiểm chứng - terraform plan"
echo "  Kết quả PHẢI KHÔNG có plan xóa bucket S3 nào!"
echo "=================================================="
terraform plan -no-color | tail -20

echo ""
echo "🎉 HOÀN TẤT! S3 bucket giờ do bootstrap/ quản lý."
echo "   Thư mục chính không còn quyền xóa bucket nữa."

