# PHÂN CÔNG TRÁCH NHIỆM & CƠ CHẾ CỘNG TÁC GITHUB (MODULE OWNERSHIP)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. SO SÁNH GIỮA PHÂN CÔNG DỰ KIẾN VÀ ĐẶC TẢ THỰC TẾ

Dựa trên việc đọc và phân tích toàn bộ 5 tài liệu phân công tại thư mục `docs/plans/` (`01_leader_bien_core_network.md`, `02_hau_db_auth_infra.md`, `03_minh_ui_notify_stats.md`, `04_long_vehicle_slots.md`, `05_ny_gate_ai_ocr.md`), dưới đây là bảng đối chiếu chi tiết giữa **phân công dự kiến ban đầu** và **phạm vi thực tế đã được nhóm 5 sinh viên thống nhất**:

| Module | Thành viên | Phân công dự kiến | Phạm vi thực tế theo tài liệu chốt (`docs/plans/`) | Phân tích điểm khác biệt & Quyết định kiến trúc |
| :---: | :--- | :--- | :--- | :--- |
| **M01** | **Nguyễn Văn Biên** (Leader) | Core Network, Socket Server, Session Manager, Router, giao thức mạng. | • Core TCP Socket Server/Client, Length-Prefix Protocol.<br>• `SessionManager` trên RAM, PING/PONG Heartbeat.<br>• `Router` & RBAC 4 vai trò.<br>• `FileLogger` (4 loại file `.jsonl`) & `StateStore`.<br>• `OTPService` (SMTP/Resend).<br>• **Dashboard Quản lý (`1.1.1 – 1.1.4`)**.<br>• **Cụm Admin Read-Only (`4.2 – 4.8`)**. | **Khác biệt:** Leader Biên không chỉ làm hạ tầng mạng mà còn trực tiếp đảm nhận toàn bộ giao diện **Dashboard Quản lý (`1.1`)** và cụm **Admin Read-Only (`4.2 – 4.8`)**.<br>**Quyết định:** Giữ nguyên theo kế hoạch chốt tại file `01_leader_bien_core_network.md`. |
| **M02** | **Nguyễn Viết Hậu** | Database, Authentication, phân quyền, Infrastructure, Billing. | • CSDL PostgreSQL (`schema.sql` 18 bảng, `seed_data.sql`, `db.py` Pool).<br>• Đăng nhập, Đổi MK, OTP 4 bước, Hồ sơ cá nhân (`1.2, 2.1, 3.1, 4.1`).<br>• Quản lý Nhân sự Cư dân & Nhân viên (`1.3.1 – 1.3.10`).<br>• Quản lý Khu vực (`1.4.5 – 1.4.9`) & Vị trí đỗ (`1.4.10 – 1.4.14`).<br>• Cấu hình Bảng giá (`1.5.1 – 1.5.4`).<br>• Hóa đơn tháng, **Workflow 06 (QR ảo + Tiền mặt)** (`3.5.1 – 3.5.4`) & Thu phí (`1.7.1 – 1.7.4`). | **Khớp 100%:** Hậu phụ trách toàn bộ nền tảng dữ liệu, bảo mật tài khoản, quản lý hạ tầng ô đỗ và luồng thanh toán hóa đơn hàng tháng. |
| **M03** | **Trần Văn Minh** | UI, Notification, Statistics, Monitoring, Admin. | • Khung cửa sổ chính **`MainWindow`** (Sidebar 256px/72px, Topbar 56px, EmergencyBanner).<br>• **Workflow 01: Thông báo & Cảnh báo Khẩn cấp Push/ACK/Retry (`1.10, 2.7, 3.6`)**.<br>• **Giám sát bãi xe 2D Grid & 3D Sa bàn tương tác (`Parking3DSceneWidget`) (`1.6, 2.6`)**.<br>• Thống kê biểu đồ Matplotlib (`1.8.1 – 1.8.3`).<br>• Lịch sử vào/ra kèm ảnh đối chiếu (`1.9.1 – 1.9.3`). | **Khác biệt:** Minh **không** phụ trách nhóm Admin (`4.2 – 4.8`) như dự kiến sơ bộ ban đầu mà tập trung công sức vào **UI Shell dùng chung**, **Sa bàn 3D Projection**, **Workflow 01 Push Notification** và **Biểu đồ thống kê**.<br>**Quyết định:** Tuân thủ 100% tài liệu chốt `03_minh_ui_notify_stats.md`. |
| **M04** | **Nguyễn Thành Long** | Vehicle Registration, Vehicle Approval, Parking Slot Allocation. | • **Workflow 02: Quản lý Xe cư dân & Upload ảnh Cà-vẹt Base64 (`3.2.1 – 3.2.5`)**.<br>• **Workflow 05: Phê duyệt đăng ký xe & Gán ô cố định / Khu vực (`1.4.1 – 1.4.4`)**.<br>• Yêu cầu mua thêm chỗ đỗ ô tô của cư dân (`3.3.1 – 3.3.5`).<br>• Duyệt mua thêm & Thu hồi chỗ đỗ đã cấp (`1.4.15 – 1.4.19`).<br>• Tra cứu & Định vị xe của cư dân trên Mini-Map (`3.4.1 – 3.4.4`). | **Khớp 100%:** Long phụ trách toàn bộ vòng đời phương tiện cư dân, kiểm soát hạn mức ô tô căn hộ và nghiệp vụ phân bổ ô đỗ cố định. |
| **M05** | **Cao Trúc Ny** | Gate In/Out, Camera, AI OCR, nhận diện biển số. | • Pipeline Camera AI: `CameraWorker` (Live Webcam 30 FPS) + `PlateRecognizer` (Hybrid: Gemini Vision API + YOLO/OCR fallback).<br>• **Workflow 03: Kiểm soát Cổng Vào Ticketless (`2.2.1 – 2.2.3.2`)**.<br>• **Workflow 04: Kiểm soát Cổng Ra, Tính phí vãng lai & Đối chiếu ảnh (`2.3.1 – 2.3.3`)**.<br>• Quản lý Ca làm việc & Doanh thu ca trực (`2.4`).<br>• Tra cứu phương tiện tại chốt bảo vệ (`2.5.1 – 2.5.3`). | **Khớp 100%:** Ny phụ trách trạm kiểm soát barie cổng vào/ra, AI nhận diện biển số và doanh thu ca trực của nhân viên bãi xe. |

