# BÁO CÁO THIẾT KẾ & TRIỂN KHAI NỀN TẢNG DÙNG CHUNG (SHARED FOUNDATION)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. MỤC TIÊU VÀ NGUYÊN TẮC THIẾT KẾ

Tầng nền tảng dùng chung (**Shared Foundation**) được xây dựng tại [shared/base.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/shared/base.py) nhằm phục vụ trực tiếp cho việc tái cấu trúc Modular MVC của 5 thành viên sinh viên. Thiết kế tuân thủ nghiêm ngặt các chỉ đạo kỹ thuật:
1. **Đơn giản, phù hợp trình độ sinh viên (KISS Principle):** Không overengineering, không tạo ra các lớp trừu tượng đa tầng phức tạp (Abstract Factory, UnitOfWork, CQRS) không có nhu cầu thực tế.
2. **Kế thừa & Tận dụng 100% tài nguyên hiện có:** Kết nối trực tiếp với pool `server.db`, `server.core.router.Router`, `server.core.file_logger.FileLogger` và `client.network.socket_client.SocketClient`.
3. **Headless 100%:** Toàn bộ tầng nền tảng chỉ sử dụng standard library của Python và typing. Tuyệt đối không import `PySide6`, `cv2`, `torch`, đảm bảo an toàn tuyệt đối khi triển khai trên Render Cloud.

```mermaid
classDiagram
    class BaseRepository {
        -Any _db_provider
        +db: Any
        +fetch_one(query, params)
        +fetch_all(query, params)
        +execute(query, params)
        +execute_returning(query, params)
        +transaction()
    }

    class BaseService {
        +FileLogger file_logger
        +fail(message, error_code)
        +log_audit(...)
        +log_error(...)
    }

    class BaseController {
        +Router router
        +register_routes(router)
    }

    class BaseClientController {
        +SocketClient socket_client
        +is_connected() bool
        +call(action, payload, timeout) dict
        +request_data(action, payload, timeout) Any
    }

    class ModuleRegistry {
        +Router router
        -Set registered_modules
        -Dict module_actions
        +register(module_name, registration_fn, *args, **kwargs)
        +get_module_actions(module_name)
    }

    BaseController --> ModuleRegistry : Đăng ký qua
    BaseService --> BaseRepository : Gọi dữ liệu từ
```

---

## 2. CHI TIẾT CÁC HỢP ĐỒNG CƠ SỞ (BASE CONTRACTS)

### 2.1. Hợp đồng Tầng Dữ liệu: `BaseRepository`
- **Mục đích:** Đóng gói toàn bộ thao tác SQL với 18 bảng PostgreSQL.
- **Tính năng:**
  - Hỗ trợ Dependency Injection: Cho phép truyền `db_provider` giả lập (Mock DB) trong unit tests, hoặc tự động nạp `server.db` Connection Pool khi chạy production.
  - Cung cấp các hàm trợ giúp chuẩn hóa: `fetch_one()`, `fetch_all()`, `execute()`, `execute_returning()` và context manager `transaction()` quản lý ACID.
  - Bắt buộc 100% Parameterized Queries (`%s`), ngăn chặn triệt để SQL Injection.

### 2.2. Hợp đồng Tầng Nghiệp vụ: `BaseService`
- **Mục đích:** Đóng gói logic quy trình nghiệp vụ (Workflows 01–06), tính toán đơn giá, kiểm tra điều kiện an toàn.
- **Tính năng:**
  - Cung cấp phương thức `fail(message, error_code)`: Ném ngoại lệ `BusinessError` chứa thông điệp rõ ràng để Controller bắt và trả mã lỗi về Client mà không làm sập tiến trình server.
  - Tích hợp sẵn hàm ghi nhật ký an toàn: `log_audit()`, `log_error()` thông qua `FileLogger` dùng chung.

### 2.3. Hợp đồng Tầng Điều phối Máy chủ: `BaseController`
- **Mục đích:** Tiếp nhận request từ `Router`, kiểm tra dữ liệu đầu vào (DTO/Validation), ủy quyền xử lý cho Service và trả kết quả.
- **Tính năng:**
  - Định nghĩa hook method `register_routes(router)`: Mỗi Controller con tự đăng ký danh sách `Actions` mình đảm nhận.
  - Không nhúng SQL trực tiếp trong Controller, không chứa logic giao diện.

