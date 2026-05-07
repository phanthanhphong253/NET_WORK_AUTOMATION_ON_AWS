# 1. Trích xuất ID của VPC
output "vpc_id" {
  description = "Mã định danh (ID) của mạng VPC vừa tạo"
  value       = aws_vpc.main_network.id
}

# 2. Trích xuất ID của Subnet
output "public_subnet_id" {
  description = "Mã định danh (ID) của phân khu mạng công cộng"
  value       = aws_subnet.public_subnet_1.id
}

# 3. Trích xuất CIDR block để xác nhận
output "vpc_cidr_block" {
  description = "Dải IP đang được sử dụng cho mạng này"
  value       = aws_vpc.main_network.cidr_block
}

#-------------

output "web_public_ip" {
  description = "Địa chỉ IP công cộng của máy chủ Web"
  value       = aws_instance.web_server.public_ip
}

output "app_private_ip" {
  description = "Địa chỉ IP nội bộ của máy chủ App (Chỉ truy cập được từ Web Server)"
  value       = aws_instance.app_server.private_ip
}
