# Bootstrap & Remote State Backend Setup

Thư mục này chứa mã nguồn Terraform để khởi tạo hạ tầng lưu trữ trạng thái (**S3 Remote State Backend**) cho dự án.

> ⚠️ **LƯU Ý:** Chỉ thực thi thư mục này **MỘT LẦN DUY NHẤT** khi thiết lập dự án mới trên tài khoản AWS. Không dùng cho quy trình CI/CD định kỳ.

---

## 📁 Cấu Trúc Thư Mục

- **`main.tf`**: Khai báo S3 Bucket lưu state (`prevent_destroy = true`), cấu hình mã hóa SSE-AES256, versioning và block public access. Sử dụng **local backend** để cô lập hoàn toàn.
- **`iam-policy-terraform-oidc.json`**: Mẫu IAM Policy (Least-Privilege) cấu hình cho Role OIDC GitHub Actions, bao gồm quyền quản lý S3 State, S3 Lockfile (`.tflock`) và các quyền tối thiểu cho EC2/VPC.

---

## 🚀 Hướng Dẫn Sử Dụng

### 1. Khởi tạo S3 State Bucket (Chạy Local)
```bash
cd bootstrap
terraform init
terraform apply
```

### 2. Cấu hình IAM Role OIDC trên AWS Console
1. Truy cập **AWS Console** -> **IAM** -> **Roles** -> chọn Role dùng cho GitHub Actions (`GitHubAction-Terraform-Role`).
2. Gắn policy từ file `iam-policy-terraform-oidc.json`.
3. Gỡ bỏ quyền `AmazonDynamoDBFullAccess` (do dự án đã chuyển hẳn sang cơ chế S3 Native Lock).
