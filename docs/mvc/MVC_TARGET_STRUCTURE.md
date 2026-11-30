# THIẾT KẾ KIẾN TRÚC MODULAR MVC MỤC TIÊU (PHASE 1 — TARGET ARCHITECTURE)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. NGUYÊN TẮC THIẾT KẾ MODULAR MVC

Hệ thống được tái cấu trúc từ dạng Monolithic Handlers sang mô hình **Modular MVC (Mô hình MVC phân tầng theo Module nghiệp vụ độc lập)** với các nguyên tắc kiến trúc cốt lõi:

```mermaid
flowchart TD
    subgraph ClientProcess["TIẾN TRÌNH CLIENT (PySide6 Desktop App)"]
        CV["Client View (PySide6 UI / Dialog / 3D Canvas)"]
        CC["Client Controller / Service (State, Validation, Callbacks)"]
        SC["SocketClient (TCP / WSS Transport)"]
        CV -->|User Action| CC
        CC -->|Update UI| CV
        CC -->|send_request| SC
    end

    subgraph Network["GIAO THỨC MẠNG (4-Byte Length-Prefix + JSON)"]
        SC <-->|TCP Socket / WSS| ROUTER
    end

    subgraph ServerProcess["TIẾN TRÌNH SERVER (Python Headless Core / Cloud Gateway)"]
        ROUTER["Router & RBAC Dispatcher"]
        SCtrl["Server Controller (Parse Request, Validate Input, RBAC)"]
        SSvc["Server Service (Business Logic, Transactions, Workflows)"]
        SModel["Server Model / Repository (Entities & Parameterized SQL)"]
        DB["Neon PostgreSQL (18 Tables) & FileLogger"]

        ROUTER --> SCtrl
        SCtrl --> SSvc
        SSvc --> SModel
        SModel --> DB
        SSvc -->|Audit / State| DB
    end
```

### 1.1. Phân định rõ 4 lớp trách nhiệm (M-V-C-S)
1. **Model Layer (`models/`):**
   - Quản lý thực thể dữ liệu (Data Entities), DTO (Data Transfer Objects) và các truy vấn CSDL PostgreSQL (`Repositories`).
   - Sử dụng 100% Parameterized Queries (`%s`), bảo vệ hệ thống tuyệt đối khỏi lỗi SQL Injection.
   - Giữ nguyên tính toàn vẹn dữ liệu và ACID Transactions qua `db.transaction()`.
   - **Tuyệt đối không chứa mã giao diện PySide6, không phụ thuộc Qt.**
2. **View Layer (`client/views/`):**
   - Chịu trách nhiệm render giao diện đồ họa, tiếp nhận sự kiện thao tác chuột/bàn phím của người dùng qua `PySide6`.
   - Không kết nối trực tiếp CSDL Neon, không thực thi câu lệnh SQL, không chứa thông tin bảo mật hay mật khẩu database.
   - Chuyển tiếp các sự kiện người dùng sang Client Controller để xử lý.
3. **Controller Layer:**
   - **Server Controller (`controllers/`):** Tiếp nhận gói tin từ `Router`, kiểm tra tính hợp lệ của tham số đầu vào (`validators.py`), điều phối các hàm Service/Model tương ứng và trả về `Response` theo đúng chuẩn giao thức `{ok, data, error, error_code}`. Không nhúng câu lệnh SQL trực tiếp trong Controller.
   - **Client Controller (`client/controllers/`):** Nằm ở phía máy trạm, làm trung gian giữa View và `SocketClient`. Tiếp nhận yêu cầu từ View, đóng gói request, gọi `SocketClient.call()`, xử lý kết quả trả về và cập nhật lại View.
4. **Service Layer (`services/`):**
   - Chứa toàn bộ logic nghiệp vụ (Business Logic), quản lý quy trình đa bước (Multi-step Workflows 01–06), tính toán đơn giá, xử lý thuật toán nhận diện biển số, OTP email, mã hóa ảnh và phân bổ hạn mức ô đỗ.
   - Đảm bảo khả năng tái sử dụng, tránh trùng lặp mã nguồn (DRY) và tránh hiện tượng Circular Import.

