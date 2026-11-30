# BẢNG ÁNH XẠ DI CHUYỂN FILE CHI TIẾT (FILE MIGRATION MAP)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. NGUYÊN TẮC DI CHUYỂN VÀ BẢO TOÀN TÍNH TƯƠNG THÍCH

1. **Phân rã đơn trách nhiệm:** Mỗi "God Handler" cũ được tách thành các file **Model / Repository** (truy vấn SQL), **Service** (nghiệp vụ logic) và **Controller** (bóc tách request, gọi service).
2. **Facade Wrapper Pattern:** Mọi file cũ tại `server/handlers/` và `client/ui/` sẽ **không bị xóa bỏ hoàn toàn** mà được giữ lại làm lớp bọc tương thích ngược (Facade / Adapter Wrapper). Khi một module bên ngoài import đường dẫn cũ, file wrapper sẽ import và chuyển tiếp sang đường dẫn modular mới.
3. **Không tạo circular imports:** Chiều phụ thuộc luôn đi từ `Controller -> Service -> Model -> Database`. Không cho phép `Model` gọi ngược lên `Service` hay `Controller`.

---

## 2. BẢNG ÁNH XẠ TOÀN BỘ FILE MÃ NGUỒN HIỆN CÓ

| STT | File hiện tại | Vị trí Modular MVC mới | Phân tầng MVC | Module & Người phụ trách | Chiến lược tương thích ngược (Facade) |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **I** | **TẦNG NỀN TẢNG DÙNG CHUNG (SHARED & CORE RUNTIME)** | | | | |
| 1 | `shared/protocol.py` | `shared/protocol.py` | Shared Contract | Shared (Leader) | Giữ nguyên tại chỗ. Tất cả module import trực tiếp. |
| 2 | `shared/constants.py` | `shared/constants.py` | Shared Enums | Shared (Leader) | Giữ nguyên tại chỗ. Khớp 18 bảng CSDL. |
| 3 | `shared/validators.py` | `shared/validators.py` | Shared Utils | Shared (Leader) | Giữ nguyên tại chỗ. Chuẩn hóa biển số, CCCD, OTP. |
| 4 | `server/core/router.py` | `server/core/router.py` | Core Dispatcher | Shared (Leader) | Giữ nguyên. Quản lý phân quyền RBAC và dispatch. |
| 5 | `server/core/session_manager.py` | `server/core/session_manager.py` | Core Runtime | M01 (Leader) | Giữ nguyên. Quản lý phiên kết nối RAM. |
| 6 | `server/core/file_logger.py` | `server/core/file_logger.py` | Core Logging | M01 (Leader) | Giữ nguyên. Ghi append-only 4 loại file `.jsonl`. |
| 7 | `server/core/state_store.py` | `server/core/state_store.py` | Core Cache | M01 (Leader) | Giữ nguyên. Đồng bộ `active_vang_lai.json`. |
| 8 | `server/core/otp_service.py` | `server/core/otp_service.py` | Core Email | M01 & M02 | Giữ nguyên. Quản lý OTP RAM & gửi mail SMTP/Resend. |
| 9 | `server/db.py` | `server/db.py` | Database Pool | M02 (Hậu) | Giữ nguyên. Cung cấp connection pool và `transaction()`. |
| 10 | `client/network/socket_client.py` | `client/network/socket_client.py` | Client Network | M01 (Leader) | Giữ nguyên. Quản lý dual-transport TCP / WSS. |
| 11 | `client/ui/theme/*` | `client/ui/theme/*` | Design DNA | Shared (Minh) | Giữ nguyên tokens, components, QSS dùng chung. |
| **II** | **MODULE 01: CORE NETWORK, DASHBOARD & ADMIN (BIÊN)** | | | | |
| 12 | `server/handlers/monitor_admin_handler.py` *(phần Dashboard 1.1)* | `modules/m01_core_network/models/admin_query_repository.py`<br>`modules/m01_core_network/services/dashboard_summary_service.py`<br>`modules/m01_core_network/controllers/monitor_admin_controller.py` | Model<br>Service<br>Controller | **M01 — Biên** | `server/handlers/monitor_admin_handler.py` wrap và re-export `monitor_admin_controller`. |
| 13 | `server/handlers/monitor_admin_handler.py` *(phần Admin 4.2–4.4)* | `modules/m01_core_network/models/audit_log_repository.py`<br>`modules/m01_core_network/services/audit_service.py` | Model<br>Service | **M01 — Biên** | Tách truy vấn JSONL và RAM session khỏi Controller. |
| 14 | `client/ui/manager/dashboard_view.py` | `modules/m01_core_network/client/views/dashboard_view.py`<br>`modules/m01_core_network/client/controllers/dashboard_controller.py` | View<br>Client Ctrl | **M01 — Biên** | `client/ui/manager/dashboard_view.py` wrap view mới. |
| 15 | `client/ui/admin/admin_views.py` | `modules/m01_core_network/client/views/admin_views.py`<br>`modules/m01_core_network/client/controllers/admin_controller.py` | View<br>Client Ctrl | **M01 — Biên** | `client/ui/admin/admin_views.py` wrap view mới. |
| 16 | `client/ui/admin/admin_window.py` | `modules/m01_core_network/client/views/admin_window.py` | View (Shell) | **M01 — Biên** | `client/ui/admin/admin_window.py` wrap window mới. |
| **III** | **MODULE 02: DATABASE, AUTH, HR, INFRA, PRICING & BILLING (HẬU)** | | | | |
| 17 | `server/handlers/auth_handler.py` *(phần Auth 1.2, 2.1, 3.1, 4.1)* | `modules/m02_auth_database_infra/models/account_repository.py`<br>`modules/m02_auth_database_infra/services/auth_service.py`<br>`modules/m02_auth_database_infra/controllers/auth_controller.py` | Model<br>Service<br>Controller | **M02 — Hậu** | `server/handlers/auth_handler.py` wrap và re-export `auth_controller` & `hr_controller`. |
| 18 | `server/handlers/auth_handler.py` *(phần Nhân sự 1.3)* | `modules/m02_auth_database_infra/models/resident_repository.py`<br>`modules/m02_auth_database_infra/models/staff_repository.py`<br>`modules/m02_auth_database_infra/services/hr_service.py`<br>`modules/m02_auth_database_infra/controllers/hr_controller.py` | Model<br>Model<br>Service<br>Controller | **M02 — Hậu** | Tách auto-upsert `can_ho` và transaction sang Repository. |
| 19 | `server/handlers/infra_handler.py` *(phần Khu vực & Vị trí 1.4.5–14)* | `modules/m02_auth_database_infra/models/zone_repository.py`<br>`modules/m02_auth_database_infra/models/slot_repository.py`<br>`modules/m02_auth_database_infra/services/infra_service.py`<br>`modules/m02_auth_database_infra/controllers/infra_controller.py` | Model<br>Model<br>Service<br>Controller | **M02 — Hậu** | `server/handlers/infra_handler.py` wrap và re-export `infra_controller` & `pricing_controller`. |
| 20 | `server/handlers/infra_handler.py` *(phần Bảng giá 1.5)* | `modules/m02_auth_database_infra/models/pricing_repository.py`<br>`modules/m02_auth_database_infra/services/pricing_service.py`<br>`modules/m02_auth_database_infra/controllers/pricing_controller.py` | Model<br>Service<br>Controller | **M02 — Hậu** | Tách logic kiểm tra đơn giá sang Repository & Service. |
| 21 | `server/handlers/billing_handler.py` *(phần Hóa đơn 3.5 & Thu phí 1.7)* | `modules/m02_auth_database_infra/models/billing_repository.py`<br>`modules/m02_auth_database_infra/services/billing_service.py`<br>`modules/m02_auth_database_infra/controllers/billing_controller.py` | Model<br>Service<br>Controller | **M02 — Hậu** | `server/handlers/billing_handler.py` wrap và re-export `billing_controller`. |
| 22 | `client/ui/auth/login_dialog.py` | `modules/m02_auth_database_infra/client/views/login_dialog.py`<br>`modules/m02_auth_database_infra/client/controllers/auth_client_controller.py` | View<br>Client Ctrl | **M02 — Hậu** | `client/ui/auth/login_dialog.py` wrap dialog mới. |
| 23 | `client/ui/auth/forgot_password_dialog.py` | `modules/m02_auth_database_infra/client/views/forgot_password_dialog.py` | View | **M02 — Hậu** | `client/ui/auth/forgot_password_dialog.py` wrap dialog mới. |
| 24 | `client/ui/auth/profile_view.py` | `modules/m02_auth_database_infra/client/views/profile_view.py` | View | **M02 — Hậu** | `client/ui/auth/profile_view.py` wrap view mới. |
| 25 | `client/ui/manager/hr_view.py` | `modules/m02_auth_database_infra/client/views/hr_view.py`<br>`modules/m02_auth_database_infra/client/controllers/hr_client_controller.py` | View<br>Client Ctrl | **M02 — Hậu** | `client/ui/manager/hr_view.py` wrap view mới. |
| 26 | `client/ui/manager/infra_pricing_view.py` | `modules/m02_auth_database_infra/client/views/infra_pricing_view.py`<br>`modules/m02_auth_database_infra/client/controllers/infra_client_controller.py` | View<br>Client Ctrl | **M02 — Hậu** | `client/ui/manager/infra_pricing_view.py` wrap view mới. |
| 27 | `client/ui/resident/bills_payment_view.py` | `modules/m02_auth_database_infra/client/views/bills_payment_view.py`<br>`modules/m02_auth_database_infra/client/controllers/billing_client_controller.py` | View<br>Client Ctrl | **M02 — Hậu** | `client/ui/resident/bills_payment_view.py` wrap view mới. |
| 28 | `client/ui/manager/finance_view.py` | `modules/m02_auth_database_infra/client/views/finance_view.py` | View | **M02 — Hậu** | `client/ui/manager/finance_view.py` wrap view mới. |
| **IV** | **MODULE 03: UI SHELL, NOTIFY, MONITOR 2D/3D & STATS (MINH)** | | | | |
| 29 | `server/handlers/notify_handler.py` | `modules/m03_ui_notify_statistics/models/notification_repository.py`<br>`modules/m03_ui_notify_statistics/services/notification_service.py`<br>`modules/m03_ui_notify_statistics/controllers/notify_controller.py` | Model<br>Service<br>Controller | **M03 — Minh** | `server/handlers/notify_handler.py` wrap và re-export `notify_controller`. |
| 30 | `server/handlers/monitor_admin_handler.py` *(phần Giám sát 1.6/2.6, Stats 1.8, Lịch sử 1.9)* | `modules/m03_ui_notify_statistics/models/monitor_repository.py`<br>`modules/m03_ui_notify_statistics/models/statistics_repository.py`<br>`modules/m03_ui_notify_statistics/services/monitor_service.py`<br>`modules/m03_ui_notify_statistics/services/statistics_service.py`<br>`modules/m03_ui_notify_statistics/controllers/monitor_stats_controller.py` | Model<br>Model<br>Service<br>Service<br>Controller | **M03 — Minh** | Tách độc lập logic sơ đồ và biểu đồ sang module M03. |
| 31 | `client/ui/main_window.py` | `modules/m03_ui_notify_statistics/client/views/main_window.py`<br>`modules/m03_ui_notify_statistics/client/controllers/main_window_controller.py` | View (Shell)<br>Client Ctrl | **M03 — Minh** | `client/ui/main_window.py` wrap window mới. |
| 32 | `client/ui/theme/parking_3d_widget.py` | `modules/m03_ui_notify_statistics/client/views/parking_3d_widget.py`<br>`modules/m03_ui_notify_statistics/client/controllers/monitor_client_controller.py` | View (3D)<br>Client Ctrl | **M03 — Minh** | `client/ui/theme/parking_3d_widget.py` wrap widget mới. |
| 33 | `client/ui/manager/stats_history_view.py` | `modules/m03_ui_notify_statistics/client/views/stats_history_view.py` | View | **M03 — Minh** | `client/ui/manager/stats_history_view.py` wrap view mới. |
| 34 | `client/ui/staff/staff_monitor_notify_view.py` | `modules/m03_ui_notify_statistics/client/views/staff_monitor_notify_view.py` | View | **M03 — Minh** | `client/ui/staff/staff_monitor_notify_view.py` wrap view mới. |
| 35 | `client/ui/resident/resident_notify_view.py` | `modules/m03_ui_notify_statistics/client/views/resident_notify_view.py` | View | **M03 — Minh** | `client/ui/resident/resident_notify_view.py` wrap view mới. |
| **V** | **MODULE 04: VEHICLE LIFECYCLE, APPROVAL & SLOTS (LONG)** | | | | |
| 36 | `server/handlers/vehicle_handler.py` | `modules/m04_vehicle_approval_slots/models/vehicle_repository.py`<br>`modules/m04_vehicle_approval_slots/models/vehicle_request_repository.py`<br>`modules/m04_vehicle_approval_slots/models/extra_slot_repository.py`<br>`modules/m04_vehicle_approval_slots/models/slot_allocation_repository.py`<br>`modules/m04_vehicle_approval_slots/services/vehicle_service.py`<br>`modules/m04_vehicle_approval_slots/services/vehicle_approval_service.py`<br>`modules/m04_vehicle_approval_slots/services/extra_slot_service.py`<br>`modules/m04_vehicle_approval_slots/services/slot_revocation_service.py`<br>`modules/m04_vehicle_approval_slots/services/vehicle_lookup_service.py`<br>`modules/m04_vehicle_approval_slots/controllers/vehicle_controller.py` | Model<br>Model<br>Model<br>Model<br>Service<br>Service<br>Service<br>Service<br>Service<br>Controller | **M04 — Long** | `server/handlers/vehicle_handler.py` wrap và re-export `vehicle_controller`. Phân rã hoàn toàn file 2,090 dòng cũ thành 4 Repositories và 5 Services chuyên biệt. |
| 37 | `client/ui/resident/vehicle_view.py` | `modules/m04_vehicle_approval_slots/client/views/vehicle_view.py`<br>`modules/m04_vehicle_approval_slots/client/controllers/vehicle_client_controller.py` | View<br>Client Ctrl | **M04 — Long** | `client/ui/resident/vehicle_view.py` wrap view mới. |
| 38 | `client/ui/manager/vehicle_approval_view.py` | `modules/m04_vehicle_approval_slots/client/views/vehicle_approval_view.py`<br>`modules/m04_vehicle_approval_slots/client/controllers/approval_client_controller.py` | View<br>Client Ctrl | **M04 — Long** | `client/ui/manager/vehicle_approval_view.py` wrap view mới. |
| 39 | `client/ui/manager/slot_picker_dialog.py` | `modules/m04_vehicle_approval_slots/client/views/slot_picker_dialog.py` | View (Dialog) | **M04 — Long** | `client/ui/manager/slot_picker_dialog.py` wrap dialog mới. |
| 40 | `client/ui/resident/extra_slot_view.py` | `modules/m04_vehicle_approval_slots/client/views/extra_slot_view.py` | View | **M04 — Long** | `client/ui/resident/extra_slot_view.py` wrap view mới. |
| 41 | `client/ui/resident/vehicle_lookup_view.py` | `modules/m04_vehicle_approval_slots/client/views/vehicle_lookup_view.py`<br>`modules/m04_vehicle_approval_slots/client/controllers/lookup_client_controller.py` | View<br>Client Ctrl | **M04 — Long** | `client/ui/resident/vehicle_lookup_view.py` wrap view mới. |
| **VI** | **MODULE 05: GATE IN/OUT, CAMERA & AI OCR (NY)** | | | | |
| 42 | `server/handlers/gate_handler.py` | `modules/m05_gate_ai_ocr/models/gate_repository.py`<br>`modules/m05_gate_ai_ocr/models/shift_repository.py`<br>`modules/m05_gate_ai_ocr/models/visitor_session_repository.py`<br>`modules/m05_gate_ai_ocr/services/gate_in_service.py`<br>`modules/m05_gate_ai_ocr/services/gate_out_service.py`<br>`modules/m05_gate_ai_ocr/services/shift_service.py`<br>`modules/m05_gate_ai_ocr/services/staff_lookup_service.py`<br>`modules/m05_gate_ai_ocr/controllers/gate_controller.py` | Model<br>Model<br>Model<br>Service<br>Service<br>Service<br>Service<br>Controller | **M05 — Ny** | `server/handlers/gate_handler.py` wrap và re-export `gate_controller`. Phân rã file 1,797 dòng cũ thành 3 Repositories và 4 Services. |
| 43 | `client/ai/camera_worker.py` | `modules/m05_gate_ai_ocr/client/ai/camera_worker.py` | Client AI | **M05 — Ny** | `client/ai/camera_worker.py` wrap worker mới. |
| 44 | `client/ai/plate_recognizer.py` | `modules/m05_gate_ai_ocr/client/ai/plate_recognizer.py` | Client AI | **M05 — Ny** | `client/ai/plate_recognizer.py` wrap recognizer mới. |
| 45 | `client/ui/staff/gate_in_view.py` | `modules/m05_gate_ai_ocr/client/views/gate_in_view.py`<br>`modules/m05_gate_ai_ocr/client/controllers/gate_in_controller.py` | View<br>Client Ctrl | **M05 — Ny** | `client/ui/staff/gate_in_view.py` wrap view mới. |
| 46 | `client/ui/staff/gate_out_view.py` | `modules/m05_gate_ai_ocr/client/views/gate_out_view.py`<br>`modules/m05_gate_ai_ocr/client/controllers/gate_out_controller.py` | View<br>Client Ctrl | **M05 — Ny** | `client/ui/staff/gate_out_view.py` wrap view mới. |
| 47 | `client/ui/staff/shift_revenue_view.py` | `modules/m05_gate_ai_ocr/client/views/shift_revenue_view.py`<br>`modules/m05_gate_ai_ocr/client/controllers/shift_controller.py` | View<br>Client Ctrl | **M05 — Ny** | `client/ui/staff/shift_revenue_view.py` wrap view mới. |
| 48 | `client/ui/staff/staff_lookup_view.py` | `modules/m05_gate_ai_ocr/client/views/staff_lookup_view.py`<br>`modules/m05_gate_ai_ocr/client/controllers/staff_lookup_controller.py` | View<br>Client Ctrl | **M05 — Ny** | `client/ui/staff/staff_lookup_view.py` wrap view mới. |
| **VII**| **TẦNG BẢO VỆ & KIỂM THỬ (TESTS SUITES)** | | | | |
| 49 | `tests/test_leader_core.py` | `modules/m01_core_network/tests/test_server_core.py`<br>`modules/m01_core_network/tests/test_client_admin_views.py` | Server Test<br>Client Test | **M01 — Biên** | Tách rời test backend headless và test PySide6 UI. |
| 50 | `tests/test_hau_db_auth_billing.py` | `modules/m02_auth_database_infra/tests/test_server_auth_billing.py`<br>`modules/m02_auth_database_infra/tests/test_client_auth_views.py` | Server Test<br>Client Test | **M02 — Hậu** | Tách rời test logic DB/Auth và test Dialogs UI. |
| 51 | `tests/test_minh_notify_stats_3d.py` | `modules/m03_ui_notify_statistics/tests/test_server_notify_stats.py`<br>`modules/m03_ui_notify_statistics/tests/test_client_3d_main_window.py` | Server Test<br>Client Test | **M03 — Minh** | Tách rời test Server Push/Retry và test 3D Scene UI. |
| 52 | `tests/test_vehicle_slots.py` | `modules/m04_vehicle_approval_slots/tests/test_server_vehicle_flow.py`<br>`modules/m04_vehicle_approval_slots/tests/test_client_vehicle_views.py` | Server Test<br>Client Test | **M04 — Long** | Tách rời test Server Workflows 02/05 và test UI View. |
| 53 | `tests/test_gate_ai.py` | `modules/m05_gate_ai_ocr/tests/test_server_gate_flow.py`<br>`modules/m05_gate_ai_ocr/tests/test_client_gate_camera.py` | Server Test<br>Client Test | **M05 — Ny** | Tách rời test Server Ticketless Gate và test Webcam/AI. |
| 54 | `test_client_server.py`, `test_websocket_gateway.py` | Giữ nguyên tại thư mục gốc | Integration Test | Shared (Leader) | Bộ kiểm thử tích hợp toàn hệ thống cho Cloud & TCP. |