---

## 2. BẢNG PHÂN CÔNG THƯ MỤC VÀ QUYỀN SỞ HỮU MODULE (OWNERSHIP MATRIX)

Mỗi thành viên sở hữu trọn vẹn một thư mục module trong `modules/`, chịu trách nhiệm triển khai đầy đủ các lớp MVC tương ứng:

| Module | Thư mục sở hữu | Thành viên phụ trách | Nhánh Git cá nhân | Trách nhiệm chính trong mã nguồn |
| :---: | :--- | :--- | :--- | :--- |
| **M01** | `modules/m01_core_network/` | **Nguyễn Văn Biên** | `mvc/m01-bien` | Lõi TCP Server, Session RAM, Router RBAC, FileLogger, Dashboard Quản lý (`1.1`), Màn hình Admin (`4.2 – 4.8`). |
| **M02** | `modules/m02_auth_database_infra/` | **Nguyễn Viết Hậu** | `mvc/m02-hau` | 18 bảng PostgreSQL, Auth 4 vai trò, OTP Email 4 bước, Quản lý Nhân sự (`1.3`), Khu vực & Vị trí (`1.4.5-14`), Bảng giá (`1.5`), Hóa đơn & QR (`3.5, 1.7`). |
| **M03** | `modules/m03_ui_notify_statistics/` | **Trần Văn Minh** | `mvc/m03-minh` | MainWindow Shell 4 vai trò, Sa bàn 3D bãi xe (`Parking3DSceneWidget`), Giám sát 2D/3D (`1.6, 2.6`), Workflow 01 Phát thông báo khẩn cấp (`1.10, 2.7, 3.6`), Thống kê biểu đồ (`1.8, 1.9`). |
| **M04** | `modules/m04_vehicle_approval_slots/` | **Nguyễn Thành Long** | `mvc/m04-long` | Workflow 02 Đăng ký xe cư dân & Upload cà vẹt (`3.2`), Workflow 05 Duyệt xe & Gán chỗ (`1.4.1-4`), Mua thêm & Thu hồi chỗ (`3.3, 1.4.15-19`), Tra cứu định vị xe (`3.4`). |
| **M05** | `modules/m05_gate_ai_ocr/` | **Cao Trúc Ny** | `mvc/m05-ny` | Webcam Live 30 FPS, Hybrid AI nhận diện biển số Việt Nam, Workflow 03 Cổng Vào (`2.2`), Workflow 04 Cổng Ra & Phí vãng lai (`2.3`), Doanh thu ca trực (`2.4`), Tra cứu bảo vệ (`2.5`). |

