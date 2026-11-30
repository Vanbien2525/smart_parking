# BẢN ĐỒ CHUYỂN DỊCH TẬP TIN — MODULE M03 (TRẦN VĂN MINH)

Tài liệu này ghi nhận chi tiết bản đồ dịch chuyển mã nguồn từ kiến trúc nguyên khối cũ sang kiến trúc Modular MVC cho **Module M03 — UI, Thông báo & Thống kê**.

---

## 1. Bảng Dịch chuyển Tệp Tin Cụ thể

| Mã thành phần cũ | Đường dẫn tập tin cũ | Đường dẫn Modular MVC mới | Vai trò kiến trúc | Ghi chú tương thích |
|---|---|---|---|---|
| **M03-REP-01** | `server/handlers/notify_handler.py` (SQL blocks) | `modules/m03_ui_notify_statistics/models/notification_repository.py` | Model (Repository) | Kế thừa `BaseRepository`, 100% Parameterized queries |
| **M03-REP-02** | `server/handlers/monitor_admin_handler.py` (SQL blocks 539-825) | `modules/m03_ui_notify_statistics/models/monitor_repository.py` | Model (Repository) | Kế thừa `BaseRepository`, truy vấn ô đỗ & khu vực |
| **M03-REP-03** | `server/handlers/monitor_admin_handler.py` (SQL blocks 830-1400) | `modules/m03_ui_notify_statistics/models/statistics_repository.py` | Model (Repository) | Kế thừa `BaseRepository`, truy vấn báo cáo & doanh thu |
| **M03-SRV-01** | `server/handlers/notify_handler.py` (Business logic) | `modules/m03_ui_notify_statistics/services/notification_service.py` | Service (Nghiệp vụ) | Kế thừa `BaseService`, quản lý nháp RAM, push real-time & retry |
| **M03-SRV-02** | `server/handlers/monitor_admin_handler.py` (Logic 1.6 & 2.6) | `modules/m03_ui_notify_statistics/services/monitor_service.py` | Service (Nghiệp vụ) | Kế thừa `BaseService`, ghép DB với StateStore, tổng hợp 2D/3D |
| **M03-SRV-03** | `server/handlers/monitor_admin_handler.py` (Logic 1.8 & 1.9) | `modules/m03_ui_notify_statistics/services/statistics_service.py` | Service (Nghiệp vụ) | Kế thừa `BaseService`, đọc file log parking_history & đối chiếu ảnh |
| **M03-CTL-01** | `server/handlers/notify_handler.py` (Handlers & router) | `modules/m03_ui_notify_statistics/controllers/notify_controller.py` | Server Controller | Kế thừa `BaseController`, đăng ký 8 actions `notify.*` |
| **M03-CTL-02** | `server/handlers/monitor_admin_handler.py` (Handlers 1.6, 1.8, 1.9) | `modules/m03_ui_notify_statistics/controllers/monitor_stats_controller.py` | Server Controller | Kế thừa `BaseController`, đăng ký 10 actions `monitor.*`, `stats.*`, `history.*` |
| **M03-CCTL-01**| Giao tiếp mạng phân tán trong `MainWindow` | `modules/m03_ui_notify_statistics/client/controllers/main_window_controller.py` | Client Controller | Kế thừa `BaseClientController`, bắt push events & ping |
| **M03-CCTL-02**| Giao tiếp mạng trong `ManagerNotifyView`, `StaffNotifyInboxView` | `modules/m03_ui_notify_statistics/client/controllers/notification_controller.py` | Client Controller | Kế thừa `BaseClientController`, gọi API thông báo & ACK |
| **M03-CCTL-03**| Giao tiếp mạng trong `ManagerMonitorView`, `StaffMonitorView` | `modules/m03_ui_notify_statistics/client/controllers/monitor_controller.py` | Client Controller | Kế thừa `BaseClientController`, gọi API giám sát ô đỗ |
| **M03-CCTL-04**| Giao tiếp mạng trong `ManagerStatsView`, `ManagerHistoryView` | `modules/m03_ui_notify_statistics/client/controllers/statistics_controller.py` | Client Controller | Kế thừa `BaseClientController`, gọi API thống kê & lịch sử |
| **M03-VIEW-01**| `client/ui/main_window.py` (Toàn bộ UI Shell) | `modules/m03_ui_notify_statistics/client/views/main_window.py` | Client View (PySide6) | Cửa sổ chính điều phối 4 vai trò, Topbar, Sidebar, EmergencyBanner |
| **M03-VIEW-02**| `client/ui/theme/parking_3d_widget.py` (3D scene) | `modules/m03_ui_notify_statistics/client/views/parking_3d_widget.py` | Client View (PySide6) | Sa bàn 3D tương tác thuần QPainter (không dùng OpenGL rời) |
| **M03-VIEW-03**| `client/ui/manager/stats_history_view.py` | `modules/m03_ui_notify_statistics/client/views/stats_history_view.py` | Client View (PySide6) | ManagerMonitorView, StatsView, HistoryView, NotifyView, Dialogs |
| **M03-VIEW-04**| `client/ui/staff/staff_monitor_notify_view.py` | `modules/m03_ui_notify_statistics/client/views/staff_monitor_notify_view.py` | Client View (PySide6) | StaffMonitorView, StaffNotifyInboxView |
| **M03-VIEW-05**| `client/ui/resident/resident_notify_view.py` | `modules/m03_ui_notify_statistics/client/views/resident_notify_view.py` | Client View (PySide6) | ResidentNotifyView (Hộp thư cư dân) |

---

## 2. Danh sách Lớp bọc Tương thích ngược (Facade Adapters)

Để bảo đảm 100% tính nguyên vẹn cho toàn bộ codebase hiện tại, các file cũ được chuyển đổi thành Facade Adapter:
1. `server/handlers/notify_handler.py`: Re-export và ủy quyền xử lý sang `modules.m03_ui_notify_statistics.controllers.notify_controller.NotifyController`.
2. `server/handlers/monitor_admin_handler.py`: Giữ nguyên các chức năng Dashboard (1.1) và Admin (4.2-4.4) của M01; các chức năng Giám sát, Thống kê, Lịch sử ủy quyền sang `self._m03_controller`.
3. `client/ui/main_window.py`: Re-export `MainWindow`.
4. `client/ui/theme/parking_3d_widget.py`: Re-export `Parking3DSceneWidget`.
5. `client/ui/manager/stats_history_view.py`: Re-export các Dialogs và Views quản lý.
6. `client/ui/staff/staff_monitor_notify_view.py`: Re-export các Views nhân viên.
7. `client/ui/resident/resident_notify_view.py`: Re-export `ResidentNotifyView`.