---

## 3. MẪU THIẾT KẾ FACADE WRAPPER (MINH HỌA CODE TƯƠNG THÍCH)

Ví dụ file `server/handlers/vehicle_handler.py` cũ sau khi refactor sẽ trở thành Facade Adapter:
```python
"""Backward-compatibility facade adapter for Vehicle Handler.
Chuyển tiếp tới kiến trúc Modular MVC trong modules.m04_vehicle_approval_slots.
"""
from typing import Any, Optional
from pathlib import Path
from server.core.router import Router
from server.core.file_logger import FileLogger

from modules.m04_vehicle_approval_slots.controllers.vehicle_controller import (
    VehicleController,
    register_vehicle_routes as _modular_register_vehicle_routes,
)

# Giữ nguyên class name cũ để các file import cũ không bị gãy
class VehicleHandler(VehicleController):
    """Facade wrapper kế thừa từ Modular VehicleController."""
    pass

def register_vehicle_routes(
    router: Router,
    file_logger: FileLogger,
    db_provider: Any = None,
    cavet_dir: Optional[Path] = None,
) -> VehicleController:
    return _modular_register_vehicle_routes(
        router=router,
        file_logger=file_logger,
        db_provider=db_provider,
        cavet_dir=cavet_dir,
    )
```
Tương tự, các file UI cũ như `client/ui/resident/vehicle_view.py` sẽ export:
```python
"""Backward-compatibility facade adapter for VehicleView."""
from modules.m04_vehicle_approval_slots.client.views.vehicle_view import (
    VehicleView,
    VehicleRequestDialog,
)
__all__ = ["VehicleView", "VehicleRequestDialog"]
```
Cơ chế này đảm bảo:
- Bất kỳ thành viên nào vô tình gọi import theo đường dẫn cũ đều hoạt động bình thường 100%.
- Giảng viên chấm bài có thể duyệt cấu trúc mới trong `modules/` hoặc chạy script cũ đều mượt mà.
