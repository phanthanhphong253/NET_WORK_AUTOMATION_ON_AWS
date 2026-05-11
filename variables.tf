# 1. Biến định nghĩa vùng AWS (Singapore)
variable "aws_region" {
  description = "Vùng triển khai hạ tầng"
  type        = string
  default     = "ap-southeast-1"
}

# 2. Biến định nghĩa dải IP của VPC
variable "vpc_cidr" {
  description = "Dải địa chỉ IP cho mạng ảo"
  type        = string
  default     = "10.0.0.0/16"
}

# 3. Biến định nghĩa tên của mạng
variable "vpc_name" {
  description = "Tên nhận diện cho mạng VPC"
  type        = string
  default     = "My-Automation-Network"
}

# 4. Biến định nghĩa môi trường 
variable "environment" {
  description = "Môi trường triển khai (Dev, Staging, hoặc Prod)"
  type        = string
  default     = "Dev"
}

# ============================================================
# CẤU HÌNH TỐI ƯU CHI PHÍ (COST OPTIMIZATION)
# Bật/Tắt các tài nguyên tốn phí bằng cách đổi true/false
# ============================================================

variable "enable_nat_gateway" {
  description = "Bật/Tắt NAT Gateway (Thứ tốn tiền nhất)"
  type        = bool
  default     = false
}

variable "enable_instances" {
  description = "Bật/Tắt các máy chủ EC2"
  type        = bool
  default     = false
}