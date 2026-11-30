# BÁO CÁO KIỂM TOÁN KIẾN TRÚC HỆ THỐNG (PHASE 0 — ARCHITECTURE AUDIT)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

**Thời điểm kiểm toán:** 30/11/2026  
**Chuyên gia thực hiện:** Senior Software Architect, Python Full Stack & Network Programming Engineer  
**Thư mục làm việc:** `C:\Users\LENOVO\Downloads\smart-parking-team-cloud`  
**GitHub Repository:** `https://github.com/Vanbien2525/smart_parking.git`  
**Nhánh làm việc hiện tại:** `mvc-refactor` (tracking `origin/mvc-refactor`)  
**Nhánh cơ sở:** `cloud-deployment`  

---

## 1. TỔNG QUAN VÀ XÁC MINH MÔI TRƯỜNG GIT

### 1.1. Trạng thái Git thực tế
- Lệnh kiểm tra: `git status; git branch -a; git remote -v`
- **Working tree:** Sạch hoàn toàn (`nothing to commit, working tree clean`).
- **Nhánh hiện tại:** `mvc-refactor`, đồng bộ với `origin/mvc-refactor`.
- **Nhánh local:** `cloud-deployment`, `mvc-refactor`.
- **Nhánh remote:** `origin/main`, `origin/cloud-deployment`, `origin/mvc-refactor`.
- **Tuân thủ an toàn:** Toàn bộ công việc kiểm toán và lập kế hoạch được thực hiện độc lập trên nhánh `mvc-refactor`. Không có bất kỳ thao tác chỉnh sửa hay ghi đè nào lên `main` hoặc `cloud-deployment`.

### 1.2. Hiện trạng Cloud Deployment & Database
- **Cloud Server Render:** Đang chạy tại `https://smart-parking-cloud.onrender.com`.
- **WebSocket Endpoint:** `wss://smart-parking-cloud.onrender.com/ws`.
- **Cơ sở dữ liệu:** PostgreSQL 18.7 trên Neon Cloud (AWS Singapore), kết nối qua SSL `channel_binding=require`.
- **Cấu hình Render Web Service (`render.yaml`):**
  - `buildCommand: pip install -r requirements-server.txt`
  - `startCommand: uvicorn server.gateway:app --host 0.0.0.0 --port $PORT`
  - RAM tiêu thụ cực thấp (~50MB RAM), không cài đặt bất kỳ thư viện GUI/AI nặng nào (`PySide6`, `opencv-python`, `torch`, `easyocr`).
- **Cam kết an toàn tuyệt đối:**
  - Không reset CSDL Neon.
  - Không chạy lại `schema.sql` hoặc `seed_data.sql` trên production.
  - Không đổi mật khẩu hoặc xóa dữ liệu nghiệp vụ.
  - Không commit file `.env`, connection string hay secrets.

---

## 2. KIỂM KÊ VÀ ĐỊNH LƯỢNG MÃ NGUỒN HIỆN TẠI (INVENTORY & METRICS)

Toàn bộ hệ thống hiện tại bao gồm **62 file mã nguồn/tài liệu chính** (ngoại trừ `.git`, `__pycache__`):

| Phân vùng | Đường dẫn chính | Số file | Mô tả chức năng chính |
| :--- | :--- | :---: | :--- |
| **Shared Foundation** | `shared/` | 4 | Hằng số nghiệp vụ (`constants.py`), giao thức framing TCP length-prefix (`protocol.py`), kiểm tra dữ liệu (`validators.py`). |
| **Server Core** | `server/core/` | 9 | `socket_server.py`, `router.py`, `session_manager.py`, `file_logger.py`, `state_store.py`, `otp_service.py`, `email_provider.py`, `storage_provider.py`. |
| **Server Handlers** | `server/handlers/` | 8 | Xử lý request mạng cho 5 cụm nghiệp vụ: `auth_handler.py`, `billing_handler.py`, `gate_handler.py`, `infra_handler.py`, `monitor_admin_handler.py`, `notify_handler.py`, `vehicle_handler.py`. |
| **Server Entrypoints** | `server/` | 4 | `main.py` (TCP Socket Server daemon), `gateway.py` (FastAPI WebSocket bridge cho Cloud), `config.py`, `db.py` (Neon Connection Pool). |
| **Client Network & Shell** | `client/`, `client/network/` | 3 | `client/main.py` (PySide6 application bootstrap), `socket_client.py` (Dual-transport: TCP 5555 / WebSocket WSS). |
| **Client UI Views** | `client/ui/` | 17 | Giao diện 4 vai trò: Admin (2 files), Auth (3 files), Manager (7 files), Resident (5 files), Staff (5 files). |
| **Client Theme & 3D** | `client/ui/theme/` | 5 | `components.py`, `tokens.py`, `role_shell.py`, `styles.qss`, `parking_3d_widget.py` (Sa bàn bãi xe 3D thuần PySide6 QPainter). |
| **Client AI Pipeline** | `client/ai/` | 3 | `camera_worker.py` (Live Webcam 30 FPS QThread), `plate_recognizer.py` (Hybrid AI: Gemini Vision API + YOLO/EasyOCR fallback). |
| **Database** | `database/` | 2 | `schema.sql` (18 bảng PostgreSQL, 28 khóa ngoại), `seed_data.sql` (Dữ liệu mẫu 4 vai trò, bảng giá, ô đỗ). |
| **Kiểm thử hiện có** | `tests/`, root | 9 | 5 file trong `tests/` (`test_leader_core.py`, `test_hau_db_auth_billing.py`, `test_minh_notify_stats_3d.py`, `test_vehicle_slots.py`, `test_gate_ai.py`) + 4 integration tests ở thư mục gốc. |

