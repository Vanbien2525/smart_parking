# Module M03: UI Shell, Thông báo Khẩn cấp & Thống kê Giám sát

## 1. Thông tin Thành viên Phụ trách
- **Thành viên:** Trần Văn Minh
- **GitHub:** [@VanMinh11033](https://github.com/VanMinh11033)
- **Nhánh phát triển:** `mvc/m03-minh`
- **Nhánh tích hợp:** `mvc-refactor`
- **Trạng thái:** Đã triển khai hoàn chỉnh kiến trúc Modular MVC (100% Hoàn thành & Đã kiểm thử).

---

## 2. Phạm vi Nghiệp vụ Đảm nhận

Module M03 đóng vai trò trung tâm về trải nghiệm người dùng và luồng thông báo thời gian thực của hệ thống:
1. **Khung giao diện chính (UI Shell):** Cửa sổ làm việc trung tâm `MainWindow` cho 4 vai trò (Quản lý, Nhân viên, Cư dân, Admin) kèm Topbar, Sidebar co giãn, EmergencyBanner và phân phối sự kiện mạng (Push events).
2. **Quy trình Thông báo & Cảnh báo Khẩn cấp (Workflow 01 — 1.10, 2.7, 3.6):**
   - Soạn và lưu bản nháp thông báo tạm trên RAM Server (1.10.1).
   - Phát thông báo Push WebSocket/TCP thời gian thực và ghi nhận trạng thái tiếp nhận (1.10.2).
   - Cơ chế tự động thử gửi lại (Retry) khi phát hiện mất kết nối socket (1.10.2).
   - Hộp thư cá nhân, xem chi tiết, đánh dấu đã đọc và xác nhận tiếp nhận khẩn cấp (ACK) (2.7, 3.6).
3. **Giám sát Bãi xe 2D/3D (1.6 & 2.6):**
   - Theo dõi danh sách xe đang gửi (cư dân + khách vãng lai từ StateStore).
   - Quản lý ô đỗ trống, ô đã phân bổ và ô đang có xe.
   - Sa bàn 3D tương tác `Parking3DSceneWidget` (chiếu isometric thuần PySide6 QPainter, 60fps, hỗ trợ xoay, zoom, pan và click ô đỗ).
4. **Thống kê Báo cáo Biểu đồ (1.8):**
   - Thống kê số lượt xe vào/ra theo ngày và khu vực (1.8.1).
   - Biểu đồ so sánh tỷ trọng xe Cư dân vs Khách vãng lai theo loại xe (1.8.2).
   - Báo cáo doanh thu theo kỳ (ngày/tháng) phân tách phí tháng cư dân và vãng lai (1.8.3).
5. **Tra cứu Lịch sử Xe Vào / Ra (1.9):**
   - Tra cứu lượt xe vào kèm ảnh camera nhận diện biển số (1.9.1).
   - Tra cứu lượt xe ra kèm biên lai thu tiền và nhân viên trực (1.9.2).
   - Đối chiếu chi tiết 2 ảnh vào/ra phục vụ kiểm soát an ninh (1.9.3).

---

## 3. Cấu trúc Thư mục Modular MVC

```
modules/m03_ui_notify_statistics/
├── models/                     # Tầng Model & Data Access (BaseRepository)
│   ├── notification_repository.py  # Truy vấn thong_bao, nguoi_nhan_thong_bao
│   ├── monitor_repository.py       # Truy vấn khu_vuc, vi_tri_do, quan_ly_xe
│   ├── statistics_repository.py    # Truy vấn bao_cao_luot, giao_dich, nhan_vien
│   └── __init__.py
├── services/                   # Tầng Logic Nghiệp vụ (BaseService)
│   ├── notification_service.py     # Quản lý bản nháp RAM, phát Push, retry, hộp thư, ACK
│   ├── monitor_service.py          # Ghép nối DB với StateStore, tổng hợp bản đồ 2D/3D
│   ├── statistics_service.py       # Tổng hợp log file parking_history & CSDL
│   └── __init__.py
├── controllers/                # Tầng Server Controllers (BaseController)
│   ├── notify_controller.py        # Điều phối 8 actions NOTIFY_*
│   ├── monitor_stats_controller.py # Điều phối 10 actions MONITOR_*, STATS_*, HISTORY_*
│   └── __init__.py                 # Factory register_m03_routes
├── client/                     # Tầng Client (PySide6 Desktop Application)
│   ├── controllers/            # Tầng Client Controllers (BaseClientController)
│   │   ├── main_window_controller.py   # Quản lý Push events & trạng thái UI Shell
│   │   ├── notification_controller.py  # Gọi API thông báo & hộp thư
│   │   ├── monitor_controller.py       # Gọi API giám sát ô đỗ & bản đồ
│   │   ├── statistics_controller.py    # Gọi API biểu đồ thống kê & lịch sử
│   │   └── __init__.py
│   ├── views/                  # Tầng Client Views (Giao diện PySide6)
│   │   ├── main_window.py              # MainWindow điều phối 4 vai trò
│   │   ├── parking_3d_widget.py        # Sa bàn 3D tương tác thuần QPainter
│   │   ├── stats_history_view.py       # ManagerMonitorView, StatsView, HistoryView, NotifyView
│   │   ├── staff_monitor_notify_view.py# StaffMonitorView, StaffNotifyInboxView
│   │   ├── resident_notify_view.py     # ResidentNotifyView
│   │   └── __init__.py
│   └── __init__.py
├── tests/                      # Tầng Kiểm thử Đơn vị & Hợp đồng (Headless)
│   ├── test_server_notify_stats.py     # Kiểm thử Repositories, Services, Server Controllers
│   ├── test_client_controllers.py      # Kiểm thử Client Controllers với MockSocketClient
│   ├── test_m03_scaffold.py            # Kiểm thử hợp đồng kiến trúc Base
│   └── __init__.py
├── README.md
└── __init__.py
```

---

## 4. Danh sách Actions Mạng M03 Đảm nhận

| Action Name | Phân quyền RBAC | Mutation | Mô tả chức năng |
|-------------|-----------------|----------|-----------------|
| `notify.save_draft` | Quản lý | Có | Lưu bản nháp thông báo tạm trên RAM Server |
| `notify.publish` | Quản lý | Có | Phát thông báo Push thời gian thực và lưu bảng 17-18 |
| `notify.retry_failed` | Quản lý | Có | Thử gửi lại thông báo cho người nhận thất bại |
| `notify.list_sent` | Quản lý, Admin | Không | Danh sách thông báo đã gửi kèm thống kê chi tiết |
| `notify.my_inbox` | Cả 4 vai trò | Không | Hộp thư cá nhân, tự động xác nhận tiếp nhận |
| `notify.get_detail` | Cả 4 vai trò | Không | Xem chi tiết nội dung thông báo cá nhân |
| `notify.mark_read` | Nhân viên, Cư dân, Quản lý | Có | Đánh dấu đã đọc thông báo |
| `notify.ack_emergency`| Nhân viên, Cư dân, Quản lý | Có | Xác nhận tiếp nhận cảnh báo khẩn cấp (Workflow 01) |
| `monitor.active_parkings` | Quản lý, Nhân viên, Admin | Không | Danh sách xe đang gửi (Cư dân DB + Vãng lai RAM) |
| `monitor.available_slots` | Quản lý, Nhân viên, Admin | Không | Danh sách các chỗ đỗ đang còn trống |
| `monitor.occupied_slots` | Quản lý, Nhân viên, Admin | Không | Danh sách vị trí có xe đỗ kèm biển số |
| `monitor.overview_map` | Quản lý, Nhân viên, Admin | Không | Toàn bộ dữ liệu ô đỗ & khu vực để render 2D/3D |
| `stats.vehicle_turns` | Quản lý, Admin | Không | Thống kê lượt xe vào/ra theo ngày và khu vực |
| `stats.resident_vs_visitor` | Quản lý, Admin | Không | So sánh lượt xe Cư dân vs Vãng lai |
| `stats.revenue` | Quản lý, Admin | Không | Báo cáo doanh thu theo ngày/tháng |
| `history.entries` | Quản lý, Admin, Nhân viên | Không | Lịch sử xe vào bãi kèm ảnh nhận diện |
| `history.exits` | Quản lý, Admin, Nhân viên | Không | Lịch sử xe ra bãi kèm tiền thu |
| `history.session_detail` | Quản lý, Admin, Nhân viên | Không | Chi tiết lượt gửi kèm 2 ảnh đối chiếu vào/ra |

---

## 5. Hướng dẫn Kiểm thử (Test Guide)

Tất cả các bài kiểm thử của M03 được thiết kế chạy **100% độc lập, headless, không phụ thuộc CSDL Neon thật và không yêu cầu card đồ họa**:

```powershell
# Chạy toàn bộ test suite của M03 (14 bài kiểm thử)
pytest modules/m03_ui_notify_statistics/tests/ -v

# Chạy riêng kiểm thử Server (Repositories, Services, Server Controllers)
pytest modules/m03_ui_notify_statistics/tests/test_server_notify_stats.py -v

# Chạy riêng kiểm thử Client Controllers (Mock Socket)
pytest modules/m03_ui_notify_statistics/tests/test_client_controllers.py -v
```

Kết quả thực thi kiểm thử: **14/14 tests PASSED (100%)**.
