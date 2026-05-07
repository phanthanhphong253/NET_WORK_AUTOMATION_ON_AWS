# Kiến trúc hệ thống (Architecture)

## Tổng quan (High-Level Overview)

Dự án triển khai một mô hình mạng tự động trên AWS sử dụng kiến trúc đa tầng (Multi-tier) với sự phân tách rõ ràng giữa các khu vực công cộng (Public) và riêng tư (Private).

## Sơ đồ logic (Logical Diagram)

```mermaid
graph TD
    User((Người dùng)) -->|HTTP/SSH| IGW[Internet Gateway]
    IGW --> PublicRT[Public Route Table]
    PublicRT --> PublicSubnet[Public Subnet]
    
    subgraph VPC [Amazon VPC]
        subgraph PublicZone [Public Zone]
            PublicSubnet --> WebServer[Web Server - EC2]
            PublicSubnet --> NAT[NAT Gateway]
        end
        
        subgraph PrivateZone [Private Zone]
            NAT --> PrivateRT[Private Route Table]
            PrivateRT --> PrivateSubnet[Private Subnet]
            PrivateSubnet --> AppServer[App Server - EC2]
        end
    end
    
    WebServer -->|SSH| AppServer
```

## Các thành phần chính (Key Components)

1. **VPC**: Cung cấp môi trường mạng ảo cô lập.
2. **Public Subnet**: Chứa Web Server và NAT Gateway. Web Server có IP công cộng để giao tiếp với bên ngoài.
3. **Private Subnet**: Chứa App Server. Không có IP công cộng, tăng tính bảo mật cho ứng dụng lõi.
4. **NAT Gateway**: Đóng vai trò là cầu nối cho App Server tải cập nhật hoặc dữ liệu từ Internet mà không làm lộ App Server ra bên ngoài.
5. **Security Groups**: Hoạt động như tường lửa ảo ở mức thực thể (instance level), kiểm soát lưu lượng ra vào.

## Luồng dữ liệu (Data Flow)

- **Incoming**: Người dùng truy cập Web Server qua Internet Gateway.
- **Internal**: Web Server có thể kết nối SSH vào App Server để quản trị.
- **Outgoing**: 
  - Web Server đi thẳng ra ngoài qua Internet Gateway.
  - App Server đi ra ngoài thông qua NAT Gateway nằm ở Public Subnet.
