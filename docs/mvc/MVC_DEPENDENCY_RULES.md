# BỘ QUY TẮC PHỤ THUỘC & CÔ LẬP MÔI TRƯỜNG (MVC DEPENDENCY RULES)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. NGUYÊN TẮC CỐT LÕI

Để đảm bảo hệ thống vừa hoạt động ổn định trên **Render Cloud Server** (Headless, ~50MB RAM, không có thư viện GUI/Torch/OpenCV), vừa duy trì trải nghiệm phong phú trên **Desktop Client (PySide6)**, toàn bộ 5 module phải tuân thủ nghiêm ngặt **8 Quy tắc Phụ thuộc Bất biến**.

```mermaid
flowchart TD
    subgraph AllowedFlow["CHIỀU PHỤ THUỘC ĐƯỢC PHÉP (ALLOWED)"]
        CV[Client View] -->|gọi| CC[Client Controller]
        CC -->|gọi mạng| SC[SocketClient]
        SC <-->|TCP / WSS| ROUTER[Server Router]
        ROUTER -->|dispatch| S_CTRL[Server Controller]
        S_CTRL -->|điều phối| S_SVC[Server Service]
        S_SVC -->|truy vấn| S_MODEL[Server Model / Repository]
        S_MODEL -->|SQL| S_DB[server.db]
    end

    subgraph ForbiddenFlow["CÁC QUY TẮC CẤM TUYỆT ĐỐI (FORBIDDEN)"]
        F1["CẤM: Model / Service / Server Controller import PySide6 hoặc View"]
        F2["CẤM: Client View truy cập trực tiếp CSDL Neon hoặc db.py"]
        F3["CẤM: Package __init__.py eager-import mã nguồn GUI"]
        F4["CẤM: Module truy cập private methods của Module khác"]
    end
```

---

## 2. CHI TIẾT 8 QUY TẮC PHỤ THUỘC BẤT BIẾN

### Quy tắc 1: Model không import View hoặc PySide6
- **Nội dung:** Mọi file trong `modules/m0X_.../models/` chỉ được phép import thư viện chuẩn của Python, `shared.base.BaseRepository`, và `server.db`.
- **Lý do:** Tầng Model phục vụ máy chủ truy vấn CSDL PostgreSQL. Nếu import `PySide6`, Server trên Render sẽ bị lỗi `ModuleNotFoundError` và sập ngay khi khởi động.
- **Quy tắc kiểm tra:** Quét toàn bộ thư mục `models/`, không xuất hiện từ khóa `PySide6`, `PyQt`, `QtWidgets`, `QtCore`, `QtGui`.

### Quy tắc 2: Server Controller không import Client View
- **Nội dung:** Các file trong `modules/m0X_.../controllers/` chỉ giao tiếp với Client thông qua giao thức mạng Length-Prefix và Router.
- **Lý do:** Giữ nguyên mô hình Client–Server phân tán. Server Controller chạy trên Cloud Render, không chạy trên máy trạm của người dùng.

### Quy tắc 3: Server Service không phụ thuộc GUI
- **Nội dung:** Mọi file trong `modules/m0X_.../services/` chỉ thực hiện tính toán, điều phối dữ liệu, ghi log `FileLogger` và gọi `BaseRepository`.
- **Lý do:** Đảm bảo toàn bộ nghiệp vụ (Workflows 01–06) có thể được kiểm thử tự động 100% trong môi trường headless (CI/CD, Docker) mà không cần bật màn hình đồ họa.

### Quy tắc 4: Client View không truy cập trực tiếp Database
- **Nội dung:** Các widget trong `client/views/` (hoặc `client/ui/`) tuyệt đối không được:
  - `import server.db`
  - Thực thi câu lệnh `SELECT`, `INSERT`, `UPDATE`, `DELETE`.
  - Chứa chuỗi kết nối (connection string) hoặc mật khẩu CSDL Neon.
