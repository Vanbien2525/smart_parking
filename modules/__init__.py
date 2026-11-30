"""Gói Module Nghiệp vụ Phân tán (Modular MVC Architecture).

Bao gồm 5 module nghiệp vụ tương ứng 5 thành viên:
- m01_core_network: Nguyễn Văn Biên (Leader)
- m02_auth_database_infra: Nguyễn Viết Hậu
- m03_ui_notify_statistics: Trần Văn Minh
- m04_vehicle_approval_slots: Nguyễn Thành Long
- m05_gate_ai_ocr: Cao Trúc Ny

LƯU Ý BẢO VỆ MÔI TRƯỜNG CLOUD (RENDER):
Package này TUYỆT ĐỐI KHÔNG eager-import các thành phần Client UI (PySide6) hoặc AI OpenCV
để tránh gây lỗi ModuleNotFoundError khi chạy trên Cloud Server Headless.
"""

__all__ = [
    "m01_core_network",
    "m02_auth_database_infra",
    "m03_ui_notify_statistics",
    "m04_vehicle_approval_slots",
    "m05_gate_ai_ocr",
]
