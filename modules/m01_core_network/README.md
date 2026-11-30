# MODULE 01: CORE NETWORK, DASHBOARD & ADMIN

> **TRẠNG THÁI HIỆN TẠI:** `SCAFFOLD (PHASE 2 - SHARED FOUNDATION)`  
> *Đã khởi tạo bộ khung kiến trúc và hợp đồng Base Classes. Nghiệp vụ chi tiết đang chờ thành viên Nguyễn Văn Biên triển khai trong Phase 3.*

---

## 1. THÔNG TIN PHỤ TRÁCH
- **Thành viên:** Nguyễn Văn Biên (Leader)
- **Tài khoản GitHub:** `@Vanbien2525` (Đã xác nhận)
- **Nhánh Git triển khai:** `mvc/m01-bien` (tách từ `mvc-refactor` sau khi Phase 2 được nghiệm thu)
- **Tài liệu đặc tả gốc:** [docs/plans/01_leader_bien_core_network.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/01_leader_bien_core_network.md)

---

## 2. PHẠM VI NGHIỆP VỤ
1. **Hạ tầng Mạng & Giao thức:**
   - Lõi TCP Socket (`server/core/socket_server.py`, `client/network/socket_client.py`).
   - Đóng gói khung tin chuẩn Length-Prefix [4-byte big-endian] + [UTF-8 JSON].
   - Giao thức Ping / Pong / Heartbeat đa luồng định kỳ mỗi 15 giây.
2. **Quản lý Phiên & Bộ định tuyến RBAC:**
   - Quản lý phiên kết nối trên RAM (`SessionManager`).
   - Router phân quyền 4 vai trò: `admin`, `quan_ly`, `nhan_vien`, `cu_dan`.
   - Cơ chế thu hồi phiên tức thời (`revoke_user_sessions`) khi tài khoản bị khóa hoặc đổi mật khẩu.
3. **Nhật ký Hệ thống (FileLogger):**
   - Quản lý 4 file nhật ký `.jsonl` theo ngày: `auth_*.jsonl`, `audit_*.jsonl`, `error_*.jsonl`, `parking_history_*.jsonl`.
4. **Dashboard Quản lý (`1.1.1 – 1.1.4`):**
   - `1.1.1` Yêu cầu đang chờ duyệt (đăng ký xe & mua thêm chỗ).
   - `1.1.2` Xe đang gửi và chỗ còn trống trong bãi.
   - `1.1.3` Doanh thu và phí gửi xe cư dân.
   - `1.1.4` Cảnh báo hệ thống và bãi xe mới nhất.
5. **Cụm chức năng Admin Read-Only (`4.2 – 4.8`):**
   - `4.2.1 – 4.2.5` Quản lý danh sách tài khoản, chi tiết tài khoản, tài khoản Quản lý, trạng thái khóa, lịch sử khóa tài khoản.
   - `4.3.1 – 4.3.2` Xem danh sách phiên đang kết nối trên RAM, chi tiết phiên.
   - `4.4.1 – 4.4.3` Tra cứu nhật ký thao tác, nhật ký đăng nhập, nhật ký lỗi hệ thống.
   - `4.5 – 4.8` Các màn hình Admin bọc `read_only=True` kèm `ReadOnlyBanner`.

---

## 3. CẤU TRÚC MODULAR MVC MỤC TIÊU
- `models/`:
  - `session_model.py`: DTO phiên kết nối trên RAM.
  - `audit_log_repository.py`: Truy vấn và lọc 4 loại file log `.jsonl`.
  - `admin_query_repository.py`: Truy vấn danh sách tài khoản, hồ sơ nhân sự phục vụ Admin.
- `services/`:
  - `session_service.py`: Xử lý touch, timeout, revoke phiên kết nối.
  - `audit_service.py`: Lọc, tìm kiếm, phân trang nhật ký thao tác và đăng nhập.
  - `dashboard_summary_service.py`: Tổng hợp số liệu KPI cho 4 thẻ StatCard của Dashboard.
- `controllers/`:
  - `monitor_admin_controller.py`: Tiếp nhận các actions `manager.dashboard_summary`, `admin.list_accounts`, `admin.list_sessions`, `admin.query_logs`.
- `client/`:
  - `controllers/`: `dashboard_controller.py`, `admin_controller.py`.
  - `views/`: `dashboard_view.py`, `admin_views.py`, `admin_window.py`.
- `tests/`:
  - `test_server_core.py`: Kiểm thử logic máy chủ headless.
  - `test_client_admin_views.py`: Kiểm thử giao diện PySide6.

---

## 4. DANH MỤC ACTIONS MẠNG
- `system.ping`
- `manager.dashboard_summary`
- `admin.list_accounts`
- `admin.get_account`
- `admin.account_status_history`
- `admin.list_sessions`
- `admin.get_session`
- `admin.query_logs`

---

## 5. HƯỚNG DẪN KIỂM THỬ ĐỘC LẬP (PHASE 3)
```powershell
# Chạy unit test logic máy chủ M01 (Headless, không cần PySide6)
pytest modules/m01_core_network/tests/test_server_core.py -v
```
