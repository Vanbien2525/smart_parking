# Camera, nhận diện biển số và cổng vào/ra

**Phụ trách** · Ny ([@kanh09](https://github.com/kanh09))

Quản lý webcam/OCR, lượt gửi xe, kiểm tra vào trùng, thu phí vãng lai, doanh thu ca trực và tra cứu của nhân viên.

## Luồng MVC

Nhân viên kiểm tra biển số ở cổng vào. [View](client/views/gate_in_view.py) → [Controller phía Client](client/controllers/gate_in.py) → TCP → [Controller phía Server](server/controllers/gate.py) → [Model](server/models/gate.py).

Controller phía Client dùng TCP để gửi yêu cầu. Router xác thực quyền trước khi chuyển yêu cầu đến Controller phía Server. Phản hồi được ghép với yêu cầu theo `request_id`.

## Kiểm thử

Từ gốc repository chạy `python -m pytest -q modules/gate_ai_ocr/tests`. [Kiểm thử tích hợp](../../tests/integration/) kiểm tra hợp đồng TCP và các luồng giữa nhiều module.
