# Mạng TCP, dashboard quản lý và màn hình Admin

**Phụ trách** · Biên ([@Vanbien2525](https://github.com/Vanbien2525))

Cung cấp SocketClient, router, heartbeat, phiên, giao thức, dịch vụ OTP, nhật ký và kho trạng thái cho các module.

## Luồng MVC

Admin xem danh sách phiên đăng nhập. [View](client/views/admin_views.py) → [Controller phía Client](client/controllers/admin.py) → TCP → [Controller phía Server](server/controllers/admin.py) → [Model](server/models/admin.py).

Controller phía Client dùng TCP để gửi yêu cầu. Router xác thực quyền trước khi chuyển yêu cầu đến Controller phía Server. Phản hồi được ghép với yêu cầu theo `request_id`.

## Kiểm thử

Từ gốc repository chạy `python -m pytest -q modules/core_network/tests`. [Kiểm thử tích hợp](../../tests/integration/) kiểm tra hợp đồng TCP và các luồng giữa nhiều module.
