# ============================================================
# BACKEND SETUP - ĐÃ ĐƯỢC TÁCH RA THƯ MỤC BOOTSTRAP/
#
# File backend-setup.tf (tạo S3 Bucket) đã được di chuyển sang:
#   bootstrap/main.tf
#
# Lý do: Giải quyết vấn đề "Chicken-and-Egg" - tách biệt hoàn toàn
# việc khởi tạo S3 Backend (chạy 1 lần) với việc quản lý hạ tầng
# mạng (chạy thường xuyên qua CI/CD).
#
# Ngày thực hiện: 31/10/2026
# Nguồn gốc: Party Mode Code Review Crew
# Ref: .planning/phase2_aiops_auto_iac/PLAN_OPTIMIZE_BOOTSTRAP_IAM.md
# ============================================================
