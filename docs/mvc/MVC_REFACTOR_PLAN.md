# KẾ HOẠCH TRIỂN KHAI VÀ DI CHUYỂN TOÀN DIỆN (MVC REFACTOR PLAN)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. NGUYÊN TẮC VÀ LỘ TRÌNH TỔNG THỂ

Quá trình tái cấu trúc sang Modular MVC được thực hiện theo lộ trình 5 giai đoạn nghiêm ngặt, đảm bảo nguyên tắc: **Không làm gián đoạn hệ thống hiện tại, không gây lỗi cú pháp hoặc import, bảo toàn 100% giao thức Client–Server và khả năng triển khai Render Cloud.**

```mermaid
flowchart LR
    P0["PHASE 0:<br>Kiểm toán & Đánh giá Rủi ro"] --> P1["PHASE 1:<br>Thiết kế Kiến trúc & Lập bản đồ"]
    P1 --> P2["PHASE 2:<br>Chuẩn hóa Nền tảng Dùng chung"]
    P2 --> P3["PHASE 3:<br>Tái cấu trúc lần lượt M01 -> M05"]
    P3 --> P4["PHASE 4:<br>Kiểm thử Tích hợp & Cloud"]
    P4 --> P5["PHASE 5:<br>Tài liệu hóa & Giảng viên Review"]
```

---

## 2. CHI TIẾT CÁC BƯỚC TRIỂN KHAI TỪ PHASE 2 ĐẾN PHASE 5

### PHASE 2 — SHARED FOUNDATION & INTERFACE STANDARDIZATION
*(Thực hiện sau khi người dùng phê duyệt Phase 0 và Phase 1)*

1. **Chuẩn hóa Base Classes:**
   - Tạo các lớp cơ sở (Base Classes) dùng chung cho tầng Model và Service tại `shared/base/` (nếu cần) hoặc quy chuẩn trực tiếp trong từng module:
     - `BaseRepository`: Đóng gói các hàm tiện ích thao tác với `server.db` và quản lý transaction an toàn.
     - `BaseService`: Quản lý logging, validation và bắt ngoại lệ nghiệp vụ (`BusinessError`).
     - `BaseController`: Đăng ký action vào Router và kiểm tra quyền RBAC tự động.
2. **Khởi tạo bộ khung thư mục `modules/`:**
   - Tạo sẵn 5 thư mục module rỗng (`m01` đến `m05`) kèm các subfolder `models/`, `services/`, `controllers/`, `client/`, `tests/`.
   - Tạo file `__init__.py` cho từng package với cơ chế headless-safe (chỉ export các thành phần server khi chạy trên môi trường không có GUI).

---

### PHASE 3 — MODULE REFACTORING (TRIỂN KHAI LẦN LƯỢT M01 ĐẾN M05)

Mỗi module được tái cấu trúc độc lập, kèm kiểm thử hồi quy tức thời trước khi chuyển sang module tiếp theo:

#### Bước 3.1: Tái cấu trúc Module M01 — Core Network, Dashboard & Admin (Biên)
1. Tạo `modules/m01_core_network/models/`:
   - `session_model.py`: Chuyển định nghĩa `ClientSession` và quản lý state RAM.
   - `audit_log_repository.py`: Bóc tách logic đọc/lọc 4 file log `.jsonl` từ `monitor_admin_handler.py`.
   - `admin_query_repository.py`: Bóc tách các câu lệnh SQL tra cứu tài khoản, nhân viên, cư dân cho Admin.
2. Tạo `modules/m01_core_network/services/`:
   - `dashboard_summary_service.py`: Gom logic tính toán 4 chỉ số KPI Dashboard Quản lý (`1.1.1 – 1.1.4`).
   - `audit_service.py`: Logic phân trang, tìm kiếm nhật ký kiểm toán.
3. Tạo `modules/m01_core_network/controllers/`:
   - `monitor_admin_controller.py`: Đăng ký `manager.dashboard_summary`, `admin.list_accounts`, `admin.list_sessions`, v.v.
4. Chuyển Client Views và xây dựng Client Controllers:
   - `dashboard_view.py`, `admin_views.py`, `admin_window.py`.
5. Tạo Facade Adapter tại `server/handlers/monitor_admin_handler.py` và `client/ui/manager/dashboard_view.py`.
6. Chạy regression test M01: Xác minh Dashboard và Admin hoạt động 100%.

#### Bước 3.2: Tái cấu trúc Module M02 — Database, Auth, HR, Infra, Pricing & Billing (Hậu)
1. Tạo `modules/m02_auth_database_infra/models/`:
   - `account_repository.py`: Truy vấn bảng `tai_khoan`, hàm hash và verify bcrypt.
   - `resident_repository.py`: Truy vấn bảng `cu_dan`, tự động tách và upsert `can_ho`.
   - `staff_repository.py`: Truy vấn bảng `nhan_vien`.
   - `zone_repository.py` & `slot_repository.py`: Truy vấn bảng `khu_vuc`, `vi_tri_do` kèm điều kiện chặn ngừng sử dụng khi có xe đỗ.
   - `pricing_repository.py`: Truy vấn bảng `bang_gia`.
   - `billing_repository.py`: Truy vấn bảng `hoa_don_thang`, `giao_dich_thanh_toan`.
