"""Quản lý phiên kết nối TCP Socket trên RAM và Server Push."""

import socket
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from modules.core_network.shared.constants import ConnectionStatus, Roles
from modules.core_network.shared.protocol import PushEvents, encode_frame, make_push


@dataclass
class ClientSession:
    """Thông tin một phiên kết nối TCP Client trên RAM Server."""

    session_id: str
    sock: socket.socket
    ip_address: str
    port: int
    send_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    ma_tai_khoan: Optional[int] = None
    ten_dang_nhap: Optional[str] = None
    vai_tro: Optional[str] = None
    ho_ten: Optional[str] = None
    ma_cu_dan: Optional[int] = None
    ma_nhan_vien: Optional[int] = None
    ma_can_ho: Optional[str] = None
    connected_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    connected_at_mono: float = field(default_factory=time.monotonic, init=False)
    last_heartbeat: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    last_heartbeat_mono: float = field(default_factory=time.monotonic)
    trang_thai_ket_noi: str = ConnectionStatus.ONLINE.value
    ma_lich_ca: Optional[int] = None

    def send_message(self, message: Dict[str, Any]) -> bool:
        """Gửi gói tin thread-safe qua socket của phiên; trả về False nếu lỗi đường truyền."""
        return self.send_encoded_frame(encode_frame(message))

    def send_encoded_frame(self, frame: bytes) -> bool:
        with self.send_lock:
            try:
                self.sock.sendall(frame)
                return True
            except OSError:
                return False

    def close_socket(self) -> None:
        """Đóng socket an toàn không ném ngoại lệ."""
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def to_public_dict(self) -> Dict[str, Any]:
        """Xuất thông tin phiên an toàn phục vụ Admin (4.3.1, 4.3.2)."""
        now_mono = time.monotonic()
        return {
            "session_id": self.session_id,
            "ip_address": self.ip_address,
            "port": self.port,
            "endpoint": f"{self.ip_address}:{self.port}",
            "ma_tai_khoan": self.ma_tai_khoan,
            "ten_dang_nhap": self.ten_dang_nhap or "(Chưa đăng nhập)",
            "vai_tro": self.vai_tro or "anonymous",
            "ho_ten": self.ho_ten or "",
            "ma_cu_dan": self.ma_cu_dan,
            "ma_nhan_vien": self.ma_nhan_vien,
            "ma_can_ho": self.ma_can_ho,
            "connected_at": self.connected_at,
            "duration_seconds": max(0, int(now_mono - self.connected_at_mono)),
            "last_heartbeat": self.last_heartbeat,
            "idle_seconds": max(0, int(now_mono - self.last_heartbeat_mono)),
            "trang_thai_ket_noi": self.trang_thai_ket_noi,
        }


