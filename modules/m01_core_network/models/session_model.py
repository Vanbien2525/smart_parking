"""Tầng Model & DTO cho Phiên Kết nối TCP/WSS trên RAM (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Quy tắc:
- Tái sử dụng ClientSession chuẩn từ server.core.session_manager, không nhân bản lớp rỗng.
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional

from server.core.session_manager import ClientSession


@dataclass(frozen=True)
class SessionQueryFilter:
    """Tiêu chí lọc danh sách phiên kết nối phục vụ Admin 4.3.1."""

    vai_tro: str = ""
    ten_dang_nhap: str = ""
    authenticated_only: bool = False

    @classmethod
    def from_payload(cls, payload: Optional[Dict[str, Any]]) -> "SessionQueryFilter":
        data = payload or {}
        return cls(
            vai_tro=str(data.get("vai_tro") or "").strip(),
            ten_dang_nhap=str(data.get("ten_dang_nhap") or "").strip(),
            authenticated_only=bool(data.get("authenticated_only", False)),
        )


def session_to_public_dict(session: ClientSession) -> Dict[str, Any]:
    """Chuyển đổi ClientSession sang dict công khai an toàn cho tầng Service/Controller."""
    return session.to_public_dict()


__all__ = [
    "ClientSession",
    "SessionQueryFilter",
    "session_to_public_dict",
]
