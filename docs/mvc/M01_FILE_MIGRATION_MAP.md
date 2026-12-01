# BẢN ĐỒ CHUYỂN DỊCH TẬP TIN — MODULE M01 (PHASE 3.2)

- **Phụ trách nghiệp vụ:** Nguyễn Văn Biên (@Vanbien2525)
- **Hỗ trợ tái cấu trúc:** Trần Văn Minh (@VanMinh11033)
- **Nhánh làm việc:** `mvc-support/m01-network`

---

## 1. BẢNG ÁNH XẠ FILE MÃ NGUỒN M01

| Thành phần cũ | Đường dẫn cũ | Đường dẫn Modular MVC mới | Phân tầng MVC | Ghi chú tương thích ngược (Facade) |
| :--- | :--- | :--- | :--- | :--- |
| Session entity & filter | `server/core/session_manager.py` *(cấu trúc phiên)* | `modules/m01_core_network/models/session_model.py` | Model / DTO | Giữ nguyên `ClientSession` tại `server/core/session_manager.py`, re-export & bổ sung `SessionQueryFilter`. |
| Nhật ký JSONL (4.2.2, 4.2.5, 4.4) | `server/handlers/monitor_admin_handler.py` *(truy vấn `file_logger`)* | `modules/m01_core_network/models/audit_log_repository.py` | Model / Repository | Đóng gói `FileLogger` phục vụ `AuditService` và `DashboardSummaryService`. |
| Truy vấn SQL Dashboard 1.1 & Tài khoản 4.2 | `server/handlers/monitor_admin_handler.py` *(dòng 126–448 cũ)* | `modules/m01_core_network/models/admin_query_repository.py` | Model / Repository | Kế thừa `BaseRepository`, 100% Parameterized SQL, ẩn `mat_khau_bam`. |
| Quản lý phiên RAM 4.3 & Push | `server/core/session_manager.py` + `monitor_admin_handler.py` | `modules/m01_core_network/services/session_service.py` | Server Service | Kế thừa `BaseService`, phục vụ Admin 4.3 và điều phối vòng đời phiên. |
| Nghiệp vụ Admin Tài khoản & Logs (4.2, 4.4) | `server/handlers/monitor_admin_handler.py` *(dòng 357–562 cũ)* | `modules/m01_core_network/services/audit_service.py` | Server Service | Kế thừa `BaseService`, tách biệt kiểm tra đầu vào & tổng hợp từ 2 Repo. |
| Tổng hợp KPI Dashboard 1.1 | `server/handlers/monitor_admin_handler.py` *(dòng 75–352 cũ)* | `modules/m01_core_network/services/dashboard_summary_service.py` | Server Service | Kế thừa `BaseService`, tổng hợp 4 khối KPI 1.1.1 – 1.1.4. |
| Giao thức PING & Runtime Core | `server/core/router.py` *(PING)* | `modules/m01_core_network/services/network_core_service.py` | Server Service | Giữ nguyên `Router` ở `server/core/router.py`, bổ sung service chẩn đoán mạng. |
| Handler PING | `server/core/router.py` | `modules/m01_core_network/controllers/core_network_controller.py` | Server Controller | Kế thừa `BaseController`, đăng ký `Actions.PING`. |
| Handler Dashboard & Admin | `server/handlers/monitor_admin_handler.py` *(phần M01)* | `modules/m01_core_network/controllers/monitor_admin_controller.py` | Server Controller | Kế thừa `BaseController`; `server/handlers/monitor_admin_handler.py` làm Facade giữ cả M01 & M03. |
| Gọi mạng trong `DashboardView` | `client/ui/manager/dashboard_view.py` | `modules/m01_core_network/client/controllers/dashboard_controller.py` | Client Controller | Kế thừa `BaseClientController`, không phụ thuộc PySide6. |
| Gọi mạng trong `AdminViews` | `client/ui/admin/admin_views.py` | `modules/m01_core_network/client/controllers/admin_controller.py` | Client Controller | Kế thừa `BaseClientController`, không phụ thuộc PySide6. |
| Giao diện Dashboard 1.1 | `client/ui/manager/dashboard_view.py` | `modules/m01_core_network/client/views/dashboard_view.py` | Client View (PySide6) | `client/ui/manager/dashboard_view.py` re-export `DashboardView`. |
| Giao diện Admin 4.2–4.8 | `client/ui/admin/admin_views.py` | `modules/m01_core_network/client/views/admin_views.py` | Client View (PySide6) | `client/ui/admin/admin_views.py` re-export toàn bộ dialog & view Admin. |
| Cửa sổ Admin Shell | `client/ui/admin/admin_window.py` | `modules/m01_core_network/client/views/admin_window.py` | Client View (PySide6) | `client/ui/admin/admin_window.py` re-export `AdminWindow`. |
| Bộ kiểm thử M01 | `tests/test_leader_core.py` | `modules/m01_core_network/tests/test_server_core.py`<br>`modules/m01_core_network/tests/test_client_controllers.py`<br>`modules/m01_core_network/tests/test_client_admin_views.py` | Server Test<br>Client Ctrl Test<br>Client UI Test | Tách riêng kiểm thử backend/controller headless và kiểm thử GUI PySide6. |

---

## 2. THÀNH PHẦN CORE DÙNG CHUNG ĐƯỢC GIỮ NGUYÊN VỊ TRÍ

Để bảo toàn ổn định cho toàn bộ 5 module, Cloud Gateway và các bài test tích hợp:
- `shared/protocol.py`, `shared/constants.py`, `shared/validators.py`, `shared/base.py`
- `server/core/router.py`, `server/core/socket_server.py`, `server/core/session_manager.py`, `server/core/file_logger.py`, `server/core/state_store.py`, `server/core/otp_service.py`
- `server/main.py`, `server/gateway.py`, `client/network/socket_client.py`
- Toàn bộ cây `modules/m03_ui_notify_statistics/` (PR #7) được giữ nguyên 100%.
