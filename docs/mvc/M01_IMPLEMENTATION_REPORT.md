# BÁO CÁO TRIỂN KHAI MODULAR MVC — MODULE M01 (PHASE 3.2)
## Hệ thống Quản lý Bãi đỗ xe Thông minh Chung cư Đào Tiên

- **Thành viên phụ trách nghiệp vụ:** Nguyễn Văn Biên (Leader) — [@Vanbien2525](https://github.com/Vanbien2525)
- **Người hỗ trợ tái cấu trúc:** Trần Văn Minh — [@VanMinh11033](https://github.com/VanMinh11033)
- **Mã Module:** `M01 — Core Network, Dashboard & Admin Read-Only` (`modules/m01_core_network/`)
- **Nhánh làm việc:** `mvc-support/m01-network` (phân nhánh từ `mvc-refactor` tại commit `f1af96f`)
- **Ngày hoàn thiện:** 01/12/2026

---

## 1. PHÂN ĐỊNH RÕ THÀNH PHẦN REFACTOR, TÁI SỬ DỤNG & LEGACY

Để đảm bảo minh bạch kiến trúc (không chỉ bọc wrapper hình thức mà giữ nguyên toàn bộ hợp đồng mạng cho 5 module và Cloud Render), dưới đây là phân loại chính xác từng thành phần thuộc phạm vi M01:

### 1.1. Thành phần ĐÃ REFACTOR hoàn chỉnh sang Modular MVC (`modules/m01_core_network/`)
Toàn bộ nghiệp vụ Dashboard Quản lý (`1.1`), Admin Read-Only (`4.2–4.8`), truy vấn SQL/JSONL và điều phối Client View–Controller đã được tách thành các lớp thực thi độc lập:
1. **Model / Repository Layer (`models/`):**
   - `AdminQueryRepository` (`admin_query_repository.py`, kế thừa `BaseRepository`): Tách toàn bộ 11 câu truy vấn Parameterized SQL (`%s`) cho Dashboard `1.1.1–1.1.4` và Admin `4.2.1–4.2.4` ra khỏi handler cũ; tuyệt đối ẩn `mat_khau_bam` và tự kiểm tra trạng thái `_POOL` tránh treo timeout khi chạy offline/headless.
   - `AuditLogRepository` (`audit_log_repository.py`): Đóng gói truy vấn 4 loại nhật ký `.jsonl` (`audit`, `auth`, `error`, `parking_history`), lần đăng nhập cuối (`4.2.2`), lịch sử khóa/mở khóa (`4.2.5`) và cảnh báo `WARN`/`ERROR` (`1.1.4`).
   - `session_model.py`: Định nghĩa DTO `SessionQueryFilter` và `session_to_public_dict`, tái sử dụng `ClientSession` chuẩn.
2. **Service Layer (`services/`):**
   - `DashboardSummaryService` (`dashboard_summary_service.py`, kế thừa `BaseService`): Tổng hợp 4 khối KPI Dashboard (`pending_requests`, `parking_capacity` kết hợp `StateStore.count_open_visitors()`, `revenue_summary`, `system_alerts`).
   - `AuditService` (`audit_service.py`, kế thừa `BaseService`): Điều phối nghiệp vụ Admin `4.2` & `4.4`, kiểm tra hợp lệ `ma_tai_khoan`, `log_type`, gắn `last_login` và `active_sessions`, ném `shared.base.BusinessError`.
   - `SessionService` (`session_service.py`, kế thừa `BaseService`): Điều phối nghiệp vụ phiên RAM `4.3.1–4.3.2` và các thao tác vòng đời phiên (`touch_session`, `revoke_user_sessions`, `push_to_users`, `push_to_roles`, `reap_stale_sessions`).
   - `NetworkCoreService` (`network_core_service.py`, kế thừa `BaseService`): Tạo payload phản hồi chuẩn `system.ping` và tổng hợp chẩn đoán runtime mạng (`get_runtime_diagnostics`).
3. **Server Controller Layer (`controllers/`):**
   - `CoreNetworkController` (`core_network_controller.py`, kế thừa `BaseController`): Đăng ký và xử lý `Actions.PING` (`system.ping`).
   - `MonitorAdminController` (`monitor_admin_controller.py`, kế thừa `BaseController`): Đăng ký và xử lý 7 actions của M01 (`manager.dashboard_summary`, `admin.list_accounts`, `admin.get_account`, `admin.account_status_history`, `admin.list_sessions`, `admin.get_session`, `admin.query_logs`).
   - `register_m01_routes` (`controllers/__init__.py`): Factory DI khởi tạo trọn gói Repositories -> Services -> Controllers.
4. **Client Controller Layer (`client/controllers/`, không phụ thuộc PySide6):**
   - `DashboardClientController` (`dashboard_controller.py`, kế thừa `BaseClientController`): Gọi `manager.dashboard_summary`, `system.ping`, định dạng tiền tệ VND.
   - `AdminClientController` (`admin_controller.py`, kế thừa `BaseClientController`): Gọi 6 API tra cứu Read-Only của Admin (`4.2–4.4`).
5. **Client View Layer (`client/views/`, PySide6):**
   - `DashboardView` (`dashboard_view.py`), `AdminAccountsView`, `AdminSessionsView`, `AdminLogsView`, `AdminReadOnlyWrapper` (`admin_views.py`), `AdminWindow` (`admin_window.py`): Đã gỡ bỏ lời gọi `self.socket_client.call(...)` trực tiếp khỏi View để ủy quyền qua `DashboardClientController` và `AdminClientController`, giữ nguyên 100% thuộc tính widget và Design DNA.

### 1.2. Thành phần Lõi Mạng được TÁI SỬ DỤNG tại vị trí dùng chung (`server/core/`, `shared/`, `client/network/`)
Theo thiết kế chốt tại [docs/mvc/FILE_MIGRATION_MAP.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/mvc/FILE_MIGRATION_MAP.md) và [docs/mvc/MVC_TARGET_STRUCTURE.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/mvc/MVC_TARGET_STRUCTURE.md), các lõi runtime mạng dùng chung cho **cả 5 module** được giữ nguyên vị trí và tái sử dụng trực tiếp:
- `shared/protocol.py`: Khung tin `[4-byte big-endian length] + [UTF-8 JSON]`, `send_frame`, `recv_frame`, danh mục `Actions`, `PushEvents`, `MsgType`.
- `server/core/socket_server.py`: `SocketServer` và `ParkingTCPServer` (`ThreadingTCPServer`) quản lý luồng TCP worker mỗi kết nối.
- `server/core/router.py`: `Router` định tuyến action, kiểm tra `require_auth`, RBAC `allowed_roles`, chặn mọi thao tác ghi của Admin (`ADMIN_READ_ONLY`) và bắt `shared.base.BusinessError`.
- `server/core/session_manager.py`: `SessionManager` và `ClientSession` quản lý phiên trên RAM, cập nhật `last_heartbeat`, gửi Server Push (`push_to_users`, `push_to_roles`), thu hồi phiên (`SESSION_REVOKED`) và luồng nền `reap_stale_sessions_once` (45s timeout -> `PING_TIMEOUT`).
- `server/core/file_logger.py` & `server/core/state_store.py`: Ghi/truy vấn 4 file `.jsonl` theo ngày và đồng bộ `active_vang_lai.json`.
- `server/main.py` & `server/gateway.py`: TCP Server entrypoint và FastAPI WebSocket Gateway (`/`, `/health`, `/ready`, `/ws`).
- `client/network/socket_client.py`: Dual-transport TCP / WSS (`_SocketReaderThread`, `_WebSocketReaderThread`, `QTimer` ping 15s).

### 1.3. Thành phần Legacy / Facade còn giữ lại để tương thích ngược
- [server/handlers/monitor_admin_handler.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/server/handlers/monitor_admin_handler.py): Facade Adapter được `server/main.py` và `tests/test_leader_core.py` gọi trực tiếp. Khởi tạo và ủy quyền toàn bộ nghiệp vụ M01 sang `MonitorAdminController` / `DashboardSummaryService`, đồng thời **giữ nguyên toàn vẹn** phần Facade của M03 (`_m03_controller`, `handle_monitor_*`, `handle_stats_*`, `handle_history_*`).
- [client/ui/manager/dashboard_view.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/client/ui/manager/dashboard_view.py), [client/ui/admin/admin_views.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/client/ui/admin/admin_views.py), [client/ui/admin/admin_window.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/client/ui/admin/admin_window.py): Re-export trực tiếp các lớp View từ `modules.m01_core_network.client.views.*` (**đã loại bỏ `try/except ImportError`** để không che giấu lỗi import).
- `tests/test_leader_core.py`: Giữ nguyên bộ kiểm thử tích hợp gốc ở `tests/` song song với bộ test tách lớp trong `modules/m01_core_network/tests/`.
- Các handler thuộc M02, M04, M05 chưa tái cấu trúc trong phạm vi Phase 3.2.

---

## 2. KIỂM TRA CÔ LẬP HEADLESS & PACKAGE `__init__.py`

- `modules/__init__.py`, `modules/m01_core_network/__init__.py`, `modules/m01_core_network/client/__init__.py`: Tuyệt đối **không eager-import** `views/` hay `PySide6`.
- Các Facade giao diện cũ (`client/ui/admin/admin_views.py`, `client/ui/admin/admin_window.py`, `client/ui/manager/dashboard_view.py`) và `modules/m01_core_network/client/views/__init__.py` sử dụng re-export trực tiếp; Server headless không import `client.views`, nên không gặp `ModuleNotFoundError` trên Render mà vẫn phát hiện ngay lỗi import thực sự ở Client.
- Tổng số **92 Actions** trên `build_server_context().router` được bảo toàn 100%.

---

## 3. TỔNG HỢP KẾT QUẢ KIỂM THỬ

- **Trước chỉnh sửa cuối (trên môi trường PySide6 `.venv`):**
  - Bộ 35 bài (`M01` 13/13, `M03` 14/14, `Shared Foundation` 8/8, gồm `GUI Offscreen` 1/1 & `GUI class imports` PASS): **35/35 PASSED (0 FAIL, 0 SKIP) trong 7.20 giây**.
- **Sau chỉnh sửa cuối (bỏ `try/except ImportError` tại 3 Facade giao diện & `views/__init__.py`):**
  - **Môi trường `.venv` PySide6 (`QT_QPA_PLATFORM=offscreen`):**
    - GUI class imports (Facade & Modular): **PASS**
    - Bộ 35 bài (`M01` 13/13, `M03` 14/14, `Shared Foundation` 8/8, `GUI Offscreen` 1/1): **35/35 PASSED (0 FAIL, 0 SKIP) trong 4.01 giây**.
    - Bộ kiểm thử gốc `tests/test_leader_core.py`: **10/10 PASSED trong 4.32 giây**.
  - **Môi trường Python Headless (không cài `PySide6`):**
    - Headless import audit (`modules`, `m01_core_network`, `server.main`, `server.gateway`): **PASS** (`'PySide6' not in sys.modules`, **92 actions**).
    - Bộ kiểm thử headless (M01 12 + M03 14 + Shared Foundation 8 + M02/M04/M05 Scaffolds 6): **40/40 PASSED trong 1.72 giây**.

---

## 4. VẤN ĐỀ CHƯA XỬ LÝ & RỦI RO CÒN TỒN TẠI

1. **Kiểm thử Neon PostgreSQL thật (`test_client_server.py`):** Chưa chạy trong phiên này do workspace không chứa `.env` kết nối Neon và tuân thủ quy tắc an toàn production.
2. **Các module M02, M04, M05:** Vẫn giữ handlers cũ (chưa thuộc phạm vi triển khai Phase 3.2).
