# QUY TRÌNH CỘNG TÁC GITHUB VÀ HƯỚNG DẪN 5 THÀNH VIÊN (TEAM GITHUB WORKFLOW)
## DỰ ÁN: SMART PARKING CHUNG CƯ ĐÀO TIÊN (LẬP TRÌNH MẠNG)

---

## 1. NGUYÊN TẮC CỘNG TÁC VÀ BẢO ĐẢM TÍNH CHÍNH DANH

Để phục vụ yêu cầu kiểm tra tài khoản, thư mục, module và đánh giá mức độ đóng góp độc lập của từng sinh viên từ phía Giảng viên chấm đồ án:
1. **Mỗi thành viên làm việc trên tài khoản GitHub thật của mình.** Tuyệt đối không commit thay, không sử dụng cờ `--author` giả mạo người khác.
2. **Mỗi thành viên sở hữu 1 nhánh làm việc riêng biệt:** Tách từ nhánh `mvc-refactor` sau khi Phase 2 được nghiệm thu.
3. **Mỗi thành viên chỉ làm việc trong thư mục module của mình (`modules/m0X_.../`).** Không sửa đổi chéo vào thư mục module của thành viên khác.
4. **Không can thiệp vào các nhánh sản xuất:** Tuyệt đối không push hoặc merge vào `main` hoặc `cloud-deployment`.

---

## 2. DANH SÁCH NHÁNH VÀ TÀI KHOẢN THÀNH VIÊN

| Module | Thành viên phụ trách | Nhánh làm việc cá nhân | Tài khoản GitHub | Trạng thái xác nhận |
| :---: | :--- | :--- | :--- | :---: |
| **M01** | **Nguyễn Văn Biên** (Leader) | `mvc/m01-bien` | `@Vanbien2525` | **ĐÃ XÁC NHẬN** |
| **M02** | **Nguyễn Viết Hậu** | `mvc/m02-hau` | `[Cần xác nhận]` | Chờ thành viên cung cấp |
| **M03** | **Trần Văn Minh** | `mvc/m03-minh` | `@VanMinh11033` | **Cần xác nhận quyền sở hữu trước khi thêm CODEOWNERS** |
| **M04** | **Nguyễn Thành Long** | `mvc/m04-long` | `[Cần xác nhận]` | Chờ thành viên cung cấp |
| **M05** | **Cao Trúc Ny** | `mvc/m05-ny` | `[Cần xác nhận]` | Chờ thành viên cung cấp |

> [!IMPORTANT]
> **Quy tắc file CODEOWNERS:** Không ghi placeholder không hợp lệ vào file `.github/CODEOWNERS` đang hoạt động trên GitHub (vì GitHub sẽ báo lỗi cú pháp). Chỉ thêm username chính thức vào CODEOWNERS sau khi sinh viên đã xác nhận tài khoản hoạt động bình thường.

---

## 3. HƯỚNG DẪN CHI TIẾT DÀNH CHO 5 THÀNH VIÊN

### Bước 1: Cấu hình danh tính Git trên máy tính cá nhân
Mỗi sinh viên mở terminal (PowerShell / Git Bash) trên máy của mình và chạy lệnh cấu hình đúng tên và email sinh viên đã đăng ký trên GitHub:
```bash
# Thay thế đúng họ tên và email tài khoản GitHub của bạn
git config --global user.name "Nguyen Van A"
git config --global user.email "nguyenvana@gmail.com"

# Kiểm tra lại cấu hình
git config user.name
git config user.email
```

### Bước 2: Lấy mã nguồn mới nhất và tạo nhánh làm việc
Sau khi Phase 2 được nghiệm thu trên nhánh `mvc-refactor`:
```bash
# 1. Chuyển sang nhánh mvc-refactor và kéo cập nhật mới nhất
git checkout mvc-refactor
git pull origin mvc-refactor

# 2. Tạo nhánh làm việc cá nhân theo đúng tên phân công (ví dụ: Thành viên Biên)
git checkout -b mvc/m01-bien

# Đối với Hậu: git checkout -b mvc/m02-hau
# Đối với Minh: git checkout -b mvc/m03-minh
# Đối với Long: git checkout -b mvc/m04-long
# Đối với Ny:   git checkout -b mvc/m05-ny
```

