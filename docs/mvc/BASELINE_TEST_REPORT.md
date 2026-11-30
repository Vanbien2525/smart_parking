# BÁO CÁO KIỂM THỬ BASELINE HỆ THỐNG TRƯỚC KHI THỰC HIỆN PHASE 2
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

**Thời điểm kiểm tra:** 30/11/2026  
**Môi trường thực thi:** Windows 11, Python 3.13.7 (Headless Server Profile)  
**Nhánh Git:** `mvc-refactor` (tracking `origin/mvc-refactor`)  
**Mục đích:** Ghi nhận chính xác hiện trạng khả năng thực thi của các entrypoint và bộ kiểm thử hiện có trước khi can thiệp vào mã nguồn.

---

## 1. TỔNG HỢP MÔI TRƯỜNG VÀ DEPENDENCIES

### 1.1. Python Runtime
- **Phiên bản Python:** `Python 3.13.7` (64-bit).
- **Hệ điều hành:** Windows (khởi chạy PowerShell session).
- **Phân loại môi trường hiện tại:** Môi trường hiện tại chứa các thư viện của máy chủ (`requirements-server.txt`: `psycopg`, `bcrypt`, `fastapi`, `uvicorn`, `websockets`, `websocket-client`, `qrcode`, `python-dotenv`). Không cài đặt thư viện giao diện đồ họa `PySide6` hoặc `opencv-python`. Do đó, môi trường này đóng vai trò là **Headless Server Testing Environment**.

### 1.2. Trạng thái Git Baseline
- Lệnh: `git status`
- Nhánh: `mvc-refactor` (up to date with `origin/mvc-refactor`).
- Trạng thái: Working tree sạch (ngoại trừ thư mục tài liệu `docs/mvc/` đã tạo ở Phase 0 và Phase 1).

---

## 2. KẾT QUẢ KIỂM THỬ KHẢ NĂNG IMPORT ENTRYPOINT

| Entrypoint kiểm tra | Lệnh thực thi | Kết quả | Chi tiết & Nguyên nhân |
| :--- | :--- | :---: | :--- |
| **Server Main Entrypoint** | `python -c "import server.main; print('OK')"` | **PASS** | Module `server.main` import thành công 100%. Không có lỗi cú pháp hoặc thiếu dependencies server. |
| **Server Gateway Entrypoint** | `python -c "import server.gateway; print('OK')"` | **PASS** | Module `server.gateway` (FastAPI + WebSocket Gateway) import thành công 100%. |
| **Client Main Entrypoint** | `python -c "import client.main; print('OK')"` | **BLOCKED** | Lỗi: `ModuleNotFoundError: No module named 'PySide6'`.<br>*Nguyên nhân:* Môi trường máy chủ hiện tại không cài đặt thư viện GUI `PySide6` (chỉ có trong `requirements-client.txt`). Đây là hành vi đúng theo thiết kế headless. |
| **Shared Protocol** | `python -c "import shared.protocol; print('OK')"` | **PASS** | Module `shared.protocol` import thành công. Cung cấp đầy đủ framing 4-byte và danh mục Actions. |
| **Shared Constants** | `python -c "import shared.constants; print('OK')"` | **PASS** | Module `shared.constants` import thành công. Khớp 18 bảng CSDL. |
| **Shared Validators** | `python -c "import shared.validators; print('OK')"` | **PASS** | Module `shared.validators` import thành công. |

---

## 3. KẾT QUẢ KIỂM THỬ CÚ PHÁP (PYTHON COMPILEALL)

| Gói mã nguồn | Lệnh thực thi | Kết quả | Chi tiết |
| :--- | :--- | :---: | :--- |
| `server/` | `python -m compileall server -q` | **PASS** | Toàn bộ 21 file trong `server/` và `server/core/`, `server/handlers/` không có lỗi cú pháp. |
| `shared/` | `python -m compileall shared -q` | **PASS** | Toàn bộ các file trong `shared/` không có lỗi cú pháp. |
| `client/` | `python -m compileall client -q` | **PASS** | Toàn bộ các file giao diện, AI, network trong `client/` không có lỗi cú pháp. |

---

## 4. PHÂN LOẠI CHI TIẾT CÁC BÀI KIỂM THỬ HIỆN CÓ (TEST SUITES AUDIT)