class SessionManager:
    """Quản lý tập trung các phiên TCP đang mở và gửi Server Push."""

    def __init__(self) -> None:
        self._sessions: Dict[str, ClientSession] = {}
        self._lock = threading.RLock()

    def register_connection(self, sock: socket.socket, addr: Tuple[str, int]) -> ClientSession:
        """Đăng ký một kết nối TCP mới vào RAM."""
        session = ClientSession(
            session_id=str(uuid.uuid4()),
            sock=sock,
            ip_address=addr[0],
            port=int(addr[1]),
        )
        with self._lock:
            self._sessions[session.session_id] = session
        return session

    def bind_authenticated_user(
        self, session_id: str, account_dict: Dict[str, Any]
    ) -> Optional[ClientSession]:
        """Gắn thông tin tài khoản đã xác thực vào phiên kết nối hiện tại."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.ma_tai_khoan = account_dict.get("ma_tai_khoan")
            session.ten_dang_nhap = account_dict.get("ten_dang_nhap")
            session.vai_tro = account_dict.get("vai_tro")
            session.ho_ten = account_dict.get("ho_ten")
            session.ma_cu_dan = account_dict.get("ma_cu_dan")
            session.ma_nhan_vien = account_dict.get("ma_nhan_vien")
            session.ma_can_ho = account_dict.get("ma_can_ho")
            session.ma_lich_ca = account_dict.get("ma_lich_ca")
            session.last_heartbeat = datetime.now().isoformat(timespec="seconds")
            session.last_heartbeat_mono = time.monotonic()
            session.trang_thai_ket_noi = ConnectionStatus.ONLINE.value
            return session

    def clear_authenticated_user(self, session_id: str) -> Optional[ClientSession]:
        """Gỡ thông tin người dùng trước khi kết thúc phiên đăng xuất."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            session.ma_tai_khoan = None
            session.ten_dang_nhap = None
            session.vai_tro = None
            session.ho_ten = None
            session.ma_cu_dan = None
            session.ma_nhan_vien = None
            session.ma_can_ho = None
            session.ma_lich_ca = None
            return session

    def update_account_name(self, account_id: int, name: str) -> None:
        with self._lock:
            for session in self._sessions.values():
                if session.ma_tai_khoan == account_id:
                    session.ho_ten = name

    def touch(self, session_id: str) -> None:
        """Cập nhật thời điểm Client hoạt động gần nhất."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is not None:
                session.last_heartbeat = datetime.now().isoformat(timespec="seconds")
                session.last_heartbeat_mono = time.monotonic()

    def unregister_connection(self, session_id: str) -> Optional[ClientSession]:
        """Xóa phiên khỏi RAM khi Client ngắt kết nối."""
        with self._lock:
            return self._sessions.pop(session_id, None)

    def get_session(self, session_id: str) -> Optional[ClientSession]:
        with self._lock:
            return self._sessions.get(session_id)

    def session_details(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            session = self._sessions.get(session_id)
            return session.to_public_dict() if session is not None else None

    def list_sessions(
        self,
        vai_tro: Optional[str] = None,
        ten_dang_nhap: Optional[str] = None,
        authenticated_only: bool = False,
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách phiên kết nối đang mở trên RAM (phục vụ Admin 4.3.1)."""
        results: List[Dict[str, Any]] = []
        role_filter = (vai_tro or "").strip()
        user_filter = (ten_dang_nhap or "").strip().lower()

        with self._lock:
            for sess in self._sessions.values():
                if authenticated_only and sess.ma_tai_khoan is None:
                    continue
                if role_filter and (sess.vai_tro or "") != role_filter:
                    continue
                if user_filter and user_filter not in (sess.ten_dang_nhap or "").lower():
                    continue
                results.append(sess.to_public_dict())

        results.sort(key=lambda item: item["connected_at"], reverse=True)
        return results

    def revoke_user_sessions(
        self,
        ma_tai_khoan: int,
        reason: str = "Tài khoản đã bị khóa hoặc thay đổi mật khẩu.",
    ) -> int:
        """Đẩy gói SESSION_REVOKED và đóng mọi phiên đang mở của tài khoản."""
        with self._lock:
            targets = [
                sess for sess in self._sessions.values()
                if sess.ma_tai_khoan == ma_tai_khoan
            ]

        push_msg = make_push(
            PushEvents.SESSION_REVOKED,
            {"ma_tai_khoan": ma_tai_khoan, "reason": reason},
        )
        revoked_count = 0
        for sess in targets:
            sess.send_message(push_msg)
            sess.close_socket()
            self.unregister_connection(sess.session_id)
            revoked_count += 1
        return revoked_count

    def push_to_users(
        self,
        account_ids: Iterable[int],
        event: str,
        data: Optional[Dict[str, Any]] = None,
        *,
        exclude_session_id: Optional[str] = None,
    ) -> Dict[str, List[int]]:
        """Đẩy sự kiện PUSH tới danh sách ma_tai_khoan và báo cáo kết quả gửi."""
        target_ids = list(dict.fromkeys(int(uid) for uid in account_ids if uid is not None))
        with self._lock:
            sessions_by_user: Dict[int, List[ClientSession]] = {}
            for sess in self._sessions.values():
                if sess.ma_tai_khoan is not None and sess.session_id != exclude_session_id:
                    sessions_by_user.setdefault(int(sess.ma_tai_khoan), []).append(sess)

        push_msg = make_push(event, data)
        gui_thanh_cong: List[int] = []
        gui_that_bai: List[int] = []

        for uid in target_ids:
            user_sessions = sessions_by_user.get(uid, [])
            if not user_sessions:
                gui_that_bai.append(uid)
                continue
            delivered = False
            for sess in user_sessions:
                if sess.send_message(push_msg):
                    delivered = True
            if delivered:
                gui_thanh_cong.append(uid)
            else:
                gui_that_bai.append(uid)

        return {"gui_thanh_cong": gui_thanh_cong, "gui_that_bai": gui_that_bai}

    def push_to_roles(
        self,
        roles: Iterable[str],
        event: str,
        data: Optional[Dict[str, Any]] = None,
        *,
        exclude_account: Optional[int] = None,
        exclude_session_id: Optional[str] = None,
    ) -> Dict[str, List[int]]:
        """Đẩy sự kiện PUSH tới tất cả phiên đang online thuộc các vai trò chỉ định."""
        role_set = {str(r).strip() for r in roles if r}
        send_all = "tat_ca" in role_set or not role_set

        with self._lock:
            target_account_ids = [
                int(sess.ma_tai_khoan)
                for sess in self._sessions.values()
                if sess.ma_tai_khoan is not None and sess.ma_tai_khoan != exclude_account
                and sess.session_id != exclude_session_id
                and (send_all or sess.vai_tro in role_set)
            ]
        return self.push_to_users(target_account_ids, event, data, exclude_session_id=exclude_session_id)

    def push_to_residents(self, event: str, data: Dict[str, Any], *, apartment=None, resident=None,
                          exclude_resident=None) -> None:
        """Đẩy cập nhật riêng đến cư dân liên quan."""
        if apartment is None and resident is None:
            return
        with self._lock:
            account_ids = [
                sess.ma_tai_khoan for sess in self._sessions.values()
                if sess.ma_tai_khoan is not None and sess.vai_tro == Roles.CU_DAN.value
                and (exclude_resident is None or sess.ma_cu_dan != exclude_resident)
                and ((apartment is not None and sess.ma_can_ho == apartment)
                     or (resident is not None and sess.ma_cu_dan == resident))
            ]
        self.push_to_users(account_ids, event, data)

    def close_all_connections(self) -> None:
        """Xóa các phiên và đóng socket khi Server dừng."""
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for sess in sessions:
            sess.close_socket()
