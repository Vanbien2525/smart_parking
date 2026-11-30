# MODULE 02: DATABASE, AUTH, HR, INFRASTRUCTURE, PRICING & BILLING

> **TRẠNG THÁI HIỆN TẠI:** `SCAFFOLD (PHASE 2 - SHARED FOUNDATION)`  
> *Đã khởi tạo bộ khung kiến trúc và hợp đồng Base Classes. Nghiệp vụ chi tiết đang chờ thành viên Nguyễn Viết Hậu triển khai trong Phase 3.*

---

## 1. THÔNG TIN PHỤ TRÁCH
- **Thành viên:** Nguyễn Viết Hậu
- **Tài khoản GitHub:** `[CHỜ XÁC NHẬN TỪ THÀNH VIÊN HẬU]`
- **Nhánh Git triển khai:** `mvc/m02-hau` (tách từ `mvc-refactor` sau khi Phase 2 được nghiệm thu)
- **Tài liệu đặc tả gốc:** [docs/plans/02_hau_db_auth_infra.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/02_hau_db_auth_infra.md)

---

## 2. PHẠM VI NGHIỆP VỤ
1. **Cơ sở Dữ liệu PostgreSQL 18 Bảng (`database/schema.sql`, `seed_data.sql`, `server/db.py`):**
   - Đảm bảo toàn vẹn 18 bảng và 28 khóa ngoại (FK).
   - Quản lý Connection Pool (`psycopg_pool`) và transaction ACID an toàn.
2. **Xác thực, Bảo mật & Tài khoản Cá nhân (`1.2, 2.1, 3.1, 4.1`):**
   - Đăng nhập 4 vai trò, kiểm tra `bcrypt.checkpw()`, chặn tài khoản bị khóa `tam_khoa`.
   - Đổi mật khẩu (`auth.change_password`).
   - Khôi phục mật khẩu OTP Email 4 bước: `auth.request_otp`, `auth.resend_otp`, `auth.verify_otp`, `auth.reset_password`.
   - Xem và cập nhật hồ sơ cá nhân (`auth.get_profile`, `auth.update_profile`), Đăng xuất (`auth.logout`).
3. **Quản lý Nhân sự Cư dân & Nhân viên (`1.3.1 – 1.3.10`):**
   - `1.3.1` Tạo tài khoản cư dân (Tự động tách tòa/tầng và upsert bảng `can_ho` trước khi tạo `cu_dan`).
   - `1.3.2 – 1.3.5` Tìm kiếm, xem chi tiết, tạm khóa, kích hoạt lại tài khoản cư dân.
   - `1.3.6 – 1.3.10` Thêm nhân viên mới, xem danh sách, cập nhật hồ sơ, tạm khóa, mở khóa nhân viên.
4. **Quản lý Hạ tầng Khu vực & Vị trí đỗ (`1.4.5 – 1.4.14`):**
   - `1.4.5 – 1.4.9` Thêm, xem, sửa, ngừng, kích hoạt khu vực (Kiểm tra điều kiện `so_xe_dang_gui == 0`).
   - `1.4.10 – 1.4.14` Thêm, xem, sửa, ngừng, kích hoạt vị trí đỗ (Kiểm tra điều kiện `trang_thai != 'dang_co_xe'`).
5. **Cấu hình Bảng giá Dịch vụ (`1.5.1 – 1.5.4`):**
   - Tạo, sửa, ngừng áp dụng, xem danh sách bảng giá 4 nhóm (`cho_oto_mac_dinh`, `cho_oto_mua_them`, `xe_may_cu_dan`, `khach_vang_lai`).
6. **Hóa đơn Hàng tháng & Thanh toán — Workflow 06 (`3.5, 1.7`):**
   - Tự động phát hành hóa đơn định kỳ theo công thức:
     $$\text{Tổng phải thu} = (C_{\text{mặc định}} \times P_1) + (C_{\text{mua thêm}} \times P_2) + (N_{\text{xe máy}} \times P_3)$$
   - Nhánh Chuyển khoản QR ảo có thời hạn 5 phút (mô phỏng Yes/No).
   - Nhánh Tiền mặt tại phòng bảo vệ, sinh mã biên lai `ma_bien_lai`.
   - Quản lý theo dõi thu phí: Khoản phải thu, Đã thu, Tổng hợp thu phí, Chi tiết thanh toán (`1.7.1 – 1.7.4`).

---

## 3. CẤU TRÚC MODULAR MVC MỤC TIÊU
- `models/`:
  - `account_repository.py`: Bảng `tai_khoan`, mã hóa bcrypt.
  - `resident_repository.py`: Bảng `cu_dan`, auto-upsert `can_ho`.
  - `staff_repository.py`: Bảng `nhan_vien`.
  - `zone_repository.py`: Bảng `khu_vuc`.
  - `slot_repository.py`: Bảng `vi_tri_do`.
  - `pricing_repository.py`: Bảng `bang_gia`.
  - `billing_repository.py`: Bảng `hoa_don_thang`, `giao_dich_thanh_toan`.
- `services/`:
  - `auth_service.py`, `otp_service.py`, `hr_service.py`, `infra_service.py`, `pricing_service.py`, `billing_service.py`.
- `controllers/`:
  - `auth_controller.py`, `hr_controller.py`, `infra_controller.py`, `pricing_controller.py`, `billing_controller.py`.
- `client/`:
  - `controllers/`: `auth_client_controller.py`, `hr_client_controller.py`, `infra_client_controller.py`, `billing_client_controller.py`.
  - `views/`: `login_dialog.py`, `forgot_password_dialog.py`, `profile_view.py`, `hr_view.py`, `infra_pricing_view.py`, `bills_payment_view.py`, `finance_view.py`.
- `tests/`:
  - `test_server_auth_billing.py` (Headless).
  - `test_client_auth_views.py` (PySide6 UI).