### 1.2. Nguyên tắc "Headless Server" (Bảo vệ Cloud Render)
- Môi trường Render chỉ cài đặt `requirements-server.txt` (~50MB RAM, không có `PySide6`, `opencv-python`, `torch`).
- Mọi thành phần trong các thư mục `models/`, `services/`, `controllers/` của module phía Server **phải chạy hoàn toàn ở chế độ Headless**, không được phép import bất kỳ module nào liên quan đến Qt/GUI.
- Mã nguồn View và Camera AI được đóng gói riêng trong thư mục con `client/` của từng module và chỉ được nạp khi chạy tiến trình Client Desktop.

---

## 2. CÂY THƯ MỤC MODULAR MVC MỤC TIÊU CHI TIẾT

Toàn bộ hệ thống sẽ được phân rã thành **5 module nghiệp vụ độc lập** đặt tại thư mục `modules/`:

```text
smart-parking-team-cloud/
│
├── modules/
│   │
│   ├── m01_core_network/                       # [M01 - Biên] Hạ tầng Mạng, Session, Logs, Dashboard, Admin
│   │   ├── README.md                           # Đặc tả nghiệp vụ & hướng dẫn kiểm thử M01
│   │   ├── __init__.py
│   │   ├── models/                             # Model & Data Repositories
│   │   │   ├── __init__.py
│   │   │   ├── session_model.py                # DTO & Entity phiên kết nối RAM
│   │   │   ├── audit_log_repository.py         # Truy vấn nhật ký thao tác/đăng nhập/lỗi (JSONL)
│   │   │   └── admin_query_repository.py       # Truy vấn thống kê tài khoản, phiên phục vụ Admin (Read-Only)
│   │   ├── services/                           # Business Services
│   │   │   ├── __init__.py
│   │   │   ├── session_service.py              # Logic touch, reap, revoke phiên kết nối
│   │   │   ├── audit_service.py                # Logic lọc, phân trang nhật ký kiểm toán
│   │   │   └── dashboard_summary_service.py    # Logic tổng hợp 4 khối KPI Dashboard Quản lý (1.1)
│   │   ├── controllers/                        # Server Route Handlers
│   │   │   ├── __init__.py
│   │   │   ├── core_network_controller.py      # Ping/Pong, Router dispatching
│   │   │   └── monitor_admin_controller.py     # manager.dashboard_summary, admin.list_accounts, v.v.
│   │   ├── client/                             # Giao diện & Client Controller
│   │   │   ├── __init__.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── dashboard_controller.py     # Điều phối dữ liệu DashboardView
│   │   │   │   └── admin_controller.py         # Điều phối dữ liệu AdminViews
│   │   │   └── views/
│   │   │       ├── __init__.py
│   │   │       ├── dashboard_view.py           # Màn hình Dashboard 1.1 Quản lý
│   │   │       ├── admin_views.py              # Màn hình 4.2-4.4 và 4.5-4.8 Admin
│   │   │       └── admin_window.py             # Cửa sổ Admin Shell
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_server_core.py             # Test Server Headless (không cần Qt)
│   │       └── test_client_admin_views.py      # Test Client UI (yêu cầu PySide6)
│   │
│   ├── m02_auth_database_infra/                # [M02 - Hậu] DB, Xác thực, Nhân sự, Hạ tầng, Bảng giá & Hóa đơn
│   │   ├── README.md                           # Đặc tả nghiệp vụ & hướng dẫn kiểm thử M02
│   │   ├── __init__.py
│   │   ├── models/                             # Data Repositories (PostgreSQL)
│   │   │   ├── __init__.py
│   │   │   ├── account_repository.py           # Truy vấn bảng tai_khoan, đổi MK, băm bcrypt
│   │   │   ├── resident_repository.py          # Truy vấn bảng cu_dan, auto-upsert can_ho
│   │   │   ├── staff_repository.py             # Truy vấn bảng nhan_vien, chức vụ
│   │   │   ├── zone_repository.py              # Truy vấn bảng khu_vuc (thêm/sửa/ngừng/kích hoạt)
│   │   │   ├── slot_repository.py              # Truy vấn bảng vi_tri_do (thêm/sửa/ngừng/kích hoạt)
│   │   │   ├── pricing_repository.py           # Truy vấn bảng bang_gia
│   │   │   └── billing_repository.py           # Truy vấn bảng hoa_don_thang, giao_dich_thanh_toan
│   │   ├── services/                           # Domain Services & Workflows
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py                 # Xác thực đăng nhập, kiểm tra bcrypt, session binding
│   │   │   ├── otp_service.py                  # Dịch vụ gửi email OTP 4 bước qua SMTP/Resend
│   │   │   ├── hr_service.py                   # Quản lý hồ sơ Cư dân & Nhân viên (1.3)
│   │   │   ├── infra_service.py                # Quản lý Khu vực & Vị trí đỗ (1.4.5-14)
│   │   │   ├── pricing_service.py              # Quản lý cấu hình Bảng giá (1.5)
│   │   │   └── billing_service.py              # Workflow 06: Phát hành hóa đơn, QR ảo & Tiền mặt
│   │   ├── controllers/                        # Server Route Handlers
│   │   │   ├── __init__.py
│   │   │   ├── auth_controller.py              # auth.login, auth.change_password, auth.otp_*
│   │   │   ├── hr_controller.py                # hr.create_resident, hr.update_staff, v.v.
│   │   │   ├── infra_controller.py             # infra.create_zone, infra.update_slot, v.v.
│   │   │   ├── pricing_controller.py           # pricing.create, pricing.list, v.v.
│   │   │   └── billing_controller.py           # billing.generate_invoices, billing.complete_qr, v.v.
│   │   ├── client/                             # Giao diện & Client Controller
│   │   │   ├── __init__.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth_client_controller.py   # Client controller cho Login/Forgot PW
│   │   │   │   ├── hr_client_controller.py     # Client controller cho HRView
│   │   │   │   ├── infra_client_controller.py  # Client controller cho InfraPricingView
│   │   │   │   └── billing_client_controller.py# Client controller cho BillsPayment & Finance
│   │   │   └── views/
│   │   │       ├── __init__.py
│   │   │       ├── login_dialog.py             # Màn hình Đăng nhập (1.2.1, 2.1.1, 3.1.1, 4.1.1)
│   │   │       ├── forgot_password_dialog.py   # Wizard OTP 3 bước
│   │   │       ├── profile_view.py             # Xem/sửa hồ sơ cá nhân
│   │   │       ├── hr_view.py                  # Màn hình Quản lý Nhân sự (1.3)
│   │   │       ├── infra_pricing_view.py       # Màn hình Khu vực, Vị trí & Bảng giá (1.4.5-14, 1.5)
│   │   │       ├── bills_payment_view.py       # Màn hình Hóa đơn Cư dân & Thanh toán QR (3.5)
│   │   │       └── finance_view.py             # Màn hình Theo dõi Thu phí Quản lý (1.7)
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_server_auth_billing.py     # Test Server DB, Auth, Billing (không cần Qt)
│   │       └── test_client_auth_views.py       # Test Client Dialogs (yêu cầu PySide6)
│   │
│   ├── m03_ui_notify_statistics/               # [M03 - Minh] UI Shell, Thông báo Khẩn, Giám sát 2D/3D & Thống kê
│   │   ├── README.md                           # Đặc tả nghiệp vụ & hướng dẫn kiểm thử M03
│   │   ├── __init__.py
│   │   ├── models/                             # Data Repositories
│   │   │   ├── __init__.py
│   │   │   ├── notification_repository.py      # Truy vấn bảng thong_bao, nguoi_nhan_thong_bao
│   │   │   ├── monitor_repository.py           # Truy vấn sơ đồ vị trí đỗ, xe đang gửi
│   │   │   └── statistics_repository.py        # Truy vấn bảng bao_cao_luot_va_thu_phi, lịch sử
│   │   ├── services/                           # Workflows & Services
│   │   │   ├── __init__.py
│   │   │   ├── notification_service.py         # Workflow 01: Phát thông báo, Retry, ACK, Đã đọc
│   │   │   ├── monitor_service.py              # Tổng hợp dữ liệu sơ đồ bãi xe realtime
│   │   │   └── statistics_service.py           # Thống kê lượt xe, cư dân vs vãng lai, doanh thu
│   │   ├── controllers/                        # Server Route Handlers
│   │   │   ├── __init__.py
│   │   │   ├── notify_controller.py            # notify.publish, notify.retry_failed, notify.my_inbox
│   │   │   └── monitor_stats_controller.py     # monitor.overview_map, stats.revenue, history.*
│   │   ├── client/                             # Giao diện & Client Controller
│   │   │   ├── __init__.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── main_window_controller.py   # Quản lý state MainWindow, Push Event Dispatcher
│   │   │   │   ├── notify_client_controller.py # Quản lý hộp thư và gửi thông báo
│   │   │   │   └── monitor_client_controller.py# Quản lý đồng bộ sơ đồ 2D/3D
│   │   │   └── views/
│   │   │       ├── __init__.py
│   │   │       ├── main_window.py              # Khung cửa sổ chính 4 vai trò (Sidebar, Topbar)
│   │   │       ├── parking_3d_widget.py        # Sa bàn 3D Projection QPainter tương tác
│   │   │       ├── stats_history_view.py       # Màn hình Giám sát, Thống kê, Lịch sử, Thông báo
│   │   │       ├── staff_monitor_notify_view.py# Giám sát & Thông báo Nhân viên (2.6, 2.7)
│   │   │       └── resident_notify_view.py     # Hộp thư Thông báo Cư dân (3.6)
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_server_notify_stats.py     # Test Server Workflow 01 & Stats (không cần Qt)
│   │       └── test_client_3d_main_window.py   # Test Client 3D Scene & MainWindow (yêu cầu PySide6)
│   │
│   ├── m04_vehicle_approval_slots/             # [M04 - Long] Đăng ký xe, Duyệt xe, Hạn mức ô tô & Chỗ đỗ
│   │   ├── README.md                           # Đặc tả nghiệp vụ & hướng dẫn kiểm thử M04
│   │   ├── __init__.py
│   │   ├── models/                             # Data Repositories
│   │   │   ├── __init__.py
│   │   │   ├── vehicle_repository.py           # Truy vấn bảng phuong_tien, quan_ly_phuong_tien_ra_vao
│   │   │   ├── vehicle_request_repository.py   # Truy vấn bảng yeu_cau_dang_ky_xe, hinh_anh_cavet
│   │   │   ├── extra_slot_repository.py        # Truy vấn bảng yeu_cau_mua_them_cho
│   │   │   └── slot_allocation_repository.py   # Truy vấn bảng phan_bo_cho_do (gán/thu hồi chỗ)
│   │   ├── services/                           # Workflows & Domain Logic
│   │   │   ├── __init__.py
│   │   │   ├── vehicle_service.py              # Workflow 02: Gửi đăng ký mới, sửa, ngừng xe + Base64
│   │   │   ├── vehicle_approval_service.py     # Workflow 05: Duyệt đăng ký, gán ô cố định/khu vực
│   │   │   ├── extra_slot_service.py           # Mua thêm chỗ đỗ, kiểm tra hạn mức căn hộ
│   │   │   ├── slot_revocation_service.py      # Thu hồi chỗ đỗ an toàn (tránh ô dang_co_xe)
│   │   │   └── vehicle_lookup_service.py       # Tra cứu thông tin xe & định vị chỗ đỗ của cư dân
│   │   ├── controllers/                        # Server Route Handlers
│   │   │   ├── __init__.py
│   │   │   └── vehicle_controller.py           # vehicle.*, slot_request.*, allocation.*
│   │   ├── client/                             # Giao diện & Client Controller
│   │   │   ├── __init__.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── vehicle_client_controller.py# Quản lý danh sách xe cư dân & upload cà vẹt
│   │   │   │   ├── approval_client_controller.py# Quản lý duyệt xe & gán ô trên sơ đồ
│   │   │   │   └── lookup_client_controller.py # Quản lý định vị xe trên Mini-map
│   │   │   └── views/
│   │   │       ├── __init__.py
│   │   │       ├── vehicle_view.py             # Màn hình Xe của tôi Cư dân (3.2)
│   │   │       ├── vehicle_approval_view.py    # Màn hình Duyệt xe & Mua chỗ Quản lý (1.4.1-4, 1.4.15-19)
│   │   │       ├── slot_picker_dialog.py       # Dialog chọn trực quan ô đỗ / khu vực + Zoom cà vẹt
│   │   │       ├── extra_slot_view.py          # Màn hình Mua thêm chỗ Cư dân (3.3)
│   │   │       └── vehicle_lookup_view.py      # Màn hình Tra cứu & Định vị xe Cư dân (3.4)
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_server_vehicle_flow.py     # Test Server Workflows 02 & 05 (không cần Qt)
│   │       └── test_client_vehicle_views.py    # Test Client Dialogs & SlotPicker (yêu cầu PySide6)
│   │
│   └── m05_gate_ai_ocr/                        # [M05 - Ny] Cổng Vào/Ra Ticketless, AI OCR, Ca trực & Doanh thu
│       ├── README.md                           # Đặc tả nghiệp vụ & hướng dẫn kiểm thử M05
│       ├── __init__.py
│       ├── models/                             # Data Repositories
│       │   ├── __init__.py
│       │   ├── gate_repository.py              # Cập nhật quan_ly_phuong_tien_ra_vao, vi_tri_do
│       │   ├── shift_repository.py             # Truy vấn bảng ca_lam_viec, giao_dich_thanh_toan
│       │   └── visitor_session_repository.py   # Thao tác phiên vãng lai trên RAM & JSON
│       ├── services/                           # Workflows & Domain Services
│       │   ├── __init__.py
│       │   ├── gate_in_service.py              # Workflow 03: Vào cổng Cư dân vs Vãng lai + Anti-Passback
│       │   ├── gate_out_service.py             # Workflow 04: Ra cổng, tính phí vãng lai, đối chiếu ảnh
│       │   ├── shift_service.py                # Mở ca, chốt ca, tính KPI doanh thu tiền mặt/QR
│       │   └── staff_lookup_service.py         # Tra cứu xe tại chốt bảo vệ & lịch sử ảnh cổng
│       ├── controllers/                        # Server Route Handlers
│       │   ├── __init__.py
│       │   └── gate_controller.py              # gate.check_in, gate.confirm_in, gate.check_out, v.v.
│       ├── client/                             # Giao diện, Client Controller & AI Engine
│       │   ├── __init__.py
│       │   ├── ai/                             # Pipeline Xử lý Ảnh & AI OCR (Client-only)
│       │   │   ├── __init__.py
│       │   │   ├── camera_worker.py            # QThread đọc Live Webcam 30 FPS qua OpenCV
│       │   │   └── plate_recognizer.py         # QThread Hybrid AI (Gemini Vision API + YOLO/OCR)
│       │   ├── controllers/
│       │   │   ├── __init__.py
│       │   │   ├── gate_in_controller.py       # Quản lý luồng Cổng Vào (Camera -> AI -> Server)
│       │   │   ├── gate_out_controller.py      # Quản lý luồng Cổng Ra (Camera -> Tính phí -> Mở barie)
│       │   │   ├── shift_controller.py         # Quản lý ca trực & doanh thu
│       │   │   └── staff_lookup_controller.py  # Quản lý tra cứu biển số bảo vệ
│       │   └── views/
│       │       ├── __init__.py
│       │       ├── gate_in_view.py             # Màn hình Cổng Vào Live Webcam Ticketless (2.2)
│       │       ├── gate_out_view.py            # Màn hình Cổng Ra Live Webcam & Đối chiếu ảnh (2.3)
│       │       ├── shift_revenue_view.py       # Màn hình Quản lý Ca trực & Doanh thu (2.4)
│       │       └── staff_lookup_view.py        # Màn hình Tra cứu Phương tiện Bảo vệ (2.5)
│       └── tests/
│           ├── __init__.py
│           ├── test_server_gate_flow.py        # Test Server Workflows 03, 04, Phí vãng lai (không cần Qt)
│           └── test_client_gate_camera.py      # Test Client AI & Webcam View (yêu cầu PySide6)
```

