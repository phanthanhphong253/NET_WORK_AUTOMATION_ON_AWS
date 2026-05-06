# Phase 4 Research: Remote State & CI/CD Pipeline

**Phase:** 4
**Topic:** Remote State (S3/DynamoDB) and GitHub Actions OIDC

## 1. Terraform S3 Backend
Lưu trữ trạng thái (state) trên đám mây để hỗ trợ làm việc nhóm và pipeline.

### S3 Bucket Requirements
- **Versioning**: Bắt buộc bật (`Enabled`). Giúp khôi phục state file nếu bị hỏng.
- **Encryption**: Bật mã hóa mặc định (`SSE-S3`) để bảo vệ dữ liệu nhạy cảm.
- **Access Control**: Chặn truy cập công cộng (Block all public access).

### DynamoDB Table Requirements
- **Purpose**: Hỗ trợ State Locking, ngăn chặn tình trạng "race condition" (nhiều tiến trình ghi cùng lúc).
- **Partition Key**: Phải đặt tên chính xác là `LockID` (kiểu `String`).

### Migration Flow
1. Cấu hình block `terraform { backend "s3" {...} }`.
2. Chạy `terraform init`.
3. Xác nhận "yes" khi Terraform hỏi về việc copy state hiện tại lên backend mới.

## 2. GitHub OIDC with AWS
Cơ chế xác thực hiện đại không cần lưu Access Key/Secret Key trong GitHub Secrets.

### Identity Provider (IdP)
- **Issuer URL**: `https://token.actions.githubusercontent.com`
- **Audience**: `sts.amazonaws.com`

### IAM Role & Trust Policy
Mẫu Trust Policy cho phép GitHub Repo truy cập:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:OWNER/REPO:*"
        },
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        }
      }
    }
  ]
}
```

## 3. GitHub Actions Workflow Best Practices
Cấu trúc pipeline tiêu chuẩn cho Terraform.

### Required Permissions
```yaml
permissions:
  id-token: write # Bắt buộc cho OIDC
  contents: read  # Bắt buộc để checkout code
```

### Key Workflow Steps
1. **Checkout**: `actions/checkout@v4`.
2. **Setup AWS Credentials**: `aws-actions/configure-aws-credentials@v4` sử dụng OIDC Role ARN.
3. **Setup Terraform**: `hashicorp/setup-terraform@v3`.
4. **Validation**: `terraform fmt`, `terraform validate`.
5. **Preview**: `terraform plan`.
6. **Deploy**: `terraform apply --auto-approve` (Chỉ trên nhánh `main`).

## 4. Security Recommendations
- Sử dụng **Least Privilege** cho IAM Role. Chỉ cấp quyền cho các dịch vụ cần thiết (VPC, EC2, S3, DynamoDB).
- Sử dụng GitHub **Environments** để bảo vệ việc triển khai production (cần approve).