---

## 3. PHÂN TÍCH CẤU TRÚC VÀ CÁC VI PHẠM THIẾT KẾ (CODE SMELLS & VIOLATIONS)

Qua kiểm tra chi tiết từng file mã nguồn, phát hiện **5 vi phạm kiến trúc nghiêm trọng** cần giải quyết dứt điểm trong đợt tái cấu trúc MVC này:

### 3.1. Vi phạm "Monolithic Handler Anti-Pattern" (God Handlers)
Các file xử lý nghiệp vụ tại Server quá lớn, dồn nén toàn bộ logic vào một nơi:
- `server/handlers/vehicle_handler.py`: **2,090 dòng**.
- `server/handlers/gate_handler.py`: **1,797 dòng**.
- `server/handlers/auth_handler.py`: **1,311 dòng**.
- `server/handlers/infra_handler.py`: Hơn 1,000 dòng.

Trong các file này, một phương thức vừa đóng vai trò Controller (bóc tách request JSON), vừa đóng vai trò Model (viết trực tiếp các câu lệnh SQL dài hàng chục dòng với `db.fetch_one(...)`, `cur.execute(...)`), vừa đóng vai trò Service (tính toán tiền tệ, phân bổ ô đỗ, gọi dịch vụ lưu ảnh base64).

### 3.2. Thiếu vắng hoàn toàn tầng Data Access / Repository (Model Layer)
- Hiện tại, không có các lớp Model hoặc Repository chuyên biệt đại diện cho các thực thể dữ liệu (chẳng hạn `AccountRepository`, `VehicleRepository`, `SlotRepository`, `BillingRepository`).
- SQL được viết rải rác dưới dạng chuỗi thô (raw SQL string) nằm sâu trong các hàm handler. Nếu schema CSDL có sự thay đổi hoặc tối ưu hóa truy vấn, lập trình viên buộc phải sửa trực tiếp trong handler logic, vi phạm nguyên lý Single Responsibility Principle (SRP).

### 3.3. Vi phạm nguyên tắc phân tách View — Controller phía Client
- Các màn hình giao diện trong `client/ui/...` (chẳng hạn `VehicleView`, `GateInView`, `HRView`, `BillsPaymentView`) hiện đang trực tiếp chứa các hàm gọi mạng:
  ```python
  resp = self.socket_client.call(Actions.RESIDENT_GET_VEHICLES_AND_REQS, {...})
  if not resp.get("ok"):
      # Xử lý lỗi
  ```
- Toàn bộ việc format dữ liệu, bóc tách payload dictionary, quản lý trạng thái tải (loading state), và xử lý phản hồi được nhúng thẳng vào các phương thức của `QWidget` / `QDialog`.
- Cần xây dựng các **Client Controller / Client Service** trung gian để View chỉ tập trung vào việc hiển thị và bắt sự kiện người dùng, không phụ thuộc trực tiếp vào cấu trúc thô của giao thức mạng.

