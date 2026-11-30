# MA TRẬN VÀ KẾ HOẠCH KIỂM THỬ HỒI QUY (REGRESSION TEST PLAN)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. MỤC TIÊU VÀ NGUYÊN TẮC KIỂM THỬ HỒI QUY

Khi tái cấu trúc sang Modular MVC, việc kiểm thử hồi quy nhằm đảm bảo 3 tiêu chí cốt lõi:
1. **Bảo toàn 100% chức năng nghiệp vụ:** Không làm mất mát hoặc sai lệch bất kỳ tính năng nào trong tổng số hơn 60 chức năng lá của 5 thành viên.
2. **Bảo toàn giao thức mạng Client–Server:** Khung tin `[4-byte big-endian length prefix] + [JSON payload]`, định tuyến Router, cơ chế Session RAM và Server Push hoạt động hoàn hảo.
3. **Phân tách môi trường Headless vs Desktop:** Các bài kiểm thử logic máy chủ phải chạy được độc lập trên môi trường không có GUI (Headless/CI/Docker) mà không gặp lỗi thiếu `PySide6`.

---

## 2. MA TRẬN 11 BỘ KIỂM THỬ HỆ THỐNG TOÀN DIỆN (TEST SUITE MATRIX)

| STT | Nhóm kiểm thử | Mục tiêu xác minh | Phương pháp & Môi trường | File kiểm thử tương ứng |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **TCP Socket Core & Framing** | • Đóng gói 4-byte unsigned int big-endian header.<br>• Truyền tải an toàn gói JSON dung lượng lớn kèm chuỗi ảnh Base64 (tối đa 16MB) không bị dính gói/cắt gói.<br>• Phản hồi `PING/PONG` ngầm duy trì `last_heartbeat`. | Chạy trên socket loopback `127.0.0.1` với mock data. Không cần DB. | `modules/m01_core_network/tests/test_server_core.py` |
| **2** | **WebSocket Secure Gateway** | • Bắt tay WSS hai chiều giữa Client và FastAPI Gateway.<br>• Chuyển tiếp trong suốt khung tin length-prefix giữa WebSocket và internal TCP server.<br>• Endpoint `/health` trả về status 200, `/ready` kiểm tra pool CSDL. | Asyncio test chạy gateway local với `websockets` client. | `test_websocket_gateway.py` |
| **3** | **Xác thực 4 Vai trò & Session** | • Đăng nhập thành công 4 tài khoản chuẩn: `admin01`, `quanly01`, `nhanvien01`, `cudan_a101`.<br>• Kiểm tra mật khẩu băm `bcrypt` an toàn.<br>• Từ chối mật khẩu sai hoặc tài khoản bị khóa (`tam_khoa`).<br>• Gắn kết thông tin người dùng vào RAM `SessionManager`. | Chạy qua SocketClient kết nối Neon PostgreSQL (Read-Only). | `test_client_server.py`<br>`modules/m02_auth_database_infra/tests/test_server_auth_billing.py` |
| **4** | **Phân quyền RBAC & Thu hồi Phiên** | • Chặn Cư dân gọi các Action quản trị của Quản lý / Nhân viên.<br>• Chặn tài khoản Admin gọi các Action thay đổi dữ liệu (`is_mutation=True`).<br>• Tự động thu hồi phiên (`SESSION_REVOKED`) khi tài khoản bị khóa hoặc đổi mật khẩu. | Gửi request trái quyền qua Router và kiểm tra mã lỗi `PERMISSION_DENIED`. | `modules/m01_core_network/tests/test_server_core.py` |
| **5** | **Multi-Client Concurrency** | • Ít nhất 2 Client kết nối đồng thời trên cùng một máy chủ.<br>• Gửi liên tiếp 20 request đồng thời mà không bị nghẽn (deadlock) hoặc trả nhầm `request_id`.<br>• Đo độ trễ mạng (latency) dưới 50ms trên mạng nội bộ. | Đa luồng giả lập Client gửi request đồng thời qua ThreadPool. | `test_websocket_stability.py` |
| **6** | **Đăng ký xe & Duyệt xe (Workflow 02 & 05)** | • Cư dân gửi đăng ký xe kèm upload ảnh cà vẹt Base64 lưu vào đĩa.<br>• Quản lý xem ảnh cà vẹt, duyệt đăng ký xe Ô tô gán ô cố định (`vi_tri_do = 'da_phan_cho'`).<br>• Duyệt xe máy gán khu vực đỗ.<br>• Kiểm tra an toàn khi ngừng đăng ký (xe không đang trong bãi). | Kiểm thử giao dịch ACID trên Database / Mock Repository. | `modules/m04_vehicle_approval_slots/tests/test_server_vehicle_flow.py` |
| **7** | **Quản lý Hạn mức & Mua thêm chỗ đỗ** | • Kiểm tra công thức hạn mức ô tô căn hộ (`so_cho_oto_mac_dinh + so_cho_oto_mua_them`).<br>• Chặn duyệt ô tô thứ 2 nếu chưa mua thêm chỗ.<br>• Duyệt mua thêm chỗ tăng hạn mức căn hộ và cấp ô đỗ.<br>• Thu hồi chỗ đỗ an toàn (chặn thu hồi khi ô đang có xe đỗ). | Kiểm thử logic Service và Transaction commit/rollback. | `modules/m04_vehicle_approval_slots/tests/test_server_vehicle_flow.py` |
| **8** | **Cổng Vào/Ra Ticketless & Phí vãng lai (WF 03 & 04)** | • Nhận diện biển số chuẩn hóa Việt Nam.<br>• Xe cư dân vào cổng: nhận diện đúng, mở barie miễn phí.<br>• Chặn vào trùng lặp (Anti-Passback).<br>• Xe vãng lai: lưu phiên RAM + JSON, tính phí tự động theo giờ/lượt.<br>• Xe ra: đối chiếu ảnh vào/ra, xác nhận thu tiền giải phóng ô đỗ. | Test chuỗi hàm GateHandler với `StateStore` và `bang_gia`. | `modules/m05_gate_ai_ocr/tests/test_server_gate_flow.py` |
| **9** | **Hóa đơn tháng & Thanh toán (Workflow 06)** | • Công thức tính hóa đơn tháng căn hộ theo số xe thực tế.<br>• Sinh chuỗi QR ảo có thời hạn 5 phút kèm ảnh PNG Base64.<br>• Mô phỏng nhánh Yes (thành công -> cấp biên lai, đóng hóa đơn).<br>• Mô phỏng nhánh No (lỗi/quá hạn -> giữ hóa đơn chưa thanh toán).<br>• Thanh toán tiền mặt tại quầy bảo vệ. | Test logic BillingService và transaction bảng thanh toán. | `modules/m02_auth_database_infra/tests/test_server_auth_billing.py` |
| **10** | **Thông báo khẩn (WF 01) & Giám sát 2D/3D** | • Soạn nháp và phát thông báo Push real-time tới các phiên đang kết nối.<br>• Nút Retry gửi lại khi gặp lỗi gửi.<br>• Ghi nhận ACK tiếp nhận và trạng thái đã đọc.<br>• Thuật toán chiếu 3D Projection của `Parking3DSceneWidget` không sinh lỗi toán học khi xoay góc nhìn. | Test NotificationService và render QPainter offscreen. | `modules/m03_ui_notify_statistics/tests/test_server_notify_stats.py` |
| **11** | **Tương thích Triển khai Cloud Render** | • Cài đặt thành công chỉ với `requirements-server.txt`.<br>• Khởi chạy `uvicorn server.gateway:app` tiêu thụ < 50MB RAM.<br>• Không phát sinh lỗi `ModuleNotFoundError` do PySide6 hoặc OpenCV trên Server.<br>• Kết nối ổn định tới Neon Cloud PostgreSQL. | Kiểm thử môi trường Python sạch giả lập Render container. | Chạy lệnh test headless chuyên biệt. |

