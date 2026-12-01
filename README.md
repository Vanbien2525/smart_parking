# Smart Parking · Bãi giữ xe chung cư Đào Tiên

Đồ án môn **Lập trình mạng** mô phỏng hoạt động của bãi xe chung cư từ lúc cư dân đăng ký phương tiện đến khi nhân viên quét biển số ở cổng. Mỗi máy trạm chạy ứng dụng desktop **PySide6**. Một **TCP Server** dùng chung xác thực tài khoản, kiểm tra quyền, xử lý nghiệp vụ và truy cập **PostgreSQL**.

## Chức năng theo vai trò

| Người sử dụng | Công việc trong ứng dụng |
| --- | --- |
| Cư dân | Đăng ký xe và gửi ảnh cà vẹt, xin thêm chỗ đỗ, tra cứu xe của mình, xem hóa đơn, mô phỏng thanh toán QR và nhận thông báo. |
| Nhân viên trực cổng | Nhận diện biển số bằng camera/OCR, xác nhận xe vào và ra, thu phí xe vãng lai, tra cứu phương tiện và xem doanh thu ca. |
| Quản lý | Duyệt hồ sơ và gán chỗ đỗ, quản lý nhân sự, khu vực và bảng giá, theo dõi công nợ, xem thống kê và phát cảnh báo khẩn. |
| Admin | Xem tài khoản, phiên TCP, nhật ký và báo cáo. Server chặn các action thay đổi dữ liệu của vai trò này. |

## Cấu trúc MVC theo module

