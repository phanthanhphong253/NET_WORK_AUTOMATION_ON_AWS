# Trạng thái dự án (Project State)

## Trạng thái hiện tại
- **Giai đoạn**: Milestone 3 - Lập kế hoạch cho Phase 4 (Remote State & CI/CD).
- **Tiến độ**: Đã hoàn thành chốt ngữ cảnh (Context) cho Phase 4. Chuẩn bị lập kế hoạch chi tiết cho Remote Backend và GitHub Actions OIDC.

## Lịch sử quyết định
- **Decision 1**: Sử dụng Terraform để quản lý hạ tầng cho tính nhất quán.
- **Decision 2**: Tài liệu hóa bằng tiếng Việt để hỗ trợ người dùng bản địa.
- **Decision 3**: Triển khai NAT Gateway thay vì sử dụng Public IP cho App Server để tăng tính bảo mật.
- **Decision 4**: Quản lý Remote State Backend bằng chính Terraform thông qua file `backend-setup.tf`.
- **Decision 5**: Sử dụng OIDC cho xác thực AWS trong GitHub Actions để đảm bảo bảo mật tối đa.


## Các vấn đề đang mở
- Chi phí duy trì NAT Gateway (Cần lưu ý tắt tài nguyên khi không Lab).
- State hiện tại vẫn đang lưu cục bộ.