---

## 3. CHIẾN LƯỢC CỘNG TÁC GITHUB VÀ QUY TẮC NHÁNH (GIT WORKFLOW)

### 3.1. Sơ đồ phân nhánh Git (Branching Strategy)

```mermaid
gitGraph
    commit id: "cloud-deployment (Base)"
    branch mvc-refactor
    checkout mvc-refactor
    commit id: "Phase 0 & 1 Docs"
    
    branch mvc/m01-bien
    checkout mvc/m01-bien
    commit id: "M01: Core Network MVC"
    
    branch mvc/m02-hau
    checkout mvc/m02-hau
    commit id: "M02: Auth & DB MVC"
    
    branch mvc/m03-minh
    checkout mvc/m03-minh
    commit id: "M03: UI & 3D MVC"
    
    branch mvc/m04-long
    checkout mvc/m04-long
    commit id: "M04: Vehicle & Slots MVC"
    
    branch mvc/m05-ny
    checkout mvc/m05-ny
    commit id: "M05: Gate & AI MVC"
    
    checkout mvc-refactor
    merge mvc/m01-bien id: "Merge M01 PR"
    merge mvc/m02-hau id: "Merge M02 PR"
    merge mvc/m03-minh id: "Merge M03 PR"
    merge mvc/m04-long id: "Merge M04 PR"
    merge mvc/m05-ny id: "Merge M05 PR"
    commit id: "Integration Tests OK"
```

1. **Nhánh cơ sở (`cloud-deployment`):** Chứa phiên bản Cloud đang hoạt động ổn định trên Render. **Tuyệt đối không push hoặc merge trực tiếp vào nhánh này.**
2. **Nhánh tích hợp (`mvc-refactor`):** Nhánh chính phục vụ việc tái cấu trúc Modular MVC của toàn bộ nhóm. Mọi Pull Request của các thành viên đều hướng vào nhánh này.
3. **5 Nhánh làm việc cá nhân:**
   - `mvc/m01-bien`
   - `mvc/m02-hau`
   - `mvc/m03-minh`
   - `mvc/m04-long`
   - `mvc/m05-ny`

### 3.2. Quy tắc đảm bảo tính chính danh đóng góp (Authenticity Rules)
- **Tài khoản thật:** Mỗi sinh viên bắt buộc cấu hình Git Client trên máy tính cá nhân bằng tài khoản GitHub thật của mình:
  ```bash
  git config user.name "Họ và Tên Sinh Viên"
  git config user.email "email_sinh_vien@domain.com"
  ```
- **Không giả mạo commit:** Nghiêm cấm sử dụng cờ `--author` để mạo danh người khác hoặc commit thay cho thành viên khác.
- **Không auto-push / force-push:** Không sử dụng `git push --force` làm mất lịch sử commit của đồng đội.
- **Quyền hạn commit:** Mỗi thành viên chỉ commit vào thư mục module mình sở hữu (`modules/m0X_.../`). Nếu cần sửa file dùng chung (`shared/` hoặc `server/core/`), phải thảo luận với Leader Biên trước khi tạo PR.

---

## 4. DỰ THẢO FILE BẢO VỆ MÃ NGUỒN (`.github/CODEOWNERS`)

File `.github/CODEOWNERS` dùng để cấu hình tự động gán Reviewer khi tạo Pull Request trên GitHub.

> [!NOTE]
> - Tài khoản GitHub của Leader Biên đã được xác nhận chính thức là `@Vanbien2525`.
> - Tài khoản GitHub của Thành viên Minh được xác định là `@VanMinh11033` — cần thành viên xác nhận quyền sở hữu tài khoản trước khi đưa vào CODEOWNERS chính thức.
> - Các tài khoản của Hậu, Long, Ny chưa được xác nhận.
> - Tuân thủ quy định: Không ghi các chuỗi placeholder không hợp lệ vào file `.github/CODEOWNERS` đang hoạt động trên GitHub.

