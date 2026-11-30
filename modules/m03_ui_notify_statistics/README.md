# MODULE 03: UI SHELL, NOTIFICATIONS, 2D/3D MONITORING & STATISTICS

> **TRẠNG THÁI HIỆN TẠI:** `SCAFFOLD (PHASE 2 - SHARED FOUNDATION)`  
> *Đã khởi tạo bộ khung kiến trúc và hợp đồng Base Classes. Nghiệp vụ chi tiết đang chờ thành viên Trần Văn Minh triển khai trong Phase 3.*

---

## 1. THÔNG TIN PHỤ TRÁCH
- **Thành viên:** Trần Văn Minh
- **Tài khoản GitHub:** `@VanMinh11033` (Đang chờ xác nhận quyền sở hữu tài khoản trước khi đưa vào CODEOWNERS chính thức)
- **Nhánh Git triển khai:** `mvc/m03-minh` (tách từ `mvc-refactor` sau khi Phase 2 được nghiệm thu)
- **Tài liệu đặc tả gốc:** [docs/plans/03_minh_ui_notify_stats.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/03_minh_ui_notify_stats.md)

---

## 2. PHẠM VI NGHIỆP VỤ
1. **Khung Cửa Sổ Chính 4 Vai Trò (`MainWindow`):**
   - Sidebar `#0B132B` (256px $\leftrightarrow$ 72px thu gọn).
   - Topbar cao 56px với RoleBadge, chấm trạng thái kết nối Socket & độ trễ Ping ms, chuông thông báo có số đếm chưa đọc.
   - Ghim `EmergencyBanner` đỏ ngay dưới Topbar khi có báo động khẩn cấp.
2. **Workflow 01: Hệ thống Thông báo & Cảnh báo Khẩn cấp (`1.10, 2.7, 3.6`):**
   - `1.10.1` Soạn nháp thông báo (`notify.save_draft`).
   - `1.10.2` Gửi thông báo Push real-time tới tài khoản đang online + lưu CSDL `thong_bao` và `nguoi_nhan_thong_bao`.
   - Nút **Thử gửi lại (Retry)** (`notify.retry_failed`) tăng `so_lan_gui_lai`.
   - `1.10.3` Xem danh sách thông báo đã gửi và thống kê người tiếp nhận/đã đọc.
   - Hộp thư Nhân viên (`2.7`) & Cư dân (`3.6`): Xem danh sách, xem chi tiết, xác nhận tiếp nhận ACK (`notify.ack_emergency`) và đánh dấu đã đọc (`notify.mark_read`).
3. **Giám sát Bãi xe 2D Grid & 3D Sa bàn tương tác (`1.6, 2.6`):**
   - Chế độ 2D: Lưới ô đỗ màu sắc trực quan (`ParkingGridWidget`).
   - Chế độ 3D: Widget sa bàn 3D projection thuần PySide6 QPainter (`Parking3DSceneWidget`): xoay 360°, pitch, zoom cuộn chuột, vẽ xe ô tô 3D có biển số, cọc giữ chỗ 3D, click vào ô đỗ mở chi tiết.
   - Thống kê chỗ trống (`1.6.2`), chỗ đang dùng (`1.6.3`), xe đang gửi (`1.6.1`), sơ đồ trạng thái (`1.6.4, 2.6.1`).
4. **Thống kê Biểu đồ & Lịch sử Vào/Ra (`1.8, 1.9`):**
   - `1.8.1` Thống kê lượt xe vào/ra theo khoảng ngày.
   - `1.8.2` Thống kê đối chiếu xe cư dân vs xe vãng lai.
   - `1.8.3` Thống kê doanh thu theo ngày/tháng (Biểu đồ cột/đường Matplotlib nhúng Qt).
   - `1.9.1 – 1.9.3` Tra cứu lịch sử xe vào/ra, chi tiết lượt gửi đối chiếu 2 ảnh chụp cổng.

---

## 3. CẤU TRÚC MODULAR MVC MỤC TIÊU
- `models/`:
  - `notification_repository.py`: Bảng `thong_bao`, `nguoi_nhan_thong_bao`.
  - `monitor_repository.py`: Truy vấn sức chứa khu vực và trạng thái vị trí đỗ.
  - `statistics_repository.py`: Bảng `bao_cao_luot_va_thu_phi`, tổng hợp doanh thu.
- `services/`:
  - `notification_service.py`: Workflow 01 (Lưu nháp, Push, Retry, ACK, Đã đọc).
  - `monitor_service.py`: Tổng hợp dữ liệu sơ đồ bãi xe.
  - `statistics_service.py`: Xử lý số liệu biểu đồ và phân tích lượt xe.
- `controllers/`:
  - `notify_controller.py`: actions `notify.*`.
  - `monitor_stats_controller.py`: actions `monitor.*`, `stats.*`, `history.*`.
- `client/`:
  - `controllers/`: `main_window_controller.py`, `notify_client_controller.py`, `monitor_client_controller.py`.
  - `views/`: `main_window.py`, `parking_3d_widget.py`, `stats_history_view.py`, `staff_monitor_notify_view.py`, `resident_notify_view.py`.
- `tests/`:
  - `test_server_notify_stats.py` (Headless).
  - `test_client_3d_main_window.py` (PySide6 UI).