| Module | Thành viên | Phần việc và ví dụ để trình bày |
| --- | --- | --- |
| [`core_network`](modules/core_network/) | **Biên** · [@Vanbien2525](https://github.com/Vanbien2525) | Giao thức TCP, router, phiên, heartbeat, log và dịch vụ gửi OTP. **Demo:** Admin xem các phiên đang kết nối. |
| [`auth_infra_billing`](modules/auth_infra_billing/) | **Hậu** · [@VietHau1010](https://github.com/VietHau1010) | PostgreSQL, đăng nhập, nhân sự, danh mục ô đỗ, bảng giá và hóa đơn. **Demo:** cư dân đăng nhập hoặc thanh toán hóa đơn tháng. |
| [`monitoring_notify_stats`](modules/monitoring_notify_stats/) | **Minh** · [@VanMinh11033](https://github.com/VanMinh11033) | Khung giao diện, giám sát bãi 2D/3D, thống kê, lịch sử và thông báo. **Demo:** quản lý phát cảnh báo, nhân viên nhận và xác nhận trên Client khác. |
| [`vehicle_slots`](modules/vehicle_slots/) | **Long** · [@Long2010dau](https://github.com/Long2010dau) | Hồ sơ xe cư dân, duyệt xe, phân bổ và thu hồi chỗ đỗ. **Demo:** cư dân tra cứu xe đã được gán ô. |
| [`gate_ai_ocr`](modules/gate_ai_ocr/) | **Ny** · [@kanh09](https://github.com/kanh09) | Webcam, OCR, kiểm soát cổng, phí vãng lai và doanh thu ca. **Demo:** nhận diện cùng một biển số ở cổng vào và cổng ra. |

Mỗi thư mục module có README dẫn đến View, Controller hai phía, Model và test của người phụ trách. GitHub sử dụng bảng phân công trong [CODEOWNERS](.github/CODEOWNERS).

### Cây thư mục

```text
smart_parking/
├── client/
│   ├── main.py                     # Khởi động ứng dụng desktop
│   ├── composition.py              # Ghép màn hình theo vai trò và truyền SocketClient
│   ├── admin_window.py
│   └── manager_window.py
├── server/
│   ├── main.py                     # Khởi động TCP Server và đăng ký các route
│   └── config.py                   # Cấu hình mạng, PostgreSQL và đường dẫn lưu trữ
├── modules/
│   ├── core_network/               # Biên
│   │   ├── shared/                 # Giao thức, hằng số và hàm kiểm tra dùng chung
│   │   ├── client/network/         # SocketClient
│   │   ├── server/network/         # SocketServer và router
│   │   └── server/services/        # Gửi OTP và ghi log
│   ├── auth_infra_billing/         # Hậu
│   │   └── database/               # Kết nối DB, schema.sql và seed_data.sql
│   ├── monitoring_notify_stats/    # Minh
│   │   └── client/theme/           # Widget, bản đồ 3D và stylesheet dùng chung
│   ├── vehicle_slots/              # Long
│   └── gate_ai_ocr/                # Ny
│       └── client/ai/              # Camera và nhận diện biển số
├── tests/integration/              # Hợp đồng TCP và kiểm thử liên module
├── storage/                        # Ảnh tải lên, nhật ký và trạng thái lúc chạy
├── docs/                           # Kế hoạch theo thành viên và kết quả nghiệm thu
├── .github/CODEOWNERS
├── .env.example
└── requirements.txt
```

Cây trên ghi các phần riêng của từng module. **Cả năm module** đều có cấu trúc MVC chung dưới đây.

```text
modules/<tên_module>/
├── README.md
├── client/
│   ├── views/                      # V · Widget PySide6 hiển thị và nhận thao tác
│   └── controllers/                # C · Điều phối thao tác, yêu cầu TCP và phản hồi
├── server/
│   ├── controllers/                # C · Nhận action do router chuyển đến
│   └── models/                     # M · Quy tắc nghiệp vụ, dữ liệu và trạng thái
└── tests/                          # Kiểm thử của module
```

### Theo dõi một yêu cầu từ giao diện đến cơ sở dữ liệu

Ví dụ trong module của Long, cư dân nhập biển số rồi bấm **Tra cứu**.

| Bước | Điều xảy ra | Mã nguồn |
| --- | --- | --- |
| 1. View | Đọc từ khóa và phát tín hiệu `lookup_requested`. | [vehicle_lookup_view.py](modules/vehicle_slots/client/views/vehicle_lookup_view.py) |
| 2. Controller phía Client | Nhận tín hiệu, gửi action `vehicle.resident_lookup` qua kết nối TCP đang đăng nhập. | [vehicle_lookup.py](modules/vehicle_slots/client/controllers/vehicle_lookup.py) |
| 3. Router và Controller phía Server | Router kiểm tra quyền cư dân. Controller chuẩn hóa từ khóa rồi chuyển phiên đăng nhập và từ khóa cho Model. | [router.py](modules/core_network/server/network/router.py) · [Controller xe](modules/vehicle_slots/server/controllers/vehicle.py) |
| 4. Model và phản hồi | Model truy vấn xe thuộc cư dân trong phiên. Server trả kết quả theo `request_id` để Client cập nhật View. | [Model xe](modules/vehicle_slots/server/models/vehicle.py) |

Bản tin TCP gồm phần đầu 4 byte chỉ độ dài và phần nội dung JSON UTF-8. Ngoài cơ chế yêu cầu–phản hồi, Server có thể chủ động gửi sự kiện như cảnh báo khẩn hoặc thu hồi phiên qua cùng kết nối. [Giao thức TCP](modules/core_network/shared/protocol.py)

## Cài đặt trên Windows

Từ thư mục gốc của repository, mở PowerShell. Dự án đã được kiểm thử với Python 3.13 và PostgreSQL 18.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Trên máy Server, điền `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` và `DB_PASSWORD` trong `.env`. Để dùng chức năng quên mật khẩu qua email, cấu hình các biến `SMTP_*` trên Server. Để dùng nhận diện qua Gemini, cấu hình `GEMINI_API_KEY` trên máy chạy camera. Module OCR cũng có luồng nhận diện cục bộ. [Cấu hình mẫu](.env.example)

**Khởi tạo lần đầu cho database mới.** Với PostgreSQL cục bộ, user `postgres` và database tên `smart_parking`, chạy các lệnh sau trên máy Server có công cụ dòng lệnh PostgreSQL. Nếu database đã có dữ liệu của nhóm, dùng cấu hình trỏ tới database đó.

```powershell
createdb -U postgres smart_parking
psql -v ON_ERROR_STOP=1 -U postgres -d smart_parking -f modules/auth_infra_billing/database/schema.sql
psql -v ON_ERROR_STOP=1 -U postgres -d smart_parking -f modules/auth_infra_billing/database/seed_data.sql
```

Bộ dữ liệu demo tạo các tài khoản `quanly01`, `nhanvien01`, `cudan_a101`, `cudan_b202` và `admin01`, cùng mật khẩu mẫu `123456`. [Dữ liệu mẫu](modules/auth_infra_billing/database/seed_data.sql)

## Chạy Client và Server

| Terminal | Lệnh từ gốc repository | Cách kết nối |
| --- | --- | --- |
| Máy Server | `python -m server.main` | Khởi động trước. Cấu hình mẫu lắng nghe trên `0.0.0.0:5555`. |
| Máy Client | `python -m client.main` | Tại màn hình đăng nhập, chọn host và port của Server rồi kết nối. Chạy cùng máy dùng `127.0.0.1:5555`. |

Khi demo trên **hai máy cùng mạng LAN**, kích hoạt môi trường Python ở mỗi máy. Trên máy Server chạy `ipconfig` để xem IPv4 của card mạng đang dùng. Nhập **IPv4 của máy Server** vào ô host trên Client cùng với port đã cấu hình. Nếu Client không kết nối được, kiểm tra Server đang chạy và tường lửa máy Server cho phép kết nối TCP đến cổng đó từ mạng LAN.

Để trình bày tính chất mạng, mở hai Client, đăng nhập một tài khoản quản lý và một tài khoản nhân viên. Phát cảnh báo khẩn từ máy quản lý, quan sát máy nhân viên nhận thông báo rồi gửi xác nhận. Để nghiệm thu phần cổng, dùng webcam trên máy của nhân viên và kiểm tra ảnh biển số ở cả lượt vào lẫn lượt ra.

## Kiểm tra

Chạy bộ test của dự án, hoặc chọn riêng module đang trình bày.

```powershell
python -m pytest -q
python -m pytest -q modules/vehicle_slots/tests
```

Để chạy cả bài nghiệm thu sáu luồng qua TCP và PostgreSQL thật, sử dụng tài khoản PostgreSQL có quyền tạo database và bật tùy chọn sau. Bài test tạo database có tên riêng và thư mục lưu trữ tạm, rồi dọn database kiểm thử khi kết thúc.

```powershell
$env:SMART_PARKING_TEST_POSTGRES = "1"
python -m pytest -q
```

Bộ test gồm 33 trường hợp hồi quy và ba bài kiểm tra bổ sung cho Controller tra cứu, hợp đồng TCP và các luồng PostgreSQL. Bài PostgreSQL chạy khi bật tùy chọn trên. Phần webcam vật lý được nghiệm thu riêng trên máy demo. [Kết quả và danh sách kiểm thử](docs/mvc-verification.md)