```text
# ==============================================================================
# CODEOWNERS — HỆ THỐNG SMART PARKING CHUNG CƯ ĐÀO TIÊN
# Phân định quyền sở hữu module phục vụ đánh giá đóng góp cá nhân của giảng viên
# (Chỉ sử dụng tài khoản GitHub đã được xác nhận quyền sở hữu chính thức)
# ==============================================================================

# Thành phần dùng chung toàn dự án (Leader quản lý)
*                                           @Vanbien2525

# Tầng Hợp đồng mạng & Cấu hình dùng chung
/shared/                                    @Vanbien2525
/server/core/                               @Vanbien2525
/server/config.py                           @Vanbien2525
/server/gateway.py                          @Vanbien2525
/server/main.py                             @Vanbien2525
/client/main.py                             @Vanbien2525
/client/network/                            @Vanbien2525

# ------------------------------------------------------------------------------
# 5 THƯ MỤC MODULE CHUYÊN BIỆT THEO PHÂN CÔNG THÀNH VIÊN
# ------------------------------------------------------------------------------

# Module 01: Core Network, Session, Logs, Dashboard & Admin (Nguyễn Văn Biên)
/modules/m01_core_network/                  @Vanbien2525

# Module 02: Database, Auth, HR, Infrastructure, Pricing & Billing (Nguyễn Viết Hậu)
# Bổ sung tài khoản của Hậu sau khi xác nhận:
/modules/m02_auth_database_infra/           @Vanbien2525

# Module 03: UI Shell, Notifications, 3D Monitoring & Statistics (Trần Văn Minh)
# Sẽ cập nhật @VanMinh11033 sau khi thành viên Minh xác nhận quyền sở hữu:
/modules/m03_ui_notify_statistics/          @Vanbien2525

# Module 04: Vehicle Lifecycle, Approval & Slot Allocation (Nguyễn Thành Long)
# Bổ sung tài khoản của Long sau khi xác nhận:
/modules/m04_vehicle_approval_slots/        @Vanbien2525

# Module 05: Gate In/Out, Camera Live Webcam & AI OCR (Cao Trúc Ny)
# Bổ sung tài khoản của Ny sau khi xác nhận:
/modules/m05_gate_ai_ocr/                   @Vanbien2525

# Tài liệu kiến trúc MVC & Kiểm toán
/docs/mvc/                                  @Vanbien2525
```

---

## 5. QUY TRÌNH PULL REQUEST VÀ KIỂM TRA ĐÓNG GÓP CHO GIẢNG VIÊN

### 5.1. Các bước thực hiện của từng sinh viên
1. **Checkout nhánh làm việc cá nhân:**
   ```bash
   git checkout mvc-refactor
   git pull origin mvc-refactor
   git checkout -b mvc/m0X-ten_sinh_vien
   ```
2. **Triển khai code trong thư mục module:** Sinh viên chỉ chỉnh sửa và tạo file trong `modules/m0X_.../`.
3. **Chạy kiểm thử cục bộ:** Chạy bài test của module mình trong `modules/m0X_.../tests/`.
4. **Tạo Commit chuẩn convention:**
   ```bash
   git commit -m "feat(m0X): triển khai lớp Model/View/Controller cho nghiệp vụ ..."
   ```
5. **Đẩy lên GitHub và tạo Pull Request:** Push lên `origin mvc/m0X-ten_sinh_vien`, tạo PR vào nhánh `mvc-refactor`.

### 5.2. Hướng dẫn dành cho Giảng viên kiểm tra đóng góp
Giảng viên có thể kiểm tra trực tiếp đóng góp độc lập của 5 thành viên thông qua 3 cách trên GitHub:
1. **Kiểm tra cây thư mục `modules/`:** Mỗi thành viên có một thư mục riêng biệt (`m01` đến `m05`) chứa toàn bộ code Model, View, Controller, Service và file `README.md` tự mô tả.
2. **Kiểm tra đồ thị đóng góp (Insights -> Contributors):** Xem số lượng commit, số dòng code thêm mới (`additions`) và thời gian đóng góp của từng tài khoản sinh viên.
3. **Kiểm tra lịch sử Pull Request:** Mỗi module được tích hợp thông qua một Pull Request riêng biệt kèm biên bản kiểm thử tự động đạt yêu cầu.
