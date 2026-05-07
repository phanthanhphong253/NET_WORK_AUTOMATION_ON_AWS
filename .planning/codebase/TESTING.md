# Kiểm thử (Testing)

## Chiến lược xác minh

Hiện tại, việc kiểm thử chủ yếu là thủ công kết hợp với các lệnh kiểm tra của Terraform:
1. **Xác thực cấu hình**: Sử dụng `terraform fmt` và `terraform validate` để đảm bảo code đúng chuẩn và không có lỗi cú pháp.
2. **Xác thực hạ tầng**: `terraform plan` để xem trước các thay đổi trước khi thực hiện `terraform apply`.
3. **Kiểm tra kết nối thực tế**: 
   - Sử dụng `ssh` để truy cập Web Server qua IP công cộng.
   - Từ Web Server, thử `ssh` vào App Server trong mạng riêng tư.
4. **Xác thực dịch vụ**: Truy cập IP công cộng của Web Server qua trình duyệt để kiểm tra Apache.

## Kế hoạch tự động hóa (Phase 4)

Trong Phase 4, quy trình kiểm thử sẽ được tích hợp vào GitHub Actions:
- **Linting & Formatting**: Tự động chạy `terraform fmt -check` trên mỗi Pull Request.
- **Validation**: Tự động chạy `terraform validate`.
- **Infrastructure Preview**: Tự động tạo `terraform plan` và post kết quả vào comment của Pull Request để Reviewer kiểm tra.
- **Security Audit**: (Dự kiến) Tích hợp các công cụ như `tfsec` hoặc `checkov` để quét các lỗ hổng bảo mật trong file cấu hình.