### 3.4. Rủi ro ô nhiễm phụ thuộc giữa Client và Server (Cloud Crash Hazard)
- **Rủi ro chí tử:** Trên Cloud Server (Render), môi trường chỉ có `requirements-server.txt` (không có `PySide6`, `cv2`, `torch`).
- Khi tái cấu trúc thành các thư mục module `modules/m01_...` đến `modules/m05_...`, nếu các file `__init__.py` của module import chung cả View (PySide6) và Controller (Server), Server trên Render sẽ bị **Crash ngay lập tức khi khởi động** do lỗi `ModuleNotFoundError: No module named 'PySide6'`.
- Bắt buộc phải cô lập hoàn toàn cấu trúc:
  - `modules/m0X_.../server/` (chỉ import thư viện server-side).
  - `modules/m0X_.../client/` (chứa View PySide6 và Client Controller).

### 3.5. Sự phụ thuộc PySide6 trong các file kiểm thử Backend
- Khi chạy `pytest tests -v` trong môi trường headless hoặc server, cả 5 file kiểm thử trong `tests/` đều báo lỗi import:
  `ModuleNotFoundError: No module named 'PySide6'`.
- Nguyên nhân: Các file kiểm thử logic nghiệp vụ (như `test_leader_core.py`, `test_hau_db_auth_billing.py`, `test_vehicle_slots.py`) lại import các widget UI (`AdminAccountsView`, `QApplication`, `QBuffer`) ngay tại đầu file.
- Cần tách biệt rõ ràng:
  - Unit tests cho Model, Service, Server Controller (chạy độc lập không cần Qt).
  - UI / Client tests (chỉ chạy khi có môi trường Desktop PySide6).

---

## 4. BIỂU ĐỒ PHỤ THUỘC (DEPENDENCY GRAPH) & THÀNH PHẦN DÙNG CHUNG

### 4.1. Sơ đồ phân tầng hiện tại

```mermaid
flowchart TD
    subgraph ClientLayer["TẦNG CLIENT (Desktop PySide6)"]
        UI["client/ui/* (Views & Dialogs)"]
        AI["client/ai/* (Webcam & Plate Recognizer)"]
        SC["client/network/socket_client.py"]
    end

    subgraph SharedLayer["TẦNG DÙNG CHUNG (Contracts)"]
        PROTO["shared/protocol.py (Frame Header + Actions)"]
        CONST["shared/constants.py (Enums & Status)"]
        VALID["shared/validators.py (Regex & Normalization)"]
    end

    subgraph NetworkTransport["TẦNG TRUYỀN DẪN MẠNG"]
        TCP["TCP Socket Stream (Port 5555)"]
        WS["WebSocket Secure (Render /ws)"]
        GW["server/gateway.py (FastAPI Gateway)"]
    end

    subgraph ServerLayer["TẦNG SERVER (Core & Handlers)"]
        MAIN["server/main.py"]
        ROUTER["server/core/router.py"]
        SESSION["server/core/session_manager.py"]
        LOGGER["server/core/file_logger.py"]
        STATE["server/core/state_store.py"]
        OTP["server/core/otp_service.py"]
        HANDLERS["server/handlers/* (7 Handler Modules)"]
        DB["server/db.py (Neon Connection Pool)"]
    end

    subgraph DatabaseLayer["TẦNG LƯU TRỮ"]
        NEON["PostgreSQL (Neon Cloud - 18 Bảng)"]
        STORAGE["storage/ (JSONL Logs + Uploads)"]
    end

    UI --> SC
    AI --> UI
    SC --> PROTO
    SC --> TCP
    SC --> WS
    WS --> GW
    GW --> TCP
    TCP --> MAIN
    MAIN --> ROUTER
    MAIN --> SESSION
    MAIN --> HANDLERS
    HANDLERS --> ROUTER
    HANDLERS --> DB
    HANDLERS --> LOGGER
    HANDLERS --> STATE
    HANDLERS --> OTP
    DB --> NEON
    LOGGER --> STORAGE
    STATE --> STORAGE
```

