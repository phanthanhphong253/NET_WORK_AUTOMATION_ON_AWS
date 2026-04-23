# 1. Biến định nghĩa vùng triển khai (Region)
variable "aws_region" {
  description = "Vùng của AWS nơi hạ tầng sẽ được triển khai (ví dụ: Singapore)"
  type        = string
  default     = "ap-southeast-1"
}

# 2. Biến định nghĩa dải IP cho mạng VPC
variable "vpc_cidr" {
  description = "Dải địa chỉ IP (CIDR block) cho toàn bộ mạng VPC"
  type        = string
  default     = "10.0.0.0/16" # Đây là dải tiêu chuẩn cho môi trường Lab/Dev
}

# 3. Biến định nghĩa tên của mạng
variable "vpc_name" {
  description = "Tên nhận diện cho mạng VPC"
  type        = string
  default     = "My-Automation-Network"
}

# 4. Biến định nghĩa môi trường (Dùng để quản lý sau này)
variable "environment" {
  description = "Môi trường triển khai (Dev, Staging, hoặc Prod)"
  type        = string
  default     = "Development"
}