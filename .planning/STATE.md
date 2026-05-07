# Trạng thái dự án (Project State)

## Trạng thái hiện tại
- **Giai đoạn**: Milestone 3 — Phase 4 đang thực thi (Remote State & CI/CD).
- **Tiến độ**: Code Phase 4 đã hoàn thành và được commit. Đang chờ thực hiện các bước thủ công: Bootstrap Terraform, migrate state lên S3, cấu hình OIDC/IAM trên AWS và GitHub Secrets.

## Lịch sử quyết định
- **Decision 1**: Sử dụng Terraform để quản lý hạ tầng cho tính nhất quán.
- **Decision 2**: Tài liệu hóa bằng tiếng Việt để hỗ trợ người dùng bản địa.
- **Decision 3**: Triển khai NAT Gateway thay vì sử dụng Public IP cho App Server để tăng tính bảo mật.
- **Decision 4**: Quản lý Remote State Backend bằng chính Terraform thông qua file `backend-setup.tf`.
- **Decision 5**: Sử dụng OIDC cho xác thực AWS trong GitHub Actions để đảm bảo bảo mật tối đa.
- **Decision 6**: GitHub Actions CD job yêu cầu `environment: production` để có thể thêm lớp approval trước khi apply.

## Các bước thủ công còn lại (Phase 4)
1. `terraform apply` → tạo S3 + DynamoDB
2. Bỏ comment backend block trong `main.tf` → `terraform init` (migrate state)
3. Tạo OIDC Identity Provider trên AWS IAM
4. Tạo IAM Role `GitHubAction-Terraform-Role` với trust policy cho repo này
5. Thêm secret `AWS_ROLE_ARN` vào GitHub Repository Secrets
6. Tạo GitHub Environment `production`

## Các vấn đề đang mở
- Chi phí duy trì NAT Gateway (Cần lưu ý tắt tài nguyên khi không Lab).
- State sẽ được migrate lên S3 sau khi hoàn thành bước bootstrap.
