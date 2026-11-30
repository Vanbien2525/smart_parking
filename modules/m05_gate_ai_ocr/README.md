# MODULE 05: GATE IN/OUT, CAMERA LIVE WEBCAM, AI OCR & SHIFT REVENUE

> **TRẠNG THÁI HIỆN TẠI:** `SCAFFOLD (PHASE 2 - SHARED FOUNDATION)`  
> *Đã khởi tạo bộ khung kiến trúc và hợp đồng Base Classes. Nghiệp vụ chi tiết đang chờ thành viên Cao Trúc Ny triển khai trong Phase 3.*

---

## 1. THÔNG TIN PHỤ TRÁCH
- **Thành viên:** Cao Trúc Ny
- **Tài khoản GitHub:** `[CHỜ XÁC NHẬN TỪ THÀNH VIÊN NY]`
- **Nhánh Git triển khai:** `mvc/m05-ny` (tách từ `mvc-refactor` sau khi Phase 2 được nghiệm thu)
- **Tài liệu đặc tả gốc:** [docs/plans/05_ny_gate_ai_ocr.md](file:///c:/Users/LENOVO/Downloads/smart-parking-team-cloud/docs/plans/05_ny_gate_ai_ocr.md)

---

## 2. PHẠM VI NGHIỆP VỤ (11 CHỨC NĂNG LÁ + AI PIPELINE)
1. **Pipeline Xử lý Hình ảnh & AI OCR (`client/ai/`):**
   - `CameraWorker`: Đọc Live Webcam 30 FPS qua `cv2.VideoCapture(0)`, chạy trên `QThread` riêng không làm đơ giao diện.
   - `PlateRecognizer`: Kiến trúc 2 tầng Hybrid thông minh:
     - Tầng 1: `Gemini Flash Vision API` (nhận diện ~99% biển số xe VN trong 0.8s, trả về JSON `{bien_so, loai_xe, confidence, bbox}`).
     - Tầng 2: Fallback local `YOLO + EasyOCR` offline khi mất mạng hoặc không có API key.
2. **Workflow 03: Kiểm soát Cổng Vào Ticketless (`2.2.1 – 2.2.3.2`):**
   - Chụp ảnh Live Webcam & nhận diện biển số (`2.2.1`), tra cứu thông tin (`2.2.2`).
   - Kiểm tra Anti-Passback (chặn xe đang ở trong bãi vào trùng lặp).
   - Nhánh `2.2.3.1` (Xe Cư dân): Hiển thị chủ xe, căn hộ, vị trí cố định/khu vực $\rightarrow$ bấm 1 nút mở barie.
   - Nhánh `2.2.3.2` (Xe Vãng lai): Tự động điền sẵn 1 ô đỗ trống (ô tô) hoặc khu vực còn chỗ (xe máy) $\rightarrow$ lưu phiên RAM + `active_vang_lai.json` $\rightarrow$ mở barie.
3. **Workflow 04: Kiểm soát Cổng Ra & Thu phí Vãng lai (`2.3.1 – 2.3.3`):**
   - Chụp ảnh Live Webcam & đối chiếu trực quan 2 ảnh cạnh nhau: [Ảnh lúc VÀO] vs [Ảnh lúc RA].
   - Xe Cư dân: Đã đóng phí tháng $\rightarrow$ Miễn phí lượt (0 VNĐ) $\rightarrow$ mở barie ra (`2.3.3`).
   - Xe Vãng lai: Tự động tính thời gian lưu bãi và tính phí theo `bang_gia` (giờ/lượt), chọn Tiền mặt hoặc Quét QR $\rightarrow$ xác nhận thu tiền, ghi `giao_dich_thanh_toan`, xóa khỏi `active_vang_lai.json`, giải phóng ô đỗ $\rightarrow$ mở barie.
4. **Quản lý Ca làm việc & Doanh thu theo ca (`2.4`):**
   - Tự động mở ca (`Ca Sáng` / `Ca Chiều` / `Ca Đêm`).
   - Hiển thị KPI: Tổng doanh thu ca, tiền mặt, chuyển khoản QR, số lượt xe.
   - Bảng chi tiết từng giao dịch trong ca và nút **"Chốt ca & Kết thúc ca trực"**.
5. **Tra cứu Phương tiện tại chốt bảo vệ (`2.5.1 – 2.5.3`):**
   - Tìm kiếm xe theo biển số (`2.5.1`), xem trạng thái Trong/Ngoài bãi & vị trí (`2.5.2`), xem lịch sử vào/ra gần đây kèm ảnh chụp thực tế tại cổng (`2.5.3`).

---

## 3. CẤU TRÚC MODULAR MVC MỤC TIÊU
- `models/`:
  - `gate_repository.py`: Bảng `quan_ly_phuong_tien_ra_vao`, `vi_tri_do`, `khu_vuc_do`.
  - `shift_repository.py`: Bảng `ca_lam_viec`, `giao_dich_thanh_toan`.
  - `visitor_session_repository.py`: Phiên vãng lai RAM & file `active_vang_lai.json`.
- `services/`:
  - `gate_in_service.py`: Workflow 03 (Kiểm tra xe, Anti-Passback, mở cổng cư dân vs vãng lai).
  - `gate_out_service.py`: Workflow 04 (Đối chiếu ảnh, tính phí vãng lai, xác nhận xe ra).
  - `shift_service.py`: Mở ca, chốt ca, tính tổng doanh thu theo phương thức.
  - `staff_lookup_service.py`: Tra cứu xe cho nhân viên bảo vệ.
- `controllers/`:
  - `gate_controller.py`: actions `gate.*`, `shift.*`.
- `client/`:
  - `ai/`: `camera_worker.py` (OpenCV), `plate_recognizer.py` (Gemini Vision + YOLO).
  - `controllers/`: `gate_in_controller.py`, `gate_out_controller.py`, `shift_controller.py`, `staff_lookup_controller.py`.
  - `views/`: `gate_in_view.py`, `gate_out_view.py`, `shift_revenue_view.py`, `staff_lookup_view.py`.
- `tests/`:
  - `test_server_gate_flow.py` (Headless).
  - `test_client_gate_camera.py` (PySide6 & OpenCV).
