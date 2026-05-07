# Mối quan hệ giữa EC2 Web Server và EC2 App Server

Tài liệu này giải thích chi tiết về mối quan hệ, luồng giao tiếp và kiến trúc bảo mật giữa hai máy chủ EC2 (`web_server` và `app_server`) trong dự án Network Automation.

## 1. Vị trí mạng (Network Placement)
Sự khác biệt cốt lõi nằm ở vị trí của chúng trong AWS Virtual Private Cloud (VPC):
- **Cộng đồng (Public)**: `web_server` được đặt trong **Public Subnet** (mạng công cộng). Nó có một địa chỉ IP công cộng (Public IP) và có thể được tiếp cận trực tiếp từ bất kỳ đâu trên Internet thông qua Internet Gateway (IGW).
- **Riêng tư (Private)**: `app_server` được đặt trong **Private Subnet** (mạng riêng tư). Nó hoàn toàn không có IP công cộng, nghĩa là nó **vô hình** đối với Internet. Không ai có thể ping hay kết nối trực tiếp đến nó từ bên ngoài.

## 2. Vai trò trong Hệ thống
- **Web Server (Tiền sảnh)**: 
  - Đóng vai trò là điểm tiếp nhận duy nhất cho toàn bộ hệ thống từ ngoài internet (như một cửa bảo vệ). 
  - Trong thực tế, nó thường đóng vai trò là một **Load Balancer**, **Reverse Proxy** (như Nginx/Apache) hoặc **Bastion Host** (hay Jump Box) để quản trị viên truy cập vào mạng nội bộ.
- **App Server (Lõi Kỹ thuật)**: 
  - Đóng vai trò xử lý logic nghiệp vụ chính của ứng dụng. 
  - Đây là nơi mã nguồn lõi, xử lý dữ liệu và trong tương lai sẽ trực tiếp giao tiếp với Cơ sở dữ liệu (Database). Việc giấu kín App Server giúp an toàn tuyệt đối cho cơ sở dữ liệu.

## 3. Luồng dữ liệu (Traffic Flow)
Mối quan hệ giữa hai máy chủ được quy định chặt chẽ bởi các luồng dữ liệu:

### A. Người dùng truy cập (Inbound Traffic)
1.  Khách hàng truy cập vào Public IP của `web_server` thông qua Internet.
2.  `web_server` tiếp nhận yêu cầu, xử lý sơ bộ (chặn spam, chuyển hướng).
3.  `web_server` gửi tiếp yêu cầu nội bộ đến Private IP của `app_server` để lấy dữ liệu thực tế.
4.  `app_server` trả rết quả về cho `web_server`, rồi `web_server` mới trả về cho khách.
-> **Tin tặc không thể bỏ qua Web Server để đánh trực tiếp vào App Server.**

### B. Quản trị hệ thống (SSH)
- Bạn không thể SSH thẳng từ máy tính cá nhân vào `app_server`.
- Bạn BẮT BUỘC phải SSH vào `web_server` trước. Sau đó, từ giao diện dòng lệnh của `web_server`, bạn mới tiếp tục dùng SSH chuyển tiếp (SSH Forwarding) vào `app_server` thông qua địa chỉ IP nội bộ của nó (`10.0.2.x`).

### C. Máy chủ cập nhật phần mềm (Outbound Traffic)
Khi `app_server` cần tải thư viện hoặc chạy `yum update`:
- Nó không thể đi thẳng ra ngoài Internet.
- Nó gửi yêu cầu mạng lên **NAT Gateway** (thiết bị này đang nằm chung ở Public Subnet với `web_server`).
- NAT Gateway đại diện cho `app_server` đi tải phần mềm về, sau đó gửi lại cho `app_server`. Do đó IP thực sự của `app_server` vẫn được giấu kín.

## 4. Bảo mật bằng Security Group (Bức tường lửa ảo)
- **Web SG** (`web_sg`): Mở cổng 80 (HTTP) và 22 (SSH) cho mọi địa chỉ (`0.0.0.0/0`) hoặc các IP được chỉ định.
- **App SG** (`app_sg`): Tuyệt đối **KHÔNG** mở cổng cho `0.0.0.0/0`. Cấu hình Ingress của nó chỉ chấp nhận luồng dữ liệu bắt nguồn TỪ NHÓM BẢO MẬT của Web Server (`security_groups = [aws_security_group.web_sg.id]`). 
  - Điều này có nghĩa: Kể cả khi có một hacker xâm nhập được vào một máy chủ nội bộ khác trong mạng của bạn, họ vẫn bị từ chối quyền truy cập vào máy `app_server` vì họ không đến từ ID của nhóm Web Server.

---
**Tổng kết:** Mối quan hệ giữa hai máy chủ là mô hình bảo mật đa lớp chuẩn mực. `web_server` là lá chắn thép bên ngoài, chịu trách nhiệm tiếp khách, trong khi `app_server` là bộ não thực thi trong bóng tối, an toàn tuyệt đối.
