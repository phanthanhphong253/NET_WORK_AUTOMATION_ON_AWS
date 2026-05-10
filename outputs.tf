# 1. Xuất địa chỉ IP công cộng của Web Server
# Dùng để bạn truy cập từ trình duyệt
output "web_server_public_ip" {
  description = "Địa chỉ IP công cộng của máy chủ Web"
  value       = try(aws_instance.web_server[0].public_ip, "Máy chủ đang tắt")
}

# 2. Xuất địa chỉ IP nội bộ của App Server
# Dùng để kiểm tra kết nối từ Web Server sang App Server
output "app_server_private_ip" {
  description = "Địa chỉ IP nội bộ của máy chủ App"
  value       = try(aws_instance.app_server[0].private_ip, "Máy chủ đang tắt")
}

# 3. Xuất trạng thái NAT Gateway
output "nat_gateway_status" {
  description = "Trạng thái của NAT Gateway"
  value       = var.enable_nat_gateway ? "Đang hoạt động" : "Đã tắt"
}