2. Tạo `modules/m02_auth_database_infra/services/`:
   - `auth_service.py`: Xác thực đăng nhập, đổi mật khẩu, kiểm tra trạng thái khóa.
   - `hr_service.py`: Nghiệp vụ nhân sự 10 chức năng (`1.3`).
   - `infra_service.py` & `pricing_service.py`: Nghiệp vụ hạ tầng và bảng giá (`1.4.5-14, 1.5`).
   - `billing_service.py`: Workflow 06 (Tính tiền hóa đơn tháng, sinh payload QR ảo, thanh toán tiền mặt).
3. Tạo `modules/m02_auth_database_infra/controllers/`:
   - `auth_controller.py`, `hr_controller.py`, `infra_controller.py`, `pricing_controller.py`, `billing_controller.py`.
4. Di chuyển Client Views và tạo Client Controllers tương ứng.
5. Tạo Facade Adapter tại `auth_handler.py`, `infra_handler.py`, `billing_handler.py`.
6. Chạy regression test M02: Xác minh 4 vai trò đăng nhập, tạo cư dân, cấu hình bảng giá và thanh toán QR.

#### Bước 3.3: Tái cấu trúc Module M03 — UI Shell, Notifications, 3D Monitoring & Stats (Minh)
1. Tạo `modules/m03_ui_notify_statistics/models/`:
   - `notification_repository.py`: Thao tác bảng `thong_bao`, `nguoi_nhan_thong_bao`.
   - `monitor_repository.py` & `statistics_repository.py`: Thao tác bảng `bao_cao_luot_va_thu_phi`, tổng hợp ô đỗ.
2. Tạo `modules/m03_ui_notify_statistics/services/`:
   - `notification_service.py`: Workflow 01 (Soạn nháp, phát thông báo Push real-time, Retry tăng `so_lan_gui_lai`, ACK `da_tiep_nhan`, đánh dấu `da_doc`).
   - `monitor_service.py` & `statistics_service.py`: Chuẩn bị dữ liệu cho sơ đồ bãi xe và biểu đồ thống kê Matplotlib.
3. Tạo `modules/m03_ui_notify_statistics/controllers/`:
   - `notify_controller.py` & `monitor_stats_controller.py`.
4. Di chuyển Client Views:
   - `main_window.py` (Shell chính), `parking_3d_widget.py` (Sa bàn 3D), `stats_history_view.py`.
5. Tạo Facade Adapter tại `notify_handler.py` và `client/ui/main_window.py`.
6. Chạy regression test M03: Xác minh Push Notification, ACK, Sa bàn 3D xoay/zoom/click và biểu đồ thống kê.

#### Bước 3.4: Tái cấu trúc Module M04 — Vehicle Lifecycle, Approval & Slots (Long)
1. Tạo `modules/m04_vehicle_approval_slots/models/`:
   - `vehicle_repository.py`: Thao tác bảng `phuong_tien`, `quan_ly_phuong_tien_ra_vao`.
   - `vehicle_request_repository.py`: Thao tác bảng `yeu_cau_dang_ky_xe`, `hinh_anh_cavet`.
   - `extra_slot_repository.py`: Thao tác bảng `yeu_cau_mua_them_cho`.
   - `slot_allocation_repository.py`: Thao tác bảng `phan_bo_cho_do`.
2. Tạo `modules/m04_vehicle_approval_slots/services/`:
   - `vehicle_service.py`: Workflow 02 (Đăng ký xe mới, lưu file cà vẹt Base64, sửa thông tin, yêu cầu ngừng xe).
   - `vehicle_approval_service.py`: Workflow 05 (Quản lý duyệt xe, kiểm tra hạn mức căn hộ, gán ô cố định ô tô/khu vực xe máy).
   - `extra_slot_service.py` & `slot_revocation_service.py`: Mua thêm chỗ đỗ và thu hồi chỗ đỗ an toàn.
   - `vehicle_lookup_service.py`: Tra cứu thông tin xe cư dân và định vị trên Mini-Map.
3. Tạo `modules/m04_vehicle_approval_slots/controllers/`:
   - `vehicle_controller.py`.
4. Di chuyển Client Views: `vehicle_view.py`, `vehicle_approval_view.py`, `slot_picker_dialog.py`, `extra_slot_view.py`, `vehicle_lookup_view.py`.
5. Tạo Facade Adapter tại `server/handlers/vehicle_handler.py`.
6. Chạy regression test M04: Xác minh toàn bộ 23 chức năng lá của Long.

#### Bước 3.5: Tái cấu trúc Module M05 — Gate In/Out, Camera & AI OCR (Ny)
1. Tạo `modules/m05_gate_ai_ocr/models/`:
   - `gate_repository.py`: Cập nhật trạng thái `quan_ly_phuong_tien_ra_vao`, `vi_tri_do`, `khu_vuc_do`.
   - `shift_repository.py`: Thao tác bảng `ca_lam_viec`, `giao_dich_thanh_toan`.
   - `visitor_session_repository.py`: Quản lý phiên xe vãng lai trong RAM và file `active_vang_lai.json`.
