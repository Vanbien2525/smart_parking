# Giám sát, thông báo và thống kê

**Phụ trách** · Minh ([@VanMinh11033](https://github.com/VanMinh11033))

Cung cấp khung giao diện chung, theme, bản đồ 2D/3D, tiếp nhận push, xác nhận cảnh báo và lịch sử bãi.

## Luồng MVC

Quản lý xem biểu đồ lượt xe. [View](client/views/stats_history_view.py) → [Controller phía Client](client/controllers/stats_history.py) → TCP → [Controller phía Server](server/controllers/monitor.py) → [Model](server/models/monitor.py).

Controller phía Client dùng TCP để gửi yêu cầu. Router xác thực quyền trước khi chuyển yêu cầu đến Controller phía Server. Phản hồi được ghép với yêu cầu theo `request_id`.

## Kiểm thử

Từ gốc repository chạy `python -m pytest -q modules/monitoring_notify_stats/tests`. [Kiểm thử tích hợp](../../tests/integration/) kiểm tra hợp đồng TCP và các luồng giữa nhiều module.
