# Tài khoản, hạ tầng bãi và thanh toán

**Phụ trách** · Hậu ([@VietHau1010](https://github.com/VietHau1010))

Quản lý PostgreSQL, hồ sơ, nhân sự, danh mục khu vực/ô đỗ, bảng giá và giao dịch thanh toán. Luồng OTP dùng dịch vụ SMTP của Biên.

## Luồng MVC

Đăng nhập từ cửa sổ PySide6. [View](client/views/login_dialog.py) → [Controller phía Client](client/controllers/login_dialog.py) → TCP → [Controller phía Server](server/controllers/auth.py) → [Model](server/models/auth.py).

Controller phía Client dùng TCP để gửi yêu cầu. Router xác thực quyền trước khi chuyển yêu cầu đến Controller phía Server. Phản hồi được ghép với yêu cầu theo `request_id`.

## Kiểm thử

Từ gốc repository chạy `python -m pytest -q modules/auth_infra_billing/tests`. [Kiểm thử tích hợp](../../tests/integration/) kiểm tra hợp đồng TCP và các luồng giữa nhiều module.
