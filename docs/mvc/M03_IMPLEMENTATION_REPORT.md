# BÁO CÁO TRIỂN KHAI MODULAR MVC — MODULE M03
## Hệ thống Quản lý Bãi đỗ xe Thông minh Chung cư Đào Tiên

- **Thành viên đảm nhận:** Trần Văn Minh
- **Tài khoản GitHub:** [@VanMinh11033](https://github.com/VanMinh11033)
- **Mã Module:** `M03 — UI, Thông báo & Thống kê` (`modules/m03_ui_notify_statistics`)
- **Nhánh phát triển:** `mvc/m03-minh`
- **Nhánh tích hợp:** `mvc-refactor`
- **Thời gian hoàn thành:** 30/11/2026
- **Trạng thái:** HOÀN THÀNH TOÀN DIỆN & VƯỢT QUA 100% KIỂM THỬ

---

## 1. Mục tiêu & Yêu cầu của Giảng viên

1. **Chuẩn hóa kiến trúc Modular MVC:** Tái cấu trúc toàn bộ mã nguồn thuộc phạm vi đảm nhận của Trần Văn Minh thành các tầng Model (Repositories), Service (Nghiệp vụ), Controller (Server & Client), View (Giao diện PySide6).
2. **Không sao chép giả lập (Scaffold Elimination):** Thay thế toàn bộ mã giả lập scaffold bằng mã nguồn nghiệp vụ thực tế hoạt động trơn tru.
3. **Phân quyền và bảo mật nghiêm ngặt (RBAC):** Đảm bảo kiểm soát quyền truy cập trên cả 4 vai trò (Quản lý, Nhân viên, Cư dân, Admin); Admin tuyệt đối ở chế độ chỉ đọc (Read-Only).
4. **An toàn môi trường Headless Server:** Server Render không có PySide6/OpenGL, tầng Server (Models, Services, Controllers) tuyệt đối không import PySide6.
5. **Tương thích ngược 100%:** Giữ nguyên các entrypoint hiện tại (`client.main`, `server.main`, `server.gateway`), các file cũ hoạt động như Facade Adapter ủy quyền sang module mới.

---

## 2. Chi tiết Triển khai Từng Tầng Kiến trúc M03

### 2.1. Tầng Model — Repositories (`modules/m03_ui_notify_statistics/models/`)
Kế thừa `BaseRepository` từ `shared.base`:
- **`NotificationRepository`**:
  - Đóng gói truy vấn SQL Parameterized (`%s`) vào bảng `thong_bao` (bảng 17) và `nguoi_nhan_thong_bao` (bảng 18).
  - Phương thức: `fetch_target_accounts` (lọc theo `tat_ca`, `cu_dan`, `nhan_vien`, `ca_nhan`), `insert_notification`, `insert_recipient`, `get_notification_by_id`, `get_recipients_by_notification`, `update_recipient_retry`, `list_sent_notifications`, `get_user_inbox`, `mark_as_read`, `mark_all_as_read`, `ack_emergency`.
- **`MonitorRepository`**:
  - Đóng gói truy vấn trạng thái ô đỗ vào `vi_tri_do`, danh mục `khu_vuc`, xe cư dân đang gửi trong `quan_ly_phuong_tien_ra_vao` và ô đỗ hiệu lực trong `phan_bo_cho_do`.
  - Phương thức: `get_active_resident_parkings`, `count_active_resident_parkings`, `get_available_slots`, `get_all_zones`, `get_raw_slots`, `get_allocated_slots`, `get_slot_stats`.
- **`StatisticsRepository`**:
  - Đóng gói truy vấn dữ liệu báo cáo lượt xe `bao_cao_luot_va_thu_phi`, giao dịch thu phí cư dân `giao_dich_thanh_toan` và thông tin nhân viên `nhan_vien`.
  - Phương thức: `get_turns_from_reports`, `get_resident_vs_visitor_reports`, `get_monthly_resident_revenue`, `get_visitor_report_revenue`, `get_staff_name`.

### 2.2. Tầng Service — Logic Nghiệp vụ (`modules/m03_ui_notify_statistics/services/`)
Kế thừa `BaseService` từ `shared.base`:
- **`NotificationService`**:
  - **Quản lý Bản nháp trên RAM Server:** Sử dụng thread-safe `RLock` và định dạng mã nháp `DRAFT-XXXX`, hỗ trợ lưu tạm, cập nhật và xóa tự động khi phát hành.
  - **Phát thông báo Push Real-time (Workflow 01):** Xác thực độ dài tiêu đề (<=200 ký tự), nội dung (<=1000 ký tự); mở giao dịch ACID lưu bảng `thong_bao` và `nguoi_nhan_thong_bao`; đồng thời gọi `SessionManager.push_to_users` đẩy sự kiện `PushEvents.EMERGENCY_ALERT` hoặc `NORMAL_NOTIFICATION` đến các phiên online; ghi nhật ký kiểm toán `log_audit`.
  - **Cơ chế Retry thông minh:** Lọc các bản ghi gửi thất bại (`gui_that_bai`) hoặc chưa tiếp nhận (`chua_tiep_nhan`), thử đẩy lại qua socket và tăng biến đếm `so_lan_gui_lai = so_lan_gui_lai + 1`.
  - **Hộp thư cá nhân & ACK:** Tự động cập nhật `da_tiep_nhan` khi mở hộp thư; cập nhật `da_doc = TRUE`; tiếp nhận xác nhận khẩn cấp (ACK) từ dialog/banner.
- **`MonitorService`**:
  - Ghép nối dữ liệu xe cư dân từ CSDL (`MonitorRepository`) với dữ liệu khách vãng lai trên RAM (`StateStore` - `active_vang_lai.json`).
  - Cung cấp dữ liệu bản đồ 2D/3D: làm giàu từng ô đỗ với thông tin biển số xe, căn hộ, chủ xe, thời gian vào bãi và trạng thái ô đỗ.
  - Tính toán tổng hợp năng lực bãi xe: tổng sức chứa, tổng xe đang gửi, xe cư dân, xe vãng lai và số chỗ còn trống.
- **`StatisticsService`**:
  - Tổng hợp dữ liệu chuỗi thời gian từ log file `parking_history_*.jsonl` của `FileLogger` và các bản ghi CSDL `bao_cao_luot_va_thu_phi`.
  - Thống kê lượt xe vào/ra, so sánh tỷ trọng cư dân vs vãng lai, báo cáo doanh thu theo ngày/tháng.
  - Tra cứu lịch sử xe vào/ra kèm giải mã ảnh Base64 và đối chiếu 2 ảnh vào/ra theo `ma_luot_gui`.

### 2.3. Tầng Server Controller (`modules/m03_ui_notify_statistics/controllers/`)
Kế thừa `BaseController` từ `shared.base`:
- **`NotifyController`**: Đăng ký 8 actions `notify.*` lên Router, kiểm tra quyền RBAC và chuyển giao xử lý cho `NotificationService`.
- **`MonitorStatsController`**: Đăng ký 10 actions `monitor.*`, `stats.*`, `history.*` lên Router, chuyển giao xử lý cho `MonitorService` và `StatisticsService`.
- **`register_m03_routes`**: Hàm factory tập trung khởi tạo DI trọn gói (Repositories -> Services -> Controllers) và đăng ký vào Router.

### 2.4. Tầng Client Controller (`modules/m03_ui_notify_statistics/client/controllers/`)
Kế thừa `BaseClientController` từ `shared.base`:
- **`MainWindowController`**: Cầu nối quản lý sự kiện mạng thời gian thực, lắng nghe `EMERGENCY_ALERT`, `NORMAL_NOTIFICATION`, `SESSION_REVOKED`, `PARKING_STATE_CHANGED`, kiểm tra PING và đếm số thông báo chưa đọc.
- **`NotificationClientController`**: Gọi các action mạng lưu nháp, phát thông báo, thử gửi lại, đọc hộp thư, ACK khẩn cấp và đánh dấu đã đọc.
- **`MonitorClientController`**: Gọi API lấy bản đồ bãi xe 2D/3D, lọc xe đang gửi, chỗ trống và vị trí có xe.
- **`StatisticsClientController`**: Gọi API lấy dữ liệu biểu đồ lượt xe, tỷ trọng cư dân/vãng lai, doanh thu và đối chiếu lịch sử 2 ảnh.

### 2.5. Tầng Client View (`modules/m03_ui_notify_statistics/client/views/`)
- **`MainWindow`**: Khung cửa sổ chính điều phối 4 vai trò, Topbar, Sidebar thu gọn, EmergencyBanner và push event dispatching.
- **`Parking3DSceneWidget`**: Sa bàn 3D tương tác thuần QPainter (không dùng OpenGL rời), 60fps, chiếu isometric, hỗ trợ xoay, zoom, pan và click ô đỗ.
- **`ManagerMonitorView`, `ManagerStatsView`, `ManagerHistoryView`, `ManagerNotifyView`**: Các màn hình nghiệp vụ Quản lý.
- **`StaffMonitorView`, `StaffNotifyInboxView`**: Màn hình Giám sát và Hộp thư Nhân viên.
- **`ResidentNotifyView`**: Màn hình Hộp thư Cư dân.

---

## 3. Kiến trúc Facade Adapter (Tương thích ngược 100%)

Để đảm bảo không ảnh hưởng đến bất kỳ mã nguồn hiện có nào:
1. `server/handlers/notify_handler.py`: Chuyển thành Facade Adapter khởi tạo `NotificationRepository`, `NotificationService`, `NotifyController` và ủy quyền 100% cuộc gọi.
2. `server/handlers/monitor_admin_handler.py`: Giữ nguyên các hàm Dashboard (1.1) và Admin (4.2-4.4) của Leader Biên (M01); các hàm Giám sát (1.6), Thống kê (1.8) và Lịch sử (1.9) được ủy quyền trực tiếp sang `self._m03_controller`.
3. `client/ui/main_window.py`: Re-export `MainWindow` từ `modules.m03_ui_notify_statistics.client.views.main_window`.
4. `client/ui/theme/parking_3d_widget.py`: Re-export `Parking3DSceneWidget` từ `modules.m03_ui_notify_statistics.client.views.parking_3d_widget`.
5. `client/ui/manager/stats_history_view.py`: Re-export toàn bộ dialog và views từ `modules.m03_ui_notify_statistics.client.views.stats_history_view`.
6. `client/ui/staff/staff_monitor_notify_view.py`: Re-export views từ `modules.m03_ui_notify_statistics.client.views.staff_monitor_notify_view`.
7. `client/ui/resident/resident_notify_view.py`: Re-export `ResidentNotifyView` từ `modules.m03_ui_notify_statistics.client.views.resident_notify_view`.

---

## 4. Báo cáo Kết quả Kiểm thử

Đã thực thi kiểm thử toàn diện trên môi trường Python 3.13 Headless:
- **Test suite M03 (`modules/m03_ui_notify_statistics/tests/`):** **14/14 tests PASSED (100%)**
  - `test_server_notify_stats.py`: 8 tests (CRUD Repository, Workflow 01 full cycle, Validation, Retry, Monitor 2D/3D, Statistics, Router Dispatch & RBAC, Factory) -> **PASSED**
  - `test_client_controllers.py`: 4 tests (MainWindowController Push & Ping, NotificationClientController, MonitorClientController, StatisticsClientController) -> **PASSED**
  - `test_m03_scaffold.py`: 2 tests (Package imports, Base contract inheritance) -> **PASSED**
- **Test suite Nền tảng Shared Foundation (`tests/` & các scaffold):** **18/18 tests PASSED (100%)**
- **Tổng cộng kiểm thử an toàn:** **32/32 tests PASSED (100%)**
- **Kiểm thử Syntax & Import Headless:**
  - `python -m compileall modules shared server -q` -> Mã trả về 0 (Không có lỗi cú pháp).
  - `import server.main` -> Khởi tạo `ServerContext` thành công (92 actions hợp lệ).
  - `import server.gateway` -> Khởi tạo Uvicorn/WebSocket Gateway thành công.
- **Neon Cloud Safety:** Không có bất kỳ câu lệnh DDL/DML nào ghi dữ liệu lên Neon PostgreSQL thật.
