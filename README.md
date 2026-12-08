# Smart Parking · Hệ thống quản lý bãi giữ xe chung cư Đào Tiên

**Đồ án môn Lập trình mạng** · Python · PySide6 · TCP Socket · PostgreSQL

Smart Parking kết nối các máy trạm của cư dân, nhân viên trực cổng, quản lý và quản trị viên với một Server chung. Một hồ sơ xe đi qua nhiều máy trạm: cư dân gửi ảnh cà vẹt, quản lý duyệt và gán chỗ, nhân viên nhận diện biển số tại cổng. Các máy cùng tra cứu trạng thái do Server quản lý. Khi có cảnh báo khẩn, Server có thể gửi thông báo tới các Client đang kết nối ngay cả khi người dùng chưa bấm tải lại.

[Thành viên và module](#cấu-trúc-mvc-theo-module) · [Cây thư mục đầy đủ](#cây-thư-mục-đầy-đủ) · [Kiến trúc Client–Server](#kiến-trúc-client-và-server) · [Cài đặt](#cài-đặt-trên-windows) · [Chạy trên mạng LAN](#chạy-client-và-server) · [Kiểm thử](#kiểm-tra)

## Cấu trúc MVC theo module

Mỗi thành viên phụ trách một thư mục trong `modules/`. Mở liên kết ở cột **Module** để xem README riêng, lần theo một luồng MVC trong mã nguồn và chạy test của thành viên đó. Tài khoản phụ trách từng đường dẫn được khai báo trong [CODEOWNERS](.github/CODEOWNERS).

| Thành viên | Module | Phạm vi phụ trách |
| --- | --- | --- |
| **Biên** · Trưởng nhóm · [@Vanbien2525](https://github.com/Vanbien2525) | [`core_network`](modules/core_network/README.md) | Thiết kế giao thức TCP, xử lý kết nối hai phía, định tuyến, phân quyền, quản lý phiên và heartbeat. Cung cấp dịch vụ gửi OTP, ghi nhật ký, dashboard quản lý và các màn hình Admin chỉ đọc. |
| **Hậu** · [@VietHau1010](https://github.com/VietHau1010) | [`auth_infra_billing`](modules/auth_infra_billing/README.md) | Thiết kế schema và lớp kết nối PostgreSQL. Xử lý đăng nhập, khôi phục mật khẩu, hồ sơ, nhân sự, danh mục khu vực và ô đỗ, bảng giá, hóa đơn tháng và thanh toán của cư dân. |
| **Minh** · [@VanMinh11033](https://github.com/VanMinh11033) | [`monitoring_notify_stats`](modules/monitoring_notify_stats/README.md) | Xây dựng khung giao diện PySide6 dùng chung, sơ đồ bãi 2D/3D, thông báo đẩy và xác nhận cảnh báo khẩn. Phụ trách thống kê doanh thu, lượt xe và lịch sử vào/ra. |
| **Long** · [@Long2010dau](https://github.com/Long2010dau) | [`vehicle_slots`](modules/vehicle_slots/README.md) | Xử lý đăng ký, sửa hoặc ngừng xe cư dân, tải ảnh cà vẹt, duyệt hồ sơ, gán ô cho xe, cấp thêm hoặc thu hồi chỗ theo căn hộ và tra cứu vị trí xe. |
| **Ny** · [@kanh09](https://github.com/kanh09) | [`gate_ai_ocr`](modules/gate_ai_ocr/README.md) | Đọc webcam, nhận diện biển số, đối chiếu xe ở cổng vào/ra, chặn lượt vào trùng, tính phí vãng lai, tra cứu xe cho nhân viên và tổng hợp tiền thu theo ca. |

Một ô đỗ minh họa cách các module phối hợp. Hậu quản lý danh mục ô và khu vực. Long dùng danh mục đó để gán một ô cho xe cư dân. Ny ghi nhận lúc xe thực sự vào hoặc rời ô. Minh hiển thị tình trạng sử dụng trên sơ đồ bãi. Các thao tác đi qua kết nối và router do Biên phụ trách.

## Cây thư mục đầy đủ

Cây dưới đây hiển thị toàn bộ file được Git theo dõi, gồm năm module, các điểm khởi động, schema, test, tài liệu và cấu hình mẫu. Mỗi nhánh module ghi trực tiếp **tên thành viên và tài khoản GitHub**. Các file `__init__.py` đánh dấu package Python. Các file `.gitkeep` giữ chỗ cho những thư mục sẽ chứa dữ liệu khi chạy.

```text
smart_parking/
├── modules/                                  # Năm module theo phân công
│   ├── core_network/                         # Biên · @Vanbien2525 — mạng TCP và quản trị
│   │   ├── client/
│   │   │   ├── views/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── admin_views.py
│   │   │   │   └── dashboard_view.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── admin.py
│   │   │   │   ├── dashboard.py
│   │   │   │   └── view_controller.py
│   │   │   ├── network/
│   │   │   │   ├── __init__.py
│   │   │   │   └── socket_client.py
│   │   │   └── __init__.py
│   │   ├── server/
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   └── admin.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── admin.py
│   │   │   │   ├── session_manager.py
│   │   │   │   └── state_store.py
│   │   │   ├── network/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── router.py
│   │   │   │   └── socket_server.py
│   │   │   ├── services/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── file_logger.py
│   │   │   │   └── otp_service.py
│   │   │   └── __init__.py
│   │   ├── shared/
│   │   │   ├── __init__.py
│   │   │   ├── constants.py
│   │   │   ├── protocol.py
│   │   │   └── validators.py
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   └── test_leader_core.py
│   │   ├── __init__.py
│   │   └── README.md
│   ├── auth_infra_billing/                   # Hậu · @VietHau1010 — tài khoản, hạ tầng, hóa đơn
│   │   ├── client/
│   │   │   ├── views/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── bills_payment_view.py
│   │   │   │   ├── finance_view.py
│   │   │   │   ├── forgot_password_dialog.py
│   │   │   │   ├── hr_view.py
│   │   │   │   ├── infra_pricing_view.py
│   │   │   │   ├── login_dialog.py
│   │   │   │   └── profile_view.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── bills_payment.py
│   │   │   │   ├── finance.py
│   │   │   │   ├── forgot_password_dialog.py
│   │   │   │   ├── hr.py
│   │   │   │   ├── infra_pricing.py
│   │   │   │   ├── login_dialog.py
│   │   │   │   └── profile.py
│   │   │   └── __init__.py
│   │   ├── server/
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── billing.py
│   │   │   │   └── infra.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── billing.py
│   │   │   │   └── infra.py
│   │   │   └── __init__.py
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── .gitkeep
│   │   │   ├── db.py
│   │   │   ├── reporting.py
│   │   │   ├── schema.sql
│   │   │   └── seed_data.sql
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   └── test_hau_db_auth_billing.py
│   │   ├── __init__.py
│   │   └── README.md
│   ├── monitoring_notify_stats/              # Minh · @VanMinh11033 — giám sát, thông báo, thống kê
│   │   ├── client/
│   │   │   ├── views/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── main_window.py
│   │   │   │   ├── resident_notify_view.py
│   │   │   │   ├── staff_monitor_notify_view.py
│   │   │   │   └── stats_history_view.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── main_window.py
│   │   │   │   ├── staff_monitor_notify.py
│   │   │   │   └── stats_history.py
│   │   │   ├── theme/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── components.py
│   │   │   │   ├── parking_3d_widget.py
│   │   │   │   ├── role_shell.py
│   │   │   │   ├── styles.qss
│   │   │   │   └── tokens.py
│   │   │   └── __init__.py
│   │   ├── server/
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── monitor.py
│   │   │   │   └── notify.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── monitor.py
│   │   │   │   └── notify.py
│   │   │   └── __init__.py
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   └── test_minh_notify_stats_3d.py
│   │   ├── __init__.py
│   │   └── README.md
│   ├── vehicle_slots/                        # Long · @Long2010dau — xe cư dân và phân chỗ
│   │   ├── client/
│   │   │   ├── views/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── extra_slot_view.py
│   │   │   │   ├── slot_picker_dialog.py
│   │   │   │   ├── vehicle_approval_view.py
│   │   │   │   ├── vehicle_lookup_view.py
│   │   │   │   └── vehicle_view.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── extra_slot.py
│   │   │   │   ├── slot_picker.py
│   │   │   │   ├── vehicle_approval.py
│   │   │   │   ├── vehicle_lookup.py
│   │   │   │   └── vehicle.py
│   │   │   └── __init__.py
│   │   ├── server/
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   └── vehicle.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   └── vehicle.py
│   │   │   └── __init__.py
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   └── test_vehicle_slots.py
│   │   ├── __init__.py
│   │   └── README.md
│   ├── gate_ai_ocr/                          # Ny · @kanh09 — nhận diện biển số và kiểm soát cổng
│   │   ├── client/
│   │   │   ├── views/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── gate_in_view.py
│   │   │   │   ├── gate_out_view.py
│   │   │   │   ├── shift_revenue_view.py
│   │   │   │   └── staff_lookup_view.py
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── gate_in.py
│   │   │   │   ├── gate_out.py
│   │   │   │   ├── shift_revenue.py
│   │   │   │   └── staff_lookup.py
│   │   │   ├── ai/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── camera_worker.py
│   │   │   │   └── plate_recognizer.py
│   │   │   └── __init__.py
│   │   ├── server/
│   │   │   ├── controllers/
│   │   │   │   ├── __init__.py
│   │   │   │   └── gate.py
│   │   │   ├── models/
│   │   │   │   ├── __init__.py
│   │   │   │   └── gate.py
│   │   │   └── __init__.py
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   └── test_gate_ai.py
│   │   ├── __init__.py
│   │   └── README.md
│   └── __init__.py
├── client/
│   ├── __init__.py
│   ├── admin_window.py
│   ├── composition.py                        # Ghép các màn hình cho từng vai trò
│   ├── main.py                               # Điểm khởi động Client
│   └── manager_window.py
├── server/
│   ├── __init__.py
│   ├── config.py                             # Đọc cấu hình và định vị storage
│   ├── main.py                               # Điểm khởi động Server và đăng ký route
│   └── window.py                             # Theo dõi và xuất nhật ký Server
├── tests/
│   ├── integration/                          # Kiểm thử TCP và PostgreSQL giữa các module
│   │   ├── tcp_contract.json
│   │   ├── test_mvc_contract.py
│   │   ├── test_postgres_workflows.py
│   │   └── test_server_monitor.py
│   └── __init__.py
├── storage/                                  # Dữ liệu được tạo khi ứng dụng chạy
│   ├── logs/
│   │   └── .gitkeep
│   ├── state/
│   │   └── .gitkeep
│   └── uploads/
│       ├── cavet/
│       │   └── .gitkeep
│       ├── gates_in/
│       │   └── .gitkeep
│       └── gates_out/
│           └── .gitkeep
├── docs/
│   ├── plans/
│   │   ├── 01_leader_bien_core_network.md
│   │   ├── 02_hau_db_auth_infra.md
│   │   ├── 03_minh_ui_notify_stats.md
│   │   ├── 04_long_vehicle_slots.md
│   │   ├── 05_ny_gate_ai_ocr.md
│   │   └── README.md
│   └── mvc-verification.md
├── .github/
│   └── CODEOWNERS
├── .env.example
├── .gitignore
├── conftest.py                               # Vòng đời Qt trong phiên kiểm thử
├── design_dna.json
├── DESIGN_SYSTEM.md
├── README.md
└── requirements.txt
```

## Kiến trúc Client và Server

Client và Server chạy trong hai tiến trình riêng. Trên máy trạm, `client/main.py` khởi tạo ứng dụng Qt và kết nối TCP. Sau đăng nhập, `client/composition.py` ghép các màn hình theo vai trò. Trên máy chủ, `server/main.py` tạo các dịch vụ dùng chung, đăng ký action của năm module và mở cổng lắng nghe. PostgreSQL được truy cập từ phía Server. [Khởi động Client](client/main.py) · [Ghép màn hình](client/composition.py) · [Khởi động Server](server/main.py)

```mermaid
flowchart LR
    V["View trên máy trạm"] --> CC["Controller phía Client"]
    CC --> SC["SocketClient"]
    SC <-->|"TCP · JSON UTF-8"| R["SocketServer và Router"]
    R --> CS["Controller phía Server"]
    CS --> M["Model nghiệp vụ"]
    M --> DB[("PostgreSQL")]
    M --> FS["Ảnh, trạng thái và nhật ký"]
```

### Giao thức mạng

Mỗi bản tin gồm **4 byte đầu ghi độ dài nội dung theo big-endian**, tiếp theo là JSON mã hóa UTF-8. Bên nhận đọc đủ số byte trước khi giải mã. Cách đóng gói này cho phép truyền cả yêu cầu ngắn và bản tin chứa ảnh Base64 trên cùng luồng TCP. [Định dạng bản tin](modules/core_network/shared/protocol.py)

| Loại bản tin | Hướng truyền | Cách sử dụng |
| --- | --- | --- |
| `REQUEST` | Client → Server | Mang `request_id`, tên `action` và `payload`. Router kiểm tra phiên đăng nhập và quyền thực hiện action. |
| `RESPONSE` | Server → Client | Dùng cùng `request_id` để Client ghép phản hồi với yêu cầu đang chờ. Trường `ok` cho biết thành công hay thất bại, kèm dữ liệu hoặc lỗi. |
| `PUSH` | Server → Client | Mang tên sự kiện và dữ liệu. Bốn sự kiện gồm thông báo thường, cảnh báo khẩn, thay đổi trạng thái bãi và thu hồi phiên. |

### Một luồng MVC trong mã nguồn

Khi cư dân bấm **Tra cứu xe**, từ khóa tìm kiếm do Client cung cấp, còn danh tính cư dân được Server xác định từ phiên đã đăng nhập.

1. **View** đọc ô tìm kiếm rồi phát tín hiệu `lookup_requested`. [vehicle_lookup_view.py](modules/vehicle_slots/client/views/vehicle_lookup_view.py)
2. **Controller phía Client** nhận từ khóa, gửi action `vehicle.resident_lookup` qua socket và chờ phản hồi. [vehicle_lookup.py](modules/vehicle_slots/client/controllers/vehicle_lookup.py)
3. **Router** kiểm tra quyền. **Controller phía Server** chuẩn hóa từ khóa và chuyển phiên cùng từ khóa cho Model. [Router](modules/core_network/server/network/router.py) · [VehicleController](modules/vehicle_slots/server/controllers/vehicle.py)
4. **Model** tìm các phương tiện thuộc cư dân trong phiên và lấy thông tin vị trí, lịch sử tương ứng. Server gửi kết quả về qua TCP. Controller phía Client chuyển dữ liệu cho View hiển thị. [VehicleModel](modules/vehicle_slots/server/models/vehicle.py)

## Chức năng và quyền sử dụng

| Vai trò | Chức năng trên máy trạm | Ví dụ nghiệm thu |
| --- | --- | --- |
| **Cư dân** | Quản lý xe và ảnh cà vẹt, xin thêm chỗ, tra cứu phương tiện của mình, nhận thông báo, xem và thanh toán hóa đơn tháng. | Đăng nhập bằng hai tài khoản cư dân và tìm cùng một biển số để kiểm tra phạm vi dữ liệu của mỗi người. |
| **Nhân viên** | Nhận diện biển số, xác nhận lượt vào/ra, thu phí xe vãng lai, tra cứu phương tiện, xem doanh thu ca và xác nhận cảnh báo. | Cho xe vào một lần, kiểm tra yêu cầu vào trùng, sau đó đối chiếu ảnh lúc vào khi xe ra. |
| **Quản lý** | Duyệt hồ sơ xe, phân ô, quản lý nhân sự và hạ tầng, điều chỉnh bảng giá, theo dõi công nợ, thống kê và phát thông báo. | Duyệt hồ sơ do cư dân gửi, chọn ô phù hợp rồi kiểm tra kết quả bằng tài khoản cư dân. |
| **Admin** | Giám sát tài khoản, phiên TCP, nhật ký, dashboard và các báo cáo ở chế độ chỉ đọc. | Mở hai Client, xem danh sách phiên. Router chặn action thay đổi dữ liệu của Admin. |

## Cơ sở dữ liệu và lưu trữ

PostgreSQL quản lý **18 bảng**. Quan hệ giữa các nhóm dữ liệu dưới đây giải thích vì sao một lượt gửi xe có thể liên quan đến nhiều module. [Schema PostgreSQL](modules/auth_infra_billing/database/schema.sql)

| Nhóm | Bảng | Mục đích |
| --- | --- | --- |
| Tài khoản và con người | `tai_khoan`, `can_ho`, `cu_dan`, `nhan_vien` | Liên kết tài khoản với vai trò, cư dân, căn hộ hoặc nhân viên thực hiện thao tác. |
| Hạ tầng và phân bổ | `loai_phuong_tien`, `khu_vuc`, `vi_tri_do`, `phan_bo_cho_do` | Mô tả loại xe, sức chứa, ô đỗ và quyền sử dụng chỗ. |
| Xe và yêu cầu của cư dân | `phuong_tien`, `yeu_cau_dang_ky_xe`, `yeu_cau_mua_them_cho`, `quan_ly_phuong_tien_ra_vao` | Theo dõi hồ sơ xe, yêu cầu chờ duyệt và tình trạng xe trong bãi. |
| Giá, phí và thanh toán | `bang_gia`, `bao_cao_luot_va_thu_phi`, `hoa_don_thang`, `giao_dich_thanh_toan` | Tính phí, đối chiếu tiền thu theo lượt hoặc theo tháng và ghi giao dịch. |
| Thông báo | `thong_bao`, `nguoi_nhan_thong_bao` | Lưu nội dung, danh sách người nhận và trạng thái tiếp nhận của từng tài khoản. |

Thư mục `storage/` trên Server chứa dữ liệu phát sinh ngoài PostgreSQL. `uploads/cavet/` giữ ảnh giấy đăng ký xe, `uploads/gates_in/` và `uploads/gates_out/` giữ ảnh đối chiếu tại cổng. `state/` lưu trạng thái như các lượt vãng lai đang mở. `logs/` chứa nhật ký JSONL theo ngày về kết nối và yêu cầu TCP, đăng nhập, thao tác, lỗi và lịch sử bãi. Khi chuyển máy Server, cần mang theo cả database lẫn thư mục `storage/` để tra cứu lại được ảnh và trạng thái cũ.

## Cài đặt trên Windows

### 1. Chuẩn bị môi trường Python

Máy Client cần môi trường Python và giao diện desktop. Máy Server cần kết nối tới dịch vụ PostgreSQL. Phiên bản nhóm đã dùng để nghiệm thu là **Python 3.13 và PostgreSQL 18**. Từ thư mục gốc repository, mở PowerShell và chạy:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### 2. Cấu hình môi trường

| Máy | Biến trong `.env` | Giá trị cần chuẩn bị |
| --- | --- | --- |
| Server | `SERVER_HOST`, `SERVER_PORT` | Địa chỉ lắng nghe và cổng TCP. Mẫu cấu hình dùng `0.0.0.0` và `5555`. |
| Server | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Địa chỉ PostgreSQL, tên database và tài khoản có quyền trên database đó. |
| Server gửi email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_APP_PASSWORD` | Thông tin dịch vụ gửi OTP cho luồng khôi phục mật khẩu. |
| Client | `CLIENT_CONNECT_HOST`, `SERVER_PORT` | Địa chỉ máy Server và cổng kết nối lấy từ cấu hình. |
| Client tại cổng | `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Cấu hình nhận diện qua Gemini. Luồng nhận diện cục bộ dùng OpenCV và EasyOCR, có hỗ trợ model YOLO khi có trọng số tương ứng. |

Dùng `.env.example` làm mẫu để tạo `.env` riêng trên từng máy. Khóa API, mật khẩu PostgreSQL và mật khẩu ứng dụng SMTP thuộc cấu hình cục bộ. [Cấu hình mẫu](.env.example) · [Bộ nhận diện biển số](modules/gate_ai_ocr/client/ai/plate_recognizer.py)

### 3. Khởi tạo database và tài khoản demo

Trên máy có công cụ dòng lệnh PostgreSQL, các lệnh dưới đây tạo **database demo mới** với tên `smart_parking`, dựng bảng rồi nạp dữ liệu. Với database nhóm đang sử dụng, cấu hình `.env` trỏ tới database hiện có.

```powershell
createdb -U postgres smart_parking
psql -v ON_ERROR_STOP=1 -U postgres -d smart_parking -f modules/auth_infra_billing/database/schema.sql
psql -v ON_ERROR_STOP=1 -U postgres -d smart_parking -f modules/auth_infra_billing/database/seed_data.sql
```

| Vai trò | Tài khoản trong bộ dữ liệu demo |
| --- | --- |
| Quản lý | `quanly01` |
| Nhân viên | `nhanvien01` |
| Cư dân | `cudan_a101`, `cudan_b202` |
| Admin | `admin01` |

Mật khẩu của các tài khoản mẫu là `123456`. Bộ dữ liệu cũng tạo khu vực, vị trí đỗ và xe cư dân để nhóm có thể bắt đầu tra cứu sau khi đăng nhập. [Dữ liệu mẫu](modules/auth_infra_billing/database/seed_data.sql)

## Chạy Client và Server

Trên Windows, nhấn đúp [Server GUI.vbs](<Server GUI.vbs>) để mở cửa sổ máy chủ, rồi nhấn đúp [Client GUI.vbs](<Client GUI.vbs>) để mở màn hình đăng nhập. Hai tệp dùng `pythonw.exe` trong `.venv` và chỉ hiển thị giao diện ứng dụng. Khi cần xem lỗi khởi động trong terminal, dùng [Server.bat](Server.bat) hoặc [Client.bat](Client.bat).

**Terminal trên máy Server** — kích hoạt môi trường Python, sau đó khởi động máy chủ và mở cửa sổ theo dõi:

```powershell
python -m server.main
```

Cửa sổ Server hiển thị số Client đã đăng nhập và nhật ký của phiên chạy theo thời gian thực. Mỗi lần đăng nhập hoặc đăng xuất có một bản ghi với tên tài khoản, vai trò và kết quả. Chọn một dòng để xem gói Client gửi và phản hồi Server. Nút **Xuất nhật ký TXT** xuất toàn bộ nhật ký trong `storage/logs/` thành văn bản UTF-8. Mỗi lượt TCP có socket Client, mã yêu cầu, thời gian của ba bước **Nhận gói → Xử lý → Phản hồi**, nội dung gửi và nhận, định dạng và dung lượng tệp đính kèm. Các sự kiện hệ thống và nghiệp vụ nằm ở phần cuối. Bản xem trước của gói TCP che mật khẩu, OTP, token và dữ liệu Base64, đồng thời rút gọn dữ liệu lớn.

Bấm **Dừng Server** để ngắt kết nối các Client và xem dòng **Server đã tắt** ngay trên cửa sổ. Đóng cửa sổ cũng dừng máy chủ và lưu bản ghi này. Nếu cổng đang được sử dụng, dừng phiên Server cũ rồi mở lại. Dùng `python -m server.main --headless` khi cần chạy trong terminal.

**Terminal trên mỗi máy Client** — kích hoạt môi trường Python của máy đó, sau đó mở giao diện:

```powershell
python -m client.main
```

Khi chạy trên một máy, Client mặc định dùng `127.0.0.1:5555`. Khi chạy trên hai máy cùng LAN, dùng `ipconfig` trên máy Server để tìm IPv4 của card mạng đang dùng rồi đặt địa chỉ đó vào `CLIENT_CONNECT_HOST` trong tệp `.env` của Client. Nếu Server dùng cổng khác `5555`, đặt `SERVER_PORT` tương ứng trong cùng tệp cấu hình.

Client mở ở trạng thái **Chưa kết nối Server**. Nút **Đăng nhập** kết nối tới địa chỉ đã nhập để xác thực tài khoản. Phiên đã đăng nhập được giữ khi người dùng để màn hình yên. **Đăng xuất** kết thúc phiên, đóng kết nối và đưa Client về màn hình đăng nhập.

### Kịch bản trình bày cho năm thành viên

| Thành viên | Thao tác demo | Kết quả quan sát |
| --- | --- | --- |
| Biên | Mở hai Client, đăng nhập và dùng tài khoản Admin xem danh sách phiên. | Mỗi kết nối có thông tin phiên riêng trên Server. |
| Hậu | Đăng nhập bằng tài khoản cư dân, mở hóa đơn tháng đã sinh rồi thực hiện luồng thanh toán QR mô phỏng. | Hóa đơn cập nhật trạng thái và có giao dịch tương ứng. |
| Minh | Từ Client quản lý phát cảnh báo khẩn. Trên Client nhân viên, mở thông báo và xác nhận. | Server chủ động đẩy cảnh báo và ghi nhận xác nhận của người nhận. |
| Long | Cư dân gửi hồ sơ xe. Quản lý duyệt và gán ô. Cư dân tra cứu lại biển số. | Hồ sơ đã duyệt hiển thị đúng xe và vị trí của cư dân. |
| Ny | Dùng webcam ở máy trực cổng để đọc biển số, xác nhận xe vào rồi kiểm tra xe ở cổng ra. | Hiển thị ảnh lúc vào, đối chiếu biển số và ghi nhận lượt ra cùng khoản phí nếu có. |

## Kiểm tra

| Phạm vi | Lệnh | Nội dung kiểm tra |
| --- | --- | --- |
| Bộ test mặc định | `python -m pytest -q` | Test của năm module, Controller tra cứu và hợp đồng TCP. Bài cần database PostgreSQL riêng được bỏ qua khi chưa bật tùy chọn. |
| Một module | `python -m pytest -q modules/vehicle_slots/tests` | Chạy riêng test đăng ký, duyệt xe, phân bổ chỗ và tra cứu. Thay tên module để kiểm tra phần của thành viên khác. |
| Client–Server với PostgreSQL | Lệnh PowerShell bên dưới | Chạy toàn bộ bộ test, gồm sáu luồng nghiệp vụ qua TCP, bốn vai trò, thu hồi phiên và đọc lại ảnh sau khi Server khởi động lại. |

```powershell
$env:SMART_PARKING_TEST_POSTGRES = "1"
python -m pytest -q
```

Bài tích hợp cần tài khoản PostgreSQL có quyền tạo database. Nó tạo database có tên riêng, chạy ứng dụng với vùng lưu trữ tạm rồi dọn database thử nghiệm. Mốc nghiệm thu bản MVC ghi nhận **36/36 test đạt**, với hợp đồng **92 action và 4 sự kiện push**. Việc kiểm chứng trên hai máy LAN và nhận diện qua webcam vật lý là phần thực hành trên máy demo. [Biên bản nghiệm thu](docs/mvc-verification.md) · [Bài test PostgreSQL](tests/integration/test_postgres_workflows.py) · [Hợp đồng TCP](tests/integration/tcp_contract.json)

### Xử lý sự cố khi chạy demo

| Hiện tượng | Kiểm tra |
| --- | --- |
| Client trên máy khác báo mất kết nối | Kiểm tra Server đã lắng nghe, host trên Client là IPv4 LAN của máy Server và hai bên dùng cùng port. Từ máy Client chạy `Test-NetConnection <IP-Server> -Port 5555` rồi kiểm tra tường lửa nếu phép thử TCP thất bại. |
| Kết nối TCP được nhưng đăng nhập mẫu thất bại | Đối chiếu `DB_NAME`, tài khoản PostgreSQL và database đã nạp `seed_data.sql`. Xem nhật ký đăng nhập và lỗi trong `storage/logs/`. |
| Lịch sử xe còn nhưng thiếu ảnh | Kiểm tra các tệp trong `storage/uploads/` ở máy Server, đặc biệt sau khi phục hồi database hoặc chuyển máy. |
| Cổng không hiển thị khung hình | Kiểm tra webcam trên máy **Client trực cổng**, quyền dùng camera của Windows và ứng dụng khác đang giữ thiết bị. Sau khi thấy hình, thử nhận diện rồi đối chiếu biển số trước khi xác nhận. |

Các kế hoạch triển khai ban đầu của từng thành viên nằm trong [docs/plans](docs/plans/README.md). Quy ước widget, màu sắc và kiểu chữ của ứng dụng được mô tả trong [hệ thống thiết kế](DESIGN_SYSTEM.md).
