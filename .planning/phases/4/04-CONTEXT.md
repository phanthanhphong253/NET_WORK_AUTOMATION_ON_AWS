# Phase 4: Remote State và CI/CD Pipeline - Context

**Gathered:** 2026-05-06
**Status:** Ready for planning

<domain>
## Phase Boundary
Thiết lập quản lý trạng thái từ xa (Remote State) và quy trình tự động hóa triển khai (CI/CD) cho hạ tầng AWS Network Automation.

</domain>

<decisions>
## Implementation Decisions

### Backend Infrastructure (Remote State)
- **Quản lý bằng code**: Sử dụng Terraform để tạo S3 Bucket và DynamoDB Table thay vì tạo thủ công.
- **Tách biệt**: Tạo file `backend-setup.tf` riêng để quản lý các tài nguyên bootstrap này.
- **S3 Configuration**: Bật Versioning để bảo vệ state file khỏi việc ghi đè hoặc xóa nhầm.
- **DynamoDB Configuration**: Sử dụng Partition Key là `LockID` để hỗ trợ cơ chế khóa trạng thái (State Locking).
- **Migration**: Chạy init/apply cục bộ trước để tạo tài nguyên, sau đó cấu hình khối backend để migrate state.

### AWS Authentication (GitHub Actions)
- **Cơ chế**: Sử dụng OIDC (OpenID Connect). Không lưu trữ Access Key/Secret Key trong GitHub Secrets.
- **IAM Role**: Thiết lập IAM Role trên AWS có trust policy cho GitHub Repo này.

### CI/CD Workflow
- **Pipeline Type**: Toàn diện (bao gồm cả CI và CD).
- **CI Steps**: `terraform fmt`, `terraform validate`, `terraform plan`. Chạy trên mọi commit/PR.
- **CD Steps**: `terraform apply --auto-approve`. Chỉ chạy khi merge vào nhánh `main`.

</decisions>

<canonical_refs>
## Canonical References
- `main.tf` — Cấu trúc hạ tầng hiện tại.
- `variables.tf` — Các biến môi trường đang sử dụng.
- `.planning/ROADMAP.md` — Mục tiêu tổng quát của Phase 4.

</canonical_refs>

<specifics>
## Specific Ideas
- Sử dụng GitHub Action chính thức từ HashiCorp: `hashicorp/setup-terraform`.
- Cấu hình OIDC thông qua action `aws-actions/configure-aws-credentials`.

</specifics>

<deferred>
## Deferred Ideas
- Thiết lập nhiều môi trường (Staging/Production) sử dụng Terraform Workspaces (sẽ xem xét ở các phase sau).

</deferred>

---
*Phase: 04-remote-state-cicd*
*Context gathered: 2026-05-06*