2. Tạo `modules/m05_gate_ai_ocr/services/`:
   - `gate_in_service.py`: Workflow 03 (Vào cổng Ticketless, Anti-Passback, tự động phân nhánh Cư dân vs Vãng lai).
   - `gate_out_service.py`: Workflow 04 (Ra cổng, đối chiếu ảnh vào/ra, tính phí vãng lai theo đơn vị tính giờ/lượt).
   - `shift_service.py`: Quản lý ca trực, tính tổng doanh thu ca (tiền mặt / QR).
   - `staff_lookup_service.py`: Tra cứu xe tại chốt bảo vệ.
3. Tạo `modules/m05_gate_ai_ocr/controllers/`:
   - `gate_controller.py`.
4. Di chuyển AI Pipeline và Client Views:
   - `camera_worker.py` (Live Webcam 30 FPS), `plate_recognizer.py` (Hybrid AI).
   - `gate_in_view.py`, `gate_out_view.py`, `shift_revenue_view.py`, `staff_lookup_view.py`.
5. Tạo Facade Adapter tại `server/handlers/gate_handler.py`.
6. Chạy regression test M05: Xác minh OCR chuẩn hóa biển số, Workflow 03, Workflow 04 và doanh thu ca trực.

---

### PHASE 4 — INTEGRATION TESTING & CLOUD VALIDATION

1. **Kiểm thử Multi-Client:** Chạy đồng thời 2 Client giả lập kết nối qua TCP Socket và WebSocket.
2. **Kiểm thử RBAC toàn diện:** Kiểm tra tính nghiêm ngặt của Router khi tài khoản Admin thử thực hiện mutation, hoặc tài khoản Cư dân thử gọi lệnh Quản lý.
3. **Kiểm thử tương thích Render Cloud:**
   - Chạy thử lệnh build môi trường tương tự Render:
     `pip install -r requirements-server.txt`
   - Khởi chạy gateway:
     `uvicorn server.gateway:app --host 0.0.0.0 --port 8000`
   - Xác minh trang chủ HTML (`/`), `/health`, `/ready` và kết nối WebSocket `/ws` hoạt động hoàn hảo, không có lỗi thiếu thư viện GUI.

---

### PHASE 5 — DOCUMENTATION & GITHUB REVIEW

1. **Hoàn thiện 5 file `README.md` tại từng module:**
   - Tên thành viên phụ trách và tài khoản GitHub sau khi xác nhận.
   - Bảng phân rã chi tiết Model, View, Controller, Service.
   - Danh sách Request Actions / Response Data / Database Tables.
   - Hướng dẫn chạy test độc lập cho từng module.
2. **Cập nhật `.github/CODEOWNERS` chính thức.**
3. **Soạn hướng dẫn kiểm tra mã nguồn dành cho Giảng viên chấm thi.**

---

## 3. KẾ HOẠCH ROLLBACK VÀ XỬ LÝ SỰ CỐ (DISASTER RECOVERY PLAN)

Nếu xảy ra sự cố nghiêm trọng trong quá trình tái cấu trúc, áp dụng quy trình rollback theo từng cấp độ:

### Cấp độ 1: Rollback một module cụ thể (Module-level Rollback)
Nếu một module (ví dụ M04) phát sinh lỗi logic hoặc circular import:
1. Giữ nguyên nhánh cá nhân `mvc/m04-long` để debug.
2. Tại nhánh `mvc-refactor`, khôi phục Facade adapter trỏ lại file handler cũ (`server/handlers/vehicle_handler.py`).
3. Các module khác (M01, M02, M03, M05) vẫn hoạt động bình thường nhờ tính độc lập của kiến trúc.

### Cấp độ 2: Rollback toàn bộ nhánh `mvc-refactor` về trạng thái ban đầu
Nếu xảy ra xung đột không thể khắc phục:
```bash
# 1. Chuyển về nhánh mvc-refactor
git checkout mvc-refactor

# 2. Khôi phục về commit gốc của cloud-deployment
git reset --hard origin/cloud-deployment

# 3. Giữ lại tài liệu docs/mvc/ bằng cách checkout lại thư mục docs
git checkout HEAD -- docs/
```

### Cấp độ 3: Bảo vệ tuyệt đối Cơ sở dữ liệu và Cloud Server
- **Không có rủi ro về CSDL:** Do kế hoạch tái cấu trúc MVC tuân thủ nguyên tắc bất biến là **giữ nguyên 100% schema 18 bảng**, không thêm bảng phụ, không chạy migration DDL nên CSDL Neon hoàn toàn không bị ảnh hưởng.
- **Không có rủi ro với Render:** Nhánh `cloud-deployment` đang cấp mã nguồn cho Render không bị chỉnh sửa, đảm bảo dịch vụ Cloud luôn online 24/7 trong suốt quá trình nhóm làm việc.