### Bước 3: Triển khai mã nguồn trong module của mình
- Toàn bộ code Model, View, Controller, Service được viết bên trong thư mục `modules/m0X_.../`.
- Tham khảo file `README.md` trong module của mình để nắm rõ danh sách function và actions cần cài đặt.
- Tận dụng các lớp cơ sở trong `shared/base.py`:
  - Kế thừa `BaseRepository` cho các file truy vấn SQL trong `models/`.
  - Kế thừa `BaseService` cho các file nghiệp vụ trong `services/`.
  - Kế thừa `BaseController` cho các file điều phối trong `controllers/`.
  - Kế thừa `BaseClientController` cho các controller phía client.

### Bước 4: Chạy kiểm thử cục bộ trước khi commit
```powershell
# Chạy bộ test riêng của module mình (Headless)
pytest modules/m0X_ten_module/tests/ -v

# Chạy kiểm tra cú pháp toàn bộ module
python -m compileall modules/m0X_ten_module -q
```
Chỉ khi tất cả các bài test đạt **100% PASSED**, sinh viên mới thực hiện commit.

### Bước 5: Commit và Push lên GitHub
Quy chuẩn đặt thông điệp commit (Conventional Commits):
```bash
# Thêm file đã làm vào staging
git add modules/m0X_ten_module/

# Commit với thông điệp rõ ràng
git commit -m "feat(m0X): triển khai Model và Service cho nghiệp vụ [Tên chức năng]"

# Push nhánh cá nhân lên remote GitHub
git push -u origin mvc/m0X-ten_thanh_vien
```

### Bước 6: Mở Pull Request vào nhánh `mvc-refactor`
1. Truy cập giao diện GitHub: `https://github.com/Vanbien2525/smart_parking`.
2. Bấm **"Compare & pull request"**.
3. **Base branch:** chọn `mvc-refactor` (TUYỆT ĐỐI KHÔNG CHỌN `main` hoặc `cloud-deployment`).
4. **Compare branch:** chọn nhánh của bạn (ví dụ: `mvc/m02-hau`).
5. Tiêu đề PR: `[M0X] Triển khai Modular MVC cho Module ...`.
6. Leader Biên duyệt PR và merge vào `mvc-refactor`.

---

## 4. HƯỚNG DẪN DÀNH CHO GIẢNG VIÊN ĐÁNH GIÁ ĐÓNG GÓP

Giảng viên có thể kiểm tra trực tiếp và khách quan mức độ hoàn thành của từng sinh viên theo 3 tiêu chí:

### 4.1. Đánh giá qua Cấu trúc Thư mục Module (`modules/`)
- Mở thư mục `modules/m01_core_network/` đến `m05_gate_ai_ocr/`.
- Mỗi thư mục chứa đầy đủ mã nguồn Model, View, Controller, Service độc lập và file `README.md` tự mô tả của từng sinh viên.

### 4.2. Đánh giá qua Đồ thị Đóng góp (Insights -> Contributors)
- Giảng viên truy cập tab **Insights -> Contributors** trên repository.
- Hệ thống hiển thị biểu đồ commit, số dòng code đóng góp (additions/deletions) gắn liền với tài khoản GitHub cá nhân của từng thành viên.

### 4.3. Đánh giá qua Danh sách Pull Requests
- Giảng viên xem tab **Pull requests -> Closed**.
- Từng sinh viên có PR riêng biệt tương ứng với module mình đảm nhận, kèm theo lịch sử trao đổi, review code và kết quả chạy test tự động.
