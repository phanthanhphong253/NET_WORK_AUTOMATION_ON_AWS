# Tích hợp (Integrations)

## Dịch vụ bên ngoài (External Services)

- **AWS (Amazon Web Services)**:
  - **IAM**: Sử dụng để xác thực và cấp quyền cho người dùng và các dịch vụ.
  - **EC2 API**: Quản lý các máy chủ ảo (Web và App server).
  - **VPC API**: Quản lý hạ tầng mạng ảo.
  - **S3**: Lưu trữ Terraform State file một cách an toàn và có versioning (Phase 4).
  - **DynamoDB**: Cung cấp cơ chế State Locking để ngăn chặn việc ghi đồng thời (Phase 4).

## Công cụ phát triển (Dev Tools)

- **Terraform CLI**: Công cụ Infrastructure as Code chính.
- **GitHub Actions**: Tự động hóa Pipeline CI/CD (Phase 4).
  - **OIDC (OpenID Connect)**: Cơ chế xác thực bảo mật giữa GitHub và AWS mà không cần lưu trữ Access Keys lâu dài.
- **Visual Studio Code**: IDE chính với các extension Terraform để phát triển.