---

## 3. CHIẾN LƯỢC TÁCH RỜI KIỂM THỬ HEADLESS VÀ KIỂM THỬ GUI

Để giải quyết triệt để lỗi `ModuleNotFoundError: No module named 'PySide6'` khi chạy test trên các máy chủ không có giao diện, toàn bộ kiểm thử trong từng module được phân rã thành **2 tầng**:

```text
modules/m0X_.../tests/
├── test_server_*.py    # TẦNG 1: Kiểm thử Backend Headless (Pure Python / Psycopg / Router)
│                       # Chạy được trên mọi hệ điều hành, CI/CD, Render, Docker.
│                       # Không import bất kỳ thành phần nào của PySide6 / Qt.
│
└── test_client_*.py    # TẦNG 2: Kiểm thử Giao diện Client Desktop (PySide6 / QTest)
                        # Chạy trên máy trạm Windows của sinh viên.
                        # Tự động gắn cờ: os.environ["QT_QPA_PLATFORM"] = "offscreen"
```

### Lệnh chạy kiểm thử Backend độc lập (Khuyên dùng cho chấm điểm tự động):
```powershell
# Chạy toàn bộ các bài kiểm thử máy chủ Headless (không cần cài PySide6)
pytest modules/*/tests/test_server_*.py -v
```

### Lệnh chạy kiểm thử Tích hợp toàn hệ thống:
```powershell
# Chạy bộ test tích hợp Client - Server qua TCP
python test_client_server.py

# Chạy bộ test tích hợp WebSocket Cloud Gateway
python test_websocket_gateway.py
```

---

## 4. TIÊU CHÍ NGHIỆM THU KIỂM THỬ (ACCEPTANCE CRITERIA)

Một module được coi là hoàn thành tái cấu trúc MVC khi thỏa mãn 100% các điều kiện:
1. **Pass Rate 100%:** Toàn bộ test case trong `modules/m0X_.../tests/test_server_*.py` đạt kết quả `PASSED`.
2. **Không làm hỏng kiểm thử hệ thống:** Chạy `python test_client_server.py` và `python test_websocket_gateway.py` đạt `100% PASSED`.
3. **Không rò rỉ Secrets:** Không có mật khẩu, token thật trong file test hoặc commit log.
4. **Không làm thay đổi Schema:** Không tạo thêm bảng phụ, giữ nguyên 18 bảng PostgreSQL.
5. **Entrypoint hoạt động bình thường:** Cả 3 lệnh `python -m client.main`, `python -m server.main`, và `uvicorn server.gateway:app` khởi động thành công mà không có cảnh báo deprecation hoặc lỗi import.
