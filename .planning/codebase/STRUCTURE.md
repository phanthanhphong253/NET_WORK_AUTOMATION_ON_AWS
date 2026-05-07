# Cấu trúc (Structure)

## Bố cục tệp tin
- `/`: Gốc của dự án.
    - `main.tf`: Tệp cấu hình chính chứa định nghĩa của các tài nguyên AWS (VPC, Subnet, EC2).
    - `variables.tf`: Định nghĩa các biến đầu vào để tham số hóa hạ tầng.
    - `outputs.tf`: Định nghĩa các giá trị đầu ra (IP, ID tài nguyên).
    - `terraform.tfvars`: Các giá trị biến cụ thể (không nên commit nếu chứa bí mật).
    - `backend-setup.tf`: (Mới - Phase 4) Khởi tạo S3 và DynamoDB cho Remote State.
    - `automation-key.pem`: Khóa riêng SSH để truy cập máy chủ (Lưu ý bảo mật).
    - `.planning/`: Tài liệu về quy trình GSD và bản đồ mã nguồn.
    - `.github/workflows/`: (Mới - Phase 4) Chứa các file định nghĩa CI/CD pipeline.
    - `.terraform/`: Thư mục tạm chứa provider và cấu hình backend.
    - `terraform.tfstate`: Trạng thái hạ tầng (Sẽ chuyển lên S3 trong Phase 4).

## Nhóm logic
- **Mã nguồn hạ tầng**: `main.tf`, `variables.tf`, `outputs.tf`, `backend-setup.tf`.
- **Tự động hóa**: `.github/workflows/`.
- **Quản trị dự án**: `.planning/`.
- **Dữ liệu nhạy cảm**: `automation-key.pem`, `terraform.tfvars`, `terraform.tfstate`.