---

## 3. THIẾT KẾ CHI TIẾT TẦNG DÙNG CHUNG (SHARED FOUNDATION)

Các thành phần nền tảng dùng chung được giữ nguyên vị trí để không làm thay đổi hợp đồng giao tiếp giữa các module:

1. **`shared/protocol.py`**:
   - Khung tin: `[4-byte big-endian length prefix] + [UTF-8 JSON Payload]`.
   - `MsgType`: `REQUEST`, `RESPONSE`, `PUSH`.
   - Toàn bộ danh mục `Actions` và `PushEvents` không bị sửa đổi.
2. **`shared/constants.py`**:
   - Giữ nguyên các Enum: `Roles`, `AccountStatus`, `VehicleTypes`, `SlotStatus`, `RequestStatus`, `InvoiceStatus`, `PaymentMethods`, `ShiftTypes`, `LogLevels`.
3. **`shared/validators.py`**:
   - Các hàm dùng chung: `normalize_plate`, `validate_license_plate`, `validate_email`, `validate_phone`, `validate_cccd`, `save_base64_image`, `encode_image_base64`.
4. **`server/core/`**:
   - `Router`: Cơ chế đăng ký handler và kiểm tra quyền RBAC.
   - `SessionManager`: Quản lý phiên RAM và phát Server Push.
   - `FileLogger`: Ghi nhật ký `.jsonl` theo ngày.
   - `StateStore`: Quản lý phiên xe vãng lai trong bãi.
