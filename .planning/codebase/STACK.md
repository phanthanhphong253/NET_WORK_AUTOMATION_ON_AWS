# Công nghệ sử dụng (Tech Stack)

## Hạ tầng (Infrastructure)
- **Terraform**: Công cụ Infrastructure as Code (IaC) để quản lý tài nguyên AWS.
- **AWS (Amazon Web Services)**: Nền tảng đám mây chính.

## Mạng (Networking)
- **Amazon VPC**: Mạng ảo riêng biệt (10.0.0.0/16).
- **Public Subnet**: Dành cho các tài nguyên có thể truy cập từ Internet (10.0.1.0/24).
- **Private Subnet**: Dành cho các tài nguyên nội bộ, không có IP công cộng (10.0.2.0/24).
- **Internet Gateway (IGW)**: Cho phép VPC giao tiếp với Internet.
- **NAT Gateway**: Cho phép tài nguyên trong Private Subnet truy cập Internet nhưng ngăn chặn Internet truy cập trực tiếp vào chúng.
- **Route Tables**: Quản lý định tuyến cho Public và Private subnets.

## Tính toán (Compute)
- **Amazon EC2**: Các thực thể máy chủ ảo.
  - **Web Server**: Chạy trong Public Subnet, dùng Amazon Linux 2023.
  - **App Server**: Chạy trong Private Subnet, dùng Amazon Linux 2023.

## Bảo mật (Security)
- **Security Groups**: 
  - `web_sg`: Cho phép HTTP (80) và SSH (22) từ bất kỳ đâu (hiện tại).
  - `app_sg`: Chỉ cho phép SSH (22) từ `web_sg`.

## Phần mềm (Software)
- **Apache (httpd)**: Web server chạy trên Web Instance.
- **Bash**: Scripting trong User Data để khởi tạo máy chủ.
