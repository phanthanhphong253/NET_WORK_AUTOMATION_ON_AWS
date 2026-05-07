# Phase 4: Remote State & CI/CD - Patterns

## 1. Terraform Structure & Injection
- **Flat Structure**: Hiện tại các file terraform (`main.tf`, `variables.tf`, `outputs.tf`) nằm ở thư mục gốc.
- **Bootstrap Pattern**: 
  - Tạo một file `backend-setup.tf` tạm thời để khởi tạo S3 và DynamoDB.
  - Sử dụng state cục bộ cho bước này.
  - Sau khi tài nguyên sẵn sàng, cấu hình block `terraform { backend "s3" { ... } }` vào `main.tf`.
  - Chạy `terraform init -migrate-state` để đẩy state lên S3.

## 2. Naming Conventions
- **Resource Naming**: Tuân thủ format `aws_<resource_type>.<logic_name>`.
- **Project Identifiers**: Sử dụng tag `Project = "Network-Automation-IaC"` cho mọi tài nguyên.
- **Backend Resources**:
  - S3 Bucket: `terraform-state-network-automation`.
  - DynamoDB Table: `terraform-lock-network-automation`.
- **IAM/OIDC**: Role cho GitHub Actions nên có tên `github-actions-terraform-role`.

## 3. Documentation & Pipeline
- **Planning Files**: Nằm trong `.planning/phases/4/` với tiền tố `04-`.
- **GitHub Workflow**: File `.github/workflows/terraform.yml` sẽ chia làm 2 job: `plan` (chạy trên PR/Push) và `apply` (chạy trên merge main).
- **Security**: Sử dụng `permissions: id-token: write` và `contents: read` cho OIDC.