5. **`client/network/socket_client.py`**:
   - Duy trì kết nối TCP Socket 5555 hoặc WebSocket WSS trên Cloud.
6. **`client/ui/theme/`**:
   - `tokens.py`, `styles.qss`, `components.py`, `role_shell.py`.

---

## 4. CHIẾN LƯỢC BẢO TOÀN ENTRYPOINT (BACKWARD COMPATIBILITY FACADE)

Để đảm bảo tuyệt đối các lệnh khởi chạy hiện tại không bị lỗi import, hệ thống áp dụng mẫu thiết kế **Facade / Adapter Wrapper**:

### 4.1. Entrypoint Server: `server/main.py`
Trong `server/main.py`, hàm `_register_available_handlers(ctx)` sẽ chuyển sang đăng ký các Router Controller từ các package module mới, đồng thời hỗ trợ fallback nạp từ handlers cũ nếu chưa di chuyển xong:
```python
def _register_available_handlers(ctx: ServerContext) -> None:
    # 1. Đăng ký Module M01 (Leader Biên)
    try:
        from modules.m01_core_network.controllers.monitor_admin_controller import register_routes
        register_routes(ctx.router, ctx.session_manager, ctx.file_logger, ctx.state_store)
    except ImportError:
        from server.handlers.monitor_admin_handler import register_monitor_admin_routes
        register_monitor_admin_routes(ctx.router, ctx.session_manager, ctx.file_logger, ctx.state_store)

    # 2. Đăng ký Module M02 (Hậu)
    try:
        from modules.m02_auth_database_infra.controllers import register_routes as register_m02_routes
        register_m02_routes(ctx.router, ctx.session_manager, ctx.file_logger, ctx.otp_service)
    except ImportError:
        # Fallback handlers cũ...
```

### 4.2. Entrypoint Cloud Gateway: `server/gateway.py`
- `server/gateway.py` chỉ làm nhiệm vụ kết nối TCP nội bộ và kết nối pool Neon PostgreSQL.
- Vì không trực tiếp import handler nghiệp vụ, file này hoạt động ổn định 100% với kiến trúc Modular MVC mới mà không cần chỉnh sửa logic lõi.

### 4.3. Entrypoint Client: `client/main.py`
- `client/main.py` khởi chạy `LoginDialog` và `MainWindow`.
- Các file `client/ui/auth/login_dialog.py` và `client/ui/main_window.py` sẽ đóng vai trò Facade re-export hoặc kế thừa từ `modules/m02_auth_database_infra/client/views/login_dialog.py` và `modules/m03_ui_notify_statistics/client/views/main_window.py`.
- Lệnh chạy `python -m client.main` tiếp tục hoạt động hoàn hảo.
