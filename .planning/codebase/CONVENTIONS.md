# Quy ước (Conventions)

## Phong cách viết mã (Coding Style)
- **Căn lề dọc**: Mã nguồn sử dụng khoảng trắng dọc để tách biệt các khối logic (ví dụ: tách biệt Provider, VPC, Subnet, v.v.).
- **Ghi chú**: Các phần chính được đánh số và mô tả bằng các ghi chú tiếng Việt.
- **Đặt tên**: 
  - Các định danh tài nguyên sử dụng snake_case (ví dụ: `main_network`, `public_subnet_1`).
  - Các tag sử dụng PascalCase hoặc Kebab-case tùy thuộc vào tag cụ thể (ví dụ: `Name`, `Environment`, `ManagedBy`).
  - Tên biến sử dụng snake_case.

## Chiến lược gắn thẻ (Tagging Strategy)
- Tất cả các tài nguyên nên có thẻ `Name`.
- Các thẻ dùng chung như `Environment` và `ManagedBy` được khuyến khích để quản lý tài nguyên.

## Quản lý tài nguyên
- Tất cả các tài nguyên được quản lý thông qua các biến để tránh các giá trị bị ghi cứng (hardcoded).
- `terraform.tfvars` nên được sử dụng cho các giá trị/bí mật cụ thể theo môi trường.