### 4.2. Danh mục các thành phần dùng chung (Shared Foundation)
1. **`shared/protocol.py`**: Định nghĩa struct 4-byte big-endian length prefix, helper `send_frame`, `recv_frame`, các lớp hằng số `MsgType`, `Actions`, `PushEvents`. Không được thay đổi signature để đảm bảo tính toàn vẹn của giao thức mạng.
2. **`shared/constants.py`**: Định nghĩa Enum khớp 100% với 18 bảng CSDL: `Roles`, `AccountStatus`, `VehicleTypes`, `SlotStatus`, `RequestStatus`, `InvoiceStatus`, `ShiftTypes`, v.v.
3. **`shared/validators.py`**: Các hàm chuẩn hóa biển số Việt Nam, CCCD, Email, Số điện thoại và xử lý chuỗi Base64 ảnh.
4. **`server/core/`**: Toàn bộ hệ thống quản lý phiên (`SessionManager`), Router phân quyền RBAC (`Router`), ghi nhật ký append-only thread-safe (`FileLogger`), bộ nhớ tạm xe vãng lai (`StateStore`), dịch vụ OTP (`OTPService`).
5. **`client/ui/theme/`**: Hệ thống Design DNA dùng chung gồm `tokens.py` (bảng màu, font), `styles.qss` (stylesheet toàn cục), `components.py` (StatCard, StatusBadge, Button variants), `role_shell.py`, `parking_3d_widget.py`.

---

## 5. ĐÁNH GIÁ RỦI RO KHI DI CHUYỂN FILE (MIGRATION RISK ASSESSMENT)

| STT | Rủi ro tiềm ẩn | Mức độ | Hậu quả nếu xảy ra | Biện pháp kiểm soát & Giảm thiểu |
| :---: | :--- | :---: | :--- | :--- |
| **1** | **Crash Cloud Render khi import nhầm GUI** | **NGHIÊM TRỌNG** | Server Render bị lỗi vòng lặp khởi động (CrashLoopBackOff), toàn bộ Client không kết nối được qua WSS. | Tuyệt đối không import `PySide6`, `cv2` trong các package server của module. File `__init__.py` của module chỉ export subpackage phù hợp theo ngữ cảnh. |
| **2** | **Vỡ giao thức Client - Server (Protocol Breakage)** | **NGHIÊM TRỌNG** | Client gửi request nhưng Server không nhận diện được `action` hoặc trả response sai cấu trúc, vỡ giao diện. | Giữ nguyên 100% tên các `Actions`, format gói tin `[4B Length][JSON]` và cấu trúc `{ok, data, error, error_code}`. |
| **3** | **Lỗi Circular Import khi module hóa** | **CAO** | Python báo `ImportError: cannot import name ...` khi khởi chạy Server hoặc Client. | Thiết kế phụ thuộc một chiều: `Controller -> Service -> Model/Repository -> db`. Dùng Dependency Injection qua `ServerContext`. |
| **4** | **Lỗi hỏng Entrypoint kế thừa** | **CAO** | Các lệnh `python -m server.main`, `python -m client.main`, `uvicorn server.gateway:app` bị lỗi import đường dẫn cũ. | Duy trì toàn bộ các file cũ dưới dạng **Facade/Wrapper Adapters** chuyển tiếp lệnh vào thư mục module mới. |
| **5** | **Xung đột Git (Merge Conflicts) giữa 5 thành viên** | **TRUNG BÌNH** | Xung đột file khi merge các nhánh tính năng vào nhánh tích hợp `mvc-refactor`. | Mỗi thành viên làm việc độc lập trong thư mục `modules/m0X_...` của mình. Không chỉnh sửa chéo file của thành viên khác. |
| **6** | **Tác động dữ liệu CSDL Neon** | **NGHIÊM TRỌNG** | Mất mát hoặc sai lệch dữ liệu 18 bảng trên Cloud. | Không chạy lệnh DDL/DML xóa bảng. Mọi bài test ghi dữ liệu phải dùng Mock DB hoặc rollback transaction. |

---

## 6. KẾT LUẬN VÀ KIẾN NGHỊ CHO PHASE 1

1. **Hiện trạng hệ thống:** Kiến trúc logic đã tương đối đầy đủ và vận hành tốt trên Cloud Render + Neon PostgreSQL, nhưng cấu trúc file đang là dạng **Monolithic Handlers + Mixed UI**, vi phạm yêu cầu phân chia thư mục từng thành viên và mô hình MVC của giảng viên.
2. **Tính khả thi của Modular MVC:** Hoàn toàn khả thi và cần thiết. Việc tách thành 5 module tương ứng 5 thành viên (`m01` đến `m05`) với đầy đủ các lớp Model, View, Controller, Service sẽ giải quyết triệt để vấn đề "God Handlers", giúp từng sinh viên có không gian code độc lập để nộp bài và bảo vệ đồ án trước giảng viên.
3. **Quy tắc bất biến:** Phải duy trì tính tương thích ngược tuyệt đối (Backward Compatibility) để các script hiện tại, Dockerfile và Render Cloud tiếp tục chạy ổn định không gián đoạn.
