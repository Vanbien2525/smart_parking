# MODULE 01: CORE NETWORK, DASHBOARD QUẢN LÝ & ADMIN READ-ONLY

> **TRẠNG THÁI HIỆN TẠI:** `HOÀN THÀNH MODULAR MVC (PHASE 3.2 — ĐÃ KIỂM THỬ HEADLESS)`
> **Phụ trách nghiệp vụ:** Nguyễn Văn Biên (Leader) — `@Vanbien2525`
> **Hỗ trợ tái cấu trúc:** Trần Văn Minh — `@VanMinh11033`
> **Nhánh làm việc:** `mvc-support/m01-network` (từ `mvc-refactor` commit `f1af96f`)

---

## 1. TÀI LIỆU ĐẶC TẢ & PHẠM VI NGHIỆP VỤ

- Tài liệu phân công gốc: [docs/plans/01_leader_bien_core_network.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/01_leader_bien_core_network.md)
- Tài liệu cấu trúc & phân quyền: [docs/mvc/MODULE_OWNERSHIP.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/mvc/MODULE_OWNERSHIP.md)

### Phạm vi nghiệp vụ M01:
1. **Hạ tầng Mạng & Giao thức (`server/core/`, `client/network/` & `NetworkCoreService`):**
   - Lõi `ThreadingTCPServer` (`SocketServer`) và `SocketClient` dual-transport (`TCP` + `WSS`).
   - Đóng gói khung tin 4-byte Length-Prefix big-endian + UTF-8 JSON (hỗ trợ tối đa 16MB).
   - Giao thức `system.ping` / Heartbeat 15s, `SessionManager` trên RAM, Timeout Reaper 45s và thu hồi phiên `SESSION_REVOKED`.
   - `Router` điều phối Request/Response, RBAC 4 vai trò và chặn tuyệt đối mọi thao tác ghi của `admin` (`ADMIN_READ_ONLY`).
2. **Dashboard Tổng quan Quản lý (`1.1.1 – 1.1.4`):**
   - `1.1.1` Yêu cầu đang chờ duyệt (đăng ký/sửa/ngừng xe & mua thêm chỗ).
   - `1.1.2` Xe đang gửi (cư dân DB + vãng lai `StateStore`) và chỗ còn trống theo khu vực.
   - `1.1.3` Doanh thu và phí cư dân (hóa đơn tháng, giao dịch thành công, vãng lai trong ngày).
   - `1.1.4` Cảnh báo hệ thống & bãi xe (`error_*.jsonl`, khu vực/vị trí ngừng sử dụng).
3. **Cụm chức năng Admin Read-Only (`4.2 – 4.8`):**
   - `4.2.1 – 4.2.5`: Danh sách tài khoản (ẩn `mat_khau_bam`), chi tiết, lọc Quản lý, trạng thái khóa và lịch sử khóa/mở khóa (`audit_*.jsonl`).
   - `4.3.1 – 4.3.2`: Xem danh sách phiên TCP đang mở trên RAM Server và chi tiết phiên.
   - `4.4.1 – 4.4.3`: Tra cứu 3 loại nhật ký hệ thống JSONL (`audit`, `auth`, `error`).
   - `4.5 – 4.8`: Giao diện `AdminWindow` và `AdminReadOnlyWrapper` gắn `ReadOnlyBanner` và vô hiệu hóa toàn bộ nút đột biến dữ liệu.

---

## 2. CẤU TRÚC THƯ MỤC MODULAR MVC ĐÃ TRIỂN KHAI

```text
modules/m01_core_network/
├── __init__.py
├── README.md
├── models/                                 # Tầng Model & Data Access (Headless)
│   ├── __init__.py
│   ├── session_model.py                    # SessionQueryFilter DTO & tham chiếu ClientSession
│   ├── audit_log_repository.py             # Đóng gói truy vấn 4 loại log JSONL qua FileLogger
│   └── admin_query_repository.py           # BaseRepository truy vấn Parameterized SQL (1.1 & 4.2)
├── services/                               # Tầng Logic Nghiệp vụ (Headless)
│   ├── __init__.py
│   ├── session_service.py                  # Tra cứu phiên RAM 4.3, touch, revoke, push, reap
│   ├── audit_service.py                    # Nghiệp vụ Admin 4.2 & 4.4 (ẩn mật khẩu băm)
│   ├── dashboard_summary_service.py        # Tổng hợp 4 khối KPI Dashboard 1.1
│   └── network_core_service.py             # Phản hồi system.ping & chẩn đoán runtime mạng
├── controllers/                            # Tầng Server Controller (Headless)
│   ├── __init__.py                         # Factory register_m01_routes(...)
│   ├── core_network_controller.py          # Handler system.ping
│   └── monitor_admin_controller.py         # Handler manager.dashboard_summary & admin.*
├── client/                                 # Tầng Client Desktop
│   ├── __init__.py
│   ├── controllers/                        # Client Controllers (BaseClientController, no PySide6)
│   │   ├── __init__.py
│   │   ├── dashboard_controller.py         # DashboardClientController
│   │   └── admin_controller.py             # AdminClientController
│   └── views/                              # Client Views PySide6 (try-except ImportError safe)
│       ├── __init__.py
│       ├── dashboard_view.py               # DashboardView (1.1)
│       ├── admin_views.py                  # AdminAccounts/Sessions/LogsView & AdminReadOnlyWrapper
│       └── admin_window.py                 # AdminWindow (4.2 – 4.8)
└── tests/                                  # Bộ kiểm thử M01
    ├── __init__.py
    ├── test_m01_scaffold.py                # Hợp đồng Base & Package import (2 tests)
    ├── test_server_core.py                 # Framing, RBAC, Multi-client, Gateway, MVC (7 tests)
    ├── test_client_controllers.py          # Client Controllers headless (3 tests)
    └── test_client_admin_views.py          # PySide6 offscreen UI (SKIP nếu thiếu PySide6)
```

---

## 3. DANH MỤC ACTIONS MẠNG M01 ĐẢM NHẬN

| Action | Phân quyền RBAC | Mutation | Tầng xử lý |
| :--- | :--- | :---: | :--- |
| `system.ping` | Công khai (`require_auth=False`) | Không | `CoreNetworkController.handle_ping` |
| `manager.dashboard_summary` | `quan_ly`, `admin` | Không | `MonitorAdminController.handle_dashboard_summary` |
| `admin.list_accounts` | `admin` | Không | `MonitorAdminController.handle_admin_list_accounts` |
| `admin.get_account` | `admin` | Không | `MonitorAdminController.handle_admin_get_account` |
| `admin.account_status_history` | `admin` | Không | `MonitorAdminController.handle_admin_account_history` |
| `admin.list_sessions` | `admin` | Không | `MonitorAdminController.handle_admin_list_sessions` |
| `admin.get_session` | `admin` | Không | `MonitorAdminController.handle_admin_get_session` |
| `admin.query_logs` | `admin` | Không | `MonitorAdminController.handle_admin_query_logs` |

---

## 4. HƯỚNG DẪN KIỂM THỬ

```powershell
# Chạy toàn bộ bộ kiểm thử M01 (12 headless tests + 1 GUI test tự skip nếu thiếu PySide6)
pytest modules/m01_core_network/tests/ -v

# Chạy kiểm thử hồi quy kết hợp M01 + M03 + Shared Foundation
pytest modules/m01_core_network/tests/ modules/m03_ui_notify_statistics/tests/ tests/test_shared_foundation.py -v
```
