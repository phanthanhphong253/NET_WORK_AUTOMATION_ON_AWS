# Các vấn đề cần lưu ý (Concerns)

## Ưu tiên cao
- **Quản lý bí mật**: `automation-key.pem` tồn tại trong gốc dự án, đây là một rủi ro bảo mật đáng kể nếu bị đưa lên version control. (Cần đưa vào .gitignore và quản lý qua Secrets Manager hoặc GitHub Secrets).
- **Quản lý trạng thái (Remote State)**: Trạng thái Terraform hiện tại vẫn đang lưu trữ cục bộ. Vấn đề này đã được lập kế hoạch giải quyết trong **Phase 4** (sử dụng S3 và DynamoDB).

## Ưu tiên trung bình
- **Điểm yếu đơn lẻ (Single Point of Failure)**: Hạ tầng hiện tại đang bị giới hạn trong một Phân khu khả dụng (AZ) duy nhất.
- **Mức độ tự động hóa**: Việc khởi tạo (Apache) được xử lý thông qua script User Data. Hãy cân nhắc sử dụng các công cụ Quản lý cấu hình (Ansible) hoặc các bản AMI tùy chỉnh cho các kịch bản phức tạp hơn.
- **Giám sát**: Chưa có tính năng giám sát hoặc cảnh báo chủ động (CloudWatch Alarms) cho các thực thể EC2 hoặc hiệu suất mạng.

## Ưu tiên thấp
- **Sự không nhất quán trong gắn thẻ**: Một số thẻ cần được chuẩn hóa lại để đồng bộ giữa các tài nguyên.
- **Đặt tên tài nguyên**: Cần chuẩn hóa sự nhất quán giữa ID tài nguyên Terraform và thẻ `Name` của AWS để dễ dàng tìm kiếm trên Console.

