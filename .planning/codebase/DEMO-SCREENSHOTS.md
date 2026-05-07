# 📸 Hướng dẫn Chụp Screenshot — Báo cáo Hội đồng

> Tài liệu này ghi lại các **mốc quan trọng cần chụp màn hình** để minh chứng
> cho quá trình triển khai và kết quả của đồ án trước hội đồng phản biện.

---

## 🏁 MILESTONE 1 — Hạ tầng cơ bản (Phase 1 & 2)

### [M1-01] Terraform Apply thành công lần đầu
- **Chụp:** Terminal hiển thị `Apply complete! Resources: X added`
- **Nơi chụp:** PowerShell / Terminal sau khi chạy `terraform apply`
- **Ý nghĩa:** Chứng minh IaC hoạt động — hạ tầng được tạo 100% bằng code

### [M1-02] VPC trên AWS Console
- **Chụp:** AWS Console → VPC → Your VPCs → Thấy `My-Automation-Network`
- **Ý nghĩa:** Xác nhận mạng ảo đã được tạo đúng CIDR `10.0.0.0/16`

### [M1-03] EC2 Web Server đang chạy
- **Chụp:** AWS Console → EC2 → Instances → Instance `web-server` trạng thái `Running`
- **Cần thấy:** Public IP, Instance type `t3.micro`, Subnet `public`

### [M1-04] Trang web Apache hoạt động
- **Chụp:** Trình duyệt truy cập `http://<Public-IP>` hiển thị `Hello - Automation AWS`
- **Ý nghĩa:** Minh chứng User Data script chạy tự động khi EC2 khởi động

---

## 🔐 MILESTONE 2 — Bảo mật & Phân tách mạng (Phase 3)

### [M2-01] Sơ đồ mạng trên VPC Console
- **Chụp:** AWS Console → VPC → Resource Map (tab) → Thấy toàn bộ sơ đồ VPC
- **Cần thấy:** Public Subnet, Private Subnet, IGW, NAT Gateway kết nối nhau

### [M2-02] NAT Gateway Active
- **Chụp:** AWS Console → VPC → NAT Gateways → Status `Available`
- **Ý nghĩa:** App Server trong Private Subnet đi internet qua NAT mà không lộ IP

### [M2-03] App Server trong Private Subnet
- **Chụp:** EC2 Console → `app-server` → Tab Networking → **Không có Public IP**
- **Ý nghĩa:** Chứng minh App Server hoàn toàn ẩn khỏi Internet

### [M2-04] Security Group Rules
- **Chụp:** EC2 Console → `app-server` → Security → `app-server-sg` → Inbound rules
- **Cần thấy:** Chỉ có SSH (22) từ `web-server-sg` — KHÔNG có `0.0.0.0/0`
- **Ý nghĩa:** Minh chứng kiến trúc bảo mật đa lớp

### [M2-05] SSH Jump Box thành công
- **Chụp:** Terminal — SSH vào Web Server, rồi từ đó SSH tiếp vào App Server
- **Command mẫu:**
  ```bash
  # Bước 1: SSH vào Web Server
  ssh -i automation-key.pem ec2-user@<Web-Public-IP>

  # Bước 2: Từ Web Server SSH vào App Server
  ssh -i automation-key.pem ec2-user@<App-Private-IP>
  ```
- **Ý nghĩa:** Chứng minh chỉ có thể vào App Server qua Web Server (Jump Box)

---

## ☁️ MILESTONE 3 — Remote State & CI/CD (Phase 4)

### [M3-01] S3 Bucket chứa State File
- **Chụp:** AWS Console → S3 → `terraform-state-network-automation` → Thấy file `terraform.tfstate`
- **Ý nghĩa:** State không còn lưu cục bộ, an toàn trên cloud

### [M3-02] S3 Versioning đang bật
- **Chụp:** S3 Bucket → Properties → Bucket Versioning: **Enabled**
- **Ý nghĩa:** Mọi thay đổi state đều được lưu lịch sử, có thể rollback

### [M3-03] DynamoDB State Locking
- **Chụp:** AWS Console → DynamoDB → Tables → `terraform-lock-network-automation`
- **Ý nghĩa:** Chứng minh cơ chế khóa ngăn chặn ghi đè đồng thời

### [M3-04] OIDC Identity Provider
- **Chụp:** AWS Console → IAM → Identity providers → `token.actions.githubusercontent.com`
- **Ý nghĩa:** GitHub xác thực với AWS không cần Access Key

### [M3-05] IAM Role cho GitHub Actions
- **Chụp:** IAM → Roles → `GitHubAction-Terraform-Role` → Tab Trust relationships
- **Cần thấy:** Trust policy giới hạn đúng GitHub repo của bạn

### [M3-06] CI Pipeline chạy trên Pull Request ⭐
- **Chụp:** GitHub → Pull Requests → tab Checks → Thấy `CI - Validate & Plan` ✅
- **Ý nghĩa:** Tự động kiểm tra code mỗi khi có thay đổi — không cần chạy tay

### [M3-07] Plan kết quả được post vào PR Comment ⭐
- **Chụp:** GitHub PR → Comment từ bot hiển thị `terraform plan` output
- **Ý nghĩa:** Reviewer có thể thấy hạ tầng thay đổi gì trước khi merge

### [M3-08] CD Pipeline Apply thành công ⭐
- **Chụp:** GitHub → Actions → Workflow run `CD - Apply to AWS` → Status: ✅ Success
- **Ý nghĩa:** Merge code = tự động triển khai — Zero manual deployment

---

## 💡 Gợi ý thứ tự trình bày cho Hội đồng

```
1. Giới thiệu kiến trúc (dùng ARCHITECTURE.md diagram)
2. Demo: terraform apply → [M1-01]
3. Show hạ tầng trên AWS Console → [M1-02], [M1-03]
4. Demo truy cập web → [M1-04]
5. Giải thích bảo mật → [M2-03], [M2-04]
6. Demo SSH Jump Box → [M2-05]
7. Show Remote State → [M3-01], [M3-02]
8. Demo CI/CD pipeline → [M3-06], [M3-07], [M3-08]
```

> [!TIP]
> Nên chuẩn bị sẵn các tab AWS Console và GitHub trước khi báo cáo.
> Đánh dấu ⭐ là các screenshot quan trọng nhất — bắt buộc phải có.