### 2.4. Hợp đồng Tầng Điều phối Máy trạm: `BaseClientController`
- **Mục đích:** Cầu nối giữa giao diện `PySide6` và tầng truyền dẫn mạng `SocketClient`.
- **Tính năng:**
  - Cung cấp phương thức `call(action, payload)`: Gửi request đồng bộ và nhận response dictionary.
  - Cung cấp phương thức `request_data(action, payload)`: Trích xuất trực tiếp trường `data` hoặc ném `RuntimeError` nếu `ok=False`, giúp code trong View ngắn gọn, sạch sẽ.
  - Hoạt động độc lập, không import `QtWidgets` nên hoàn toàn có thể test trong môi trường headless.

### 2.5. Cơ chế Đăng ký Tập trung: `ModuleRegistry`
- **Mục đích:** Quản lý việc nạp các module vào Router của Server trong `server/main.py`.
- **Khắc phục triệt để các rủi ro đã nêu tại Mục 7 của Master Prompt:**
  - **Chống đăng ký trùng lặp (Duplicate Prevention):** Theo dõi danh sách action đã nạp; nếu một action hoặc module đã tồn tại sẽ ghi log cảnh báo và bỏ qua.
  - **Minh bạch hóa lỗi (No Silent Fallback):** Nếu một Controller mới bị lỗi cú pháp hoặc import, `ModuleRegistry` sẽ ném `ModuleRegistrationError` kèm stack trace chi tiết, tuyệt đối không âm thầm nuốt lỗi hoặc fallback lén lút.

---

## 3. ĐÁNH GIÁ ĐỘ TƯƠNG THÍCH VỚI 5 MODULE

| Module | Thành viên | Ứng dụng Base Contracts | Lợi ích đạt được |
| :---: | :--- | :--- | :--- |
| **M01** | **Nguyễn Văn Biên** | • `AdminQueryRepository(BaseRepository)`<br>• `DashboardSummaryService(BaseService)`<br>• `MonitorAdminController(BaseController)`<br>• `AdminClientController(BaseClientController)` | Tách toàn bộ việc đọc JSONL và tính toán KPI khỏi `monitor_admin_handler.py`. |
| **M02** | **Nguyễn Viết Hậu** | • 7 Repositories kế thừa `BaseRepository`<br>• `AuthService`, `BillingService(BaseService)`<br>• 5 Controllers kế thừa `BaseController` | Phân rã triệt để file 1,311 dòng cũ thành các lớp Model truy vấn 18 bảng CSDL và Service tính tiền QR. |
| **M03** | **Trần Văn Minh** | • `NotificationRepository(BaseRepository)`<br>• `NotificationService(BaseService)`<br>• `NotifyController(BaseController)`<br>• `MainWindowController(BaseClientController)` | Quản lý độc lập luồng Push/ACK/Retry của Workflow 01 và Sa bàn 3D mà không phụ thuộc SQL. |
| **M04** | **Nguyễn Thành Long** | • 4 Repositories kế thừa `BaseRepository`<br>• `VehicleApprovalService(BaseService)`<br>• `VehicleController(BaseController)`<br>• `VehicleClientController(BaseClientController)` | Giải quyết triệt để file "God Handler" 2,090 dòng cũ, tách rõ luồng duyệt ô tô cố định và xe máy khu vực. |
| **M05** | **Cao Trúc Ny** | • `GateRepository`, `ShiftRepository(BaseRepository)`<br>• `GateInService`, `GateOutService(BaseService)`<br>• `GateController(BaseController)`<br>• `GateClientController(BaseClientController)` | Tách file 1,797 dòng cũ thành các service Cổng Vào/Ra Ticketless, cô lập Camera OpenCV trên Client. |

---

## 4. KẾT QUẢ KIỂM THỬ XÁC MINH NỀN TẢNG DÙNG CHUNG

Bộ kiểm thử [tests/test_shared_foundation.py](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/tests/test_shared_foundation.py) đã được thực thi trên môi trường Headless:
- `test_base_repository_with_mock_db`: **PASSED** (Khả năng tương thích Mock DB đạt 100%).
- `test_base_service_and_business_error`: **PASSED** (Bắt ngoại lệ nghiệp vụ chính xác).
- `test_service_result_dto`: **PASSED** (Đóng gói DTO thành công).
- `test_module_registry_and_duplicate_prevention`: **PASSED** (Chống trùng lặp action và phát hiện lỗi minh bạch).
- `test_base_client_controller`: **PASSED** (Cầu nối SocketClient hoạt động hoàn hảo).
- `test_protocol_contracts`: **PASSED** (Khung tin length-prefix và make_request/make_response toàn vẹn).
- `test_shared_validators`: **PASSED** (Chuẩn hóa biển số, CCCD, Email, Phone chính xác).
- `test_server_entrypoints_importable_headless`: **PASSED** (`server.main` và `server.gateway` import không lỗi).