- **Lý do:** Bảo mật an toàn thông tin theo chuẩn 3-tier. Mọi thao tác đọc/ghi dữ liệu của người dùng bắt buộc phải gửi `REQUEST` qua socket mạng để Server kiểm tra quyền RBAC trước khi thực thi.

### Quy tắc 5: Client Controller sử dụng Network Transport hiện có
- **Nội dung:** `BaseClientController` trong từng module chỉ giao tiếp với Server thông qua đối tượng `SocketClient` đã được kết nối (TCP Socket hoặc WebSocket Secure Gateway).
- **Lý do:** Duy trì khả năng chuyển đổi linh hoạt giữa chạy mạng LAN nội bộ (TCP Port 5555) và chạy qua Internet Cloud (WSS Render).

### Quy tắc 6: Module không truy cập nội bộ của Module khác tùy tiện
- **Nội dung:** Nếu Module A cần dữ liệu do Module B quản lý (ví dụ: Ny ở M05 cần kiểm tra giá vé do Hậu ở M02 quản lý):
  - Chỉ được gọi qua Service/Repository công khai (Public Interface) hoặc truy vấn qua Router Action.
  - Không được import hoặc sửa đổi các biến private / internal state của module khác.

### Quy tắc 7: Package `__init__.py` không eager-import GUI
- **Nội dung:** File `modules/__init__.py` và các file `modules/m0X_.../__init__.py` chỉ export danh sách tên module hoặc các controller phía server.
- **Lý do:** Tránh hiện tượng khi `server.main` chạy câu lệnh `import modules` lại vô tình kéo theo việc nạp các module PySide6/OpenCV của phía Client.

### Quy tắc 8: Không tạo Circular Imports (Phụ thuộc vòng tròn)
- **Nội dung:** Chiều phụ thuộc luôn là một chiều:
  $$\text{View} \longrightarrow \text{Client Controller} \longrightarrow \text{SocketClient} \longleftrightarrow \text{Router} \longrightarrow \text{Server Controller} \longrightarrow \text{Service} \longrightarrow \text{Repository} \longrightarrow \text{db}$$
- **Quy tắc kiểm tra:** Chạy kịch bản import toàn diện phát hiện deadlock import.

---

## 3. BẢNG MA TRẬN PHỤ THUỘC HỢP LỆ (DEPENDENCY MATRIX)

| Tầng gọi \ Tầng được gọi | Model / Repo | Server Service | Server Controller | Client Controller | Client View | Shared Foundation | Server DB Pool |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Model / Repo** | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ Hợp lệ | ✅ Hợp lệ |
| **Server Service** | ✅ Hợp lệ | ❌ | ❌ | ❌ | ❌ | ✅ Hợp lệ | ❌ (qua Model) |
| **Server Controller**| ❌ (qua Svc) | ✅ Hợp lệ | ❌ | ❌ | ❌ | ✅ Hợp lệ | ❌ |
| **Client Controller**| ❌ | ❌ | ❌ (qua Mạng) | ❌ | ❌ | ✅ Hợp lệ | ❌ CẤM |
| **Client View** | ❌ CẤM | ❌ CẤM | ❌ CẤM | ✅ Hợp lệ | ❌ | ✅ Hợp lệ (Theme) | ❌ CẤM |

---

## 4. CÔNG CỤ TỰ ĐỘNG KIỂM TRA PHỤ THUỘC (AUTOMATED AUDIT SCRIPT)

Trong quá trình thành viên code Phase 3, có thể chạy đoạn script sau để tự động phát hiện vi phạm:
```powershell
# Kiểm tra không có import PySide6 trong tầng Server
Get-ChildItem -Recurse modules/*/models/*.py, modules/*/services/*.py, modules/*/controllers/*.py | Select-String "PySide6", "cv2", "torch"
```
Nếu lệnh trên không trả về bất kỳ kết quả nào, module được xác nhận tuân thủ 100% quy tắc Headless Server.
