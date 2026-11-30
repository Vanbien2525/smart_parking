# MODULE 04: VEHICLE LIFECYCLE, APPROVAL & SLOT ALLOCATION

> **TRẠNG THÁI HIỆN TẠI:** `SCAFFOLD (PHASE 2 - SHARED FOUNDATION)`  
> *Đã khởi tạo bộ khung kiến trúc và hợp đồng Base Classes. Nghiệp vụ chi tiết đang chờ thành viên Nguyễn Thành Long triển khai trong Phase 3.*

---

## 1. THÔNG TIN PHỤ TRÁCH
- **Thành viên:** Nguyễn Thành Long
- **Tài khoản GitHub:** `[CHỜ XÁC NHẬN TỪ THÀNH VIÊN LONG]`
- **Nhánh Git triển khai:** `mvc/m04-long` (tách từ `mvc-refactor` sau khi Phase 2 được nghiệm thu)
- **Tài liệu đặc tả gốc:** [docs/plans/04_long_vehicle_slots.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/04_long_vehicle_slots.md)

---

## 2. PHẠM VI NGHIỆP VỤ (23 CHỨC NĂNG LÁ)
1. **Quản lý Phương tiện của Cư dân — Workflow 02 (`3.2.1 – 3.2.5`):**
   - `3.2.1` Đăng ký phương tiện mới + Upload ảnh Cà-vẹt Base64 qua Socket lưu vào `storage/uploads/cavet/`.
   - `3.2.2` Xem danh sách xe của cư dân, hạn mức ô tô căn hộ (`so_cho_oto_mac_dinh + so_cho_oto_mua_them`).
   - `3.2.3` Xem chi tiết xe và theo dõi tiến độ duyệt hồ sơ.
   - `3.2.4` Gửi yêu cầu chỉnh sửa thông tin xe (`loai_yeu_cau = 'chinh_sua_thong_tin'`).
   - `3.2.5` Gửi yêu cầu ngừng đăng ký xe (`loai_yeu_cau = 'ngung_dang_ky'`, kiểm tra an toàn xe không ở trong bãi).
2. **Duyệt Phương tiện & Phân bổ Chỗ đỗ — Workflow 05 (`1.4.1 – 1.4.4`):**
   - `1.4.1` Xem danh sách yêu cầu đăng ký xe chờ duyệt.
   - `1.4.2` Phê duyệt đăng ký xe:
     - Xe Ô tô: Mở `SlotPickerDialog` chọn ô đỗ trống, tự động xác định `cho_mac_dinh_xe_1` hoặc `cho_mua_them`, gán `phan_bo_cho_do`, chuyển `vi_tri_do.trang_thai_vi_tri = 'da_phan_cho'`.
     - Xe Máy: Chọn khu vực đỗ xe máy (`ma_khu_vuc_phan_cong`).
   - `1.4.3` Từ chối yêu cầu kèm lý do bắt buộc.
   - `1.4.4` Xem lịch sử duyệt phương tiện.
3. **Mua thêm chỗ đỗ Ô tô & Quản lý Duyệt / Thu hồi (`3.3.1 – 3.3.5 & 1.4.15 – 1.4.19`):**
   - `3.3.1` Cư dân gửi yêu cầu mua thêm chỗ đỗ ô tô thứ 2 trở đi.
   - `3.3.2 – 3.3.5` Xem trạng thái chờ duyệt, danh sách chỗ đã mua thêm, vị trí được cấp, lịch sử yêu cầu.
   - `1.4.15 – 1.4.18` Quản lý xem danh sách chờ duyệt, duyệt cấp ô đỗ ô tô trống (`can_ho.so_cho_oto_mua_them += 1`), từ chối, danh sách căn hộ đã mua thêm.
   - `1.4.19` Thu hồi chỗ đỗ đã cấp (Kiểm tra an toàn `vi_tri_do.trang_thai_vi_tri != 'dang_co_xe'`).
4. **Tra cứu & Định vị xe của Cư dân (`3.4.1 – 3.4.4`):**
   - Vehicle Status Cards hiển thị trạng thái Trong bãi / Ngoài bãi (`3.4.1`), vị trí cố định/khu vực (`3.4.2`), giờ vào/ra gần nhất (`3.4.3`), ảnh cà vẹt (`3.4.4`).
   - Nút **"Định vị trên Sơ đồ (2D/3D)"** làm nổi bật ô đỗ của xe trên bản đồ.

---

## 3. CẤU TRÚC MODULAR MVC MỤC TIÊU
- `models/`:
  - `vehicle_repository.py`: Bảng `phuong_tien`, `quan_ly_phuong_tien_ra_vao`.
  - `vehicle_request_repository.py`: Bảng `yeu_cau_dang_ky_xe`, `hinh_anh_cavet`.
  - `extra_slot_repository.py`: Bảng `yeu_cau_mua_them_cho`.
  - `slot_allocation_repository.py`: Bảng `phan_bo_cho_do`.
- `services/`:
  - `vehicle_service.py`: Workflow 02 (Đăng ký xe, upload ảnh cà vẹt Base64).
  - `vehicle_approval_service.py`: Workflow 05 (Duyệt xe, phân bổ ô cố định / khu vực).
  - `extra_slot_service.py`: Mua thêm chỗ đỗ ô tô, kiểm tra hạn mức.
  - `slot_revocation_service.py`: Thu hồi chỗ đỗ an toàn.
  - `vehicle_lookup_service.py`: Tra cứu thông tin xe & định vị chỗ đỗ.
- `controllers/`:
  - `vehicle_controller.py`: actions `vehicle.*`, `slot_request.*`, `allocation.*`.
- `client/`:
  - `controllers/`: `vehicle_client_controller.py`, `approval_client_controller.py`, `lookup_client_controller.py`.
  - `views/`: `vehicle_view.py`, `vehicle_approval_view.py`, `slot_picker_dialog.py`, `extra_slot_view.py`, `vehicle_lookup_view.py`.
- `tests/`:
  - `test_server_vehicle_flow.py` (Headless).
  - `test_client_vehicle_views.py` (PySide6 UI).