Tuân thủ nghiêm ngặt nguyên tắc: **Không báo PASS nếu bài test chưa thực thi hoặc không thể thực thi. Phân loại minh bạch PASS, FAIL, SKIP, BLOCKED kèm nguyên nhân.**

| Tên file kiểm thử | Trạng thái | Số test | Nguyên nhân chi tiết & Hiện tượng ghi nhận |
| :--- | :---: | :---: | :--- |
| `tests/test_leader_core.py` | **BLOCKED** | 0/4 (errors) | **Lỗi import PySide6 tại dòng 20:** File test này kiểm tra logic mạng nhưng lại import trực tiếp `from PySide6.QtWidgets import QApplication, QPushButton...` ở đầu file. Do đó `pytest` thất bại ngay tại giai đoạn Test Collection. |
| `tests/test_hau_db_auth_billing.py` | **BLOCKED** | 0/4 (errors) | **Lỗi import PySide6 tại dòng 19:** `from PySide6.QtWidgets import QApplication` ở đầu file kiểm thử DB/Auth khiến test runner bị chặn tại môi trường headless. |
| `tests/test_minh_notify_stats_3d.py` | **BLOCKED** | 0/3 (errors) | **Lỗi import PySide6 tại dòng 21:** `from PySide6.QtCore import QPointF, Qt`. |
| `tests/test_vehicle_slots.py` | **BLOCKED** | 0/3 (errors) | **Lỗi import PySide6 tại dòng 28:** `from PySide6.QtCore import QBuffer, QIODevice`. |
| `tests/test_gate_ai.py` | **BLOCKED** | 0/3 (errors) | **Lỗi import PySide6 tại dòng 31:** `from PySide6.QtCore import QBuffer, QIODevice`. |
| `test_client_server.py` (root) | **BLOCKED** | 0/8 | Bài test này khởi chạy `create_socket_server()`, sau đó gọi `db.init_pool(DEFAULT_CONFIG)`. Do môi trường local không có file `.env` chứa chuỗi kết nối Neon (host mặc định là `localhost:5432` không chạy PostgreSQL), tiến trình kết nối CSDL bị timeout 30s. Đồng thời, theo quy tắc an toàn không chạy test ghi dữ liệu lên Neon production. |
| `test_neon.py` (root) | **SKIP / BLOCKED** | 0/21 | Bỏ qua để bảo vệ dữ liệu sản xuất. Môi trường local không có file `.env` chứa mật khẩu CSDL Neon. Không được phép chạy script trực tiếp lên Neon production nếu chưa có database test riêng. |
| `test_websocket_gateway.py` (root) | **PARTIAL / BLOCKED** | 2 PASS / 7 FAIL | • **2 PASS:** `Gateway Lifespan startup` (khởi chạy thành công FastAPI lifespan) và `Gateway graceful shutdown`.<br>• **7 FAIL (Blocked by DB timeout):** Do `db.init_pool` cố kết nối `localhost:5432` và chờ timeout 30 giây, vòng lặp thăm dò socket của test harness (tối đa 5.5 giây) bị hết hạn trước khi Uvicorn hoàn tất lắng nghe, dẫn đến lỗi `WinError 10061 (Connection refused)`. |
| `test_websocket_stability.py` (root) | **SKIP** | - | Bỏ qua vì phụ thuộc vào việc Gateway đã kết nối sẵn sàng tới CSDL. |

---

## 5. KẾT LUẬN VÀ HÀNH ĐỘNG CẦN THỰC HIỆN TRONG PHASE 2

1. **Vấn đề cốt lõi:** Các bài test hiện tại trong `tests/` bị thiết kế trộn lẫn giữa logic máy chủ (không cần Qt) và logic giao diện (cần PySide6). Điều này ngăn cản việc chạy kiểm thử tự động trên máy chủ Render hoặc môi trường CI.
2. **Giải pháp kiến trúc trong Phase 2:**
   - Xây dựng tầng nền tảng dùng chung `shared/base.py` độc lập hoàn toàn với `PySide6`.
   - Tạo cấu trúc module hóa có phân chia rõ ràng: `test_server_*.py` (kiểm thử logic chạy headless 100%) và `test_client_*.py` (kiểm thử giao diện khi có môi trường Desktop).
   - Xây dựng cơ chế Mock Database Provider cho các bài test server để không bị phụ thuộc vào việc có hay không có kết nối CSDL PostgreSQL thật khi chạy unit test.
