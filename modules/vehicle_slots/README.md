# Xe cư dân và phân bổ chỗ đỗ

**Phụ trách** · Long ([@Long2010dau](https://github.com/Long2010dau))

Quản lý đăng ký và sửa hồ sơ xe, ảnh cà vẹt, duyệt hồ sơ, phân ô, hạn mức chỗ và tra cứu theo cư dân đã đăng nhập.

## Luồng MVC

Cư dân tra cứu phương tiện của mình. [View](client/views/vehicle_lookup_view.py) → [Controller phía Client](client/controllers/vehicle_lookup.py) → TCP → [Controller phía Server](server/controllers/vehicle.py) → [Model](server/models/vehicle.py).

Controller phía Client dùng TCP để gửi yêu cầu. Router xác thực quyền trước khi chuyển yêu cầu đến Controller phía Server. Phản hồi được ghép với yêu cầu theo `request_id`.

## Kiểm thử

Từ gốc repository chạy `python -m pytest -q modules/vehicle_slots/tests`. [Kiểm thử tích hợp](../../tests/integration/) kiểm tra hợp đồng TCP và các luồng giữa nhiều module.
