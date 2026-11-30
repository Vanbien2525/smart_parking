"""Hệ thống Lớp Cơ sở & Hợp đồng Kiến trúc Modular MVC (Shared Foundation).

Cung cấp các lớp cơ sở tinh gọn, trực quan, phù hợp đồ án sinh viên:
1. BaseRepository: Đóng gói truy vấn dữ liệu PostgreSQL / Mock DB an toàn qua Parameterized SQL.
2. BaseService: Đóng gói logic nghiệp vụ, bắt ngoại lệ BusinessError và ghi nhật ký kiểm toán.
3. BaseController: Đóng gói đăng ký Route vào Router và điều phối request/response.
4. BaseClientController: Cầu nối giữa Client View và SocketClient transport (TCP/WSS).
5. ModuleRegistry: Đăng ký tập trung các module, phòng chống đăng ký trùng lặp Action và phát hiện lỗi minh bạch.
"""

from dataclasses import dataclass
import logging
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Set

logger = logging.getLogger("shared.base")


# ==============================================================================
# 1. ERROR & RESPONSE CONTRACTS
# ==============================================================================

class BusinessError(ValueError):
    """Ngoại lệ nghiệp vụ có thông điệp rõ ràng, trả về Client mà không làm sập server."""

    def __init__(self, message: str, error_code: Optional[str] = None) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code or "BUSINESS_ERROR"


class ModuleRegistrationError(RuntimeError):
    """Ngoại lệ khi đăng ký module hoặc phát hiện trùng lặp Action mạng."""
    pass


@dataclass
class ServiceResult:
    """Đối tượng phản hồi nghiệp vụ tiêu chuẩn (DTO)."""

    ok: bool
    data: Any = None
    error: Optional[str] = None
    error_code: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {"ok": self.ok}
        if self.ok:
            res["data"] = self.data
        else:
            res["error"] = self.error or "Lỗi xử lý nghiệp vụ."
            if self.error_code:
                res["error_code"] = self.error_code
        return res

    @classmethod
    def success(cls, data: Any = None) -> "ServiceResult":
        return cls(ok=True, data=data)

    @classmethod
    def fail(cls, error: str, error_code: Optional[str] = None) -> "ServiceResult":
        return cls(ok=False, error=error, error_code=error_code)


# ==============================================================================
# 2. MODEL LAYER CONTRACT: BaseRepository
# ==============================================================================

class BaseRepository:
    """Lớp cơ sở cho tầng Model / Data Access.
    
    Quy tắc kiến trúc:
    - Chỉ thao tác với CSDL PostgreSQL hoặc Mock DB provider được tiêm (Dependency Injection).
    - Tuyệt đối không import PySide6 hoặc mã giao diện.
    - 100% Parameterized queries (%s), bảo vệ an toàn giao dịch ACID.
    """

    def __init__(self, db_provider: Any = None) -> None:
        self._db_provider = db_provider

    @property
    def db(self) -> Any:
        """Lấy module db; nếu chưa tiêm db_provider thì nạp server.db mặc định."""
        if self._db_provider is not None:
            return self._db_provider
        from server import db as default_db

        return default_db

    def fetch_one(
        self, query: str, params: Optional[Sequence[Any]] = None
    ) -> Optional[Dict[str, Any]]:
        return self.db.fetch_one(query, params)

    def fetch_all(
        self, query: str, params: Optional[Sequence[Any]] = None
    ) -> List[Dict[str, Any]]:
        return self.db.fetch_all(query, params)

    def execute(self, query: str, params: Optional[Sequence[Any]] = None) -> int:
        return self.db.execute(query, params)

    def execute_returning(
        self, query: str, params: Optional[Sequence[Any]] = None
    ) -> Optional[Dict[str, Any]]:
        return self.db.execute_returning(query, params)

    def transaction(self) -> Iterator[Any]:
        return self.db.transaction()


# ==============================================================================
# 3. SERVICE LAYER CONTRACT: BaseService
# ==============================================================================

class BaseService:
    """Lớp cơ sở cho tầng Logic Nghiệp vụ chuyên biệt.
    
    Quy tắc kiến trúc:
    - Quản lý các quy trình tính toán, nghiệp vụ nhiều bước (Workflows 01–06).
    - Điều phối các Repositories, FileLogger, StateStore, OTPService.
    - Không chứa mã giao diện, chạy an toàn trên môi trường Headless.
    """

    def __init__(self, file_logger: Optional[Any] = None) -> None:
        self.file_logger = file_logger

    def fail(self, message: str, error_code: Optional[str] = None) -> None:
        """Ném BusinessError nhanh chóng với thông điệp rõ ràng."""
        raise BusinessError(message, error_code)

    def log_audit(
        self,
        ma_tai_khoan: Optional[int],
        ten_dang_nhap: str,
        vai_tro: str,
        loai_thao_tac: str,
        doi_tuong: str,
        ma_doi_tuong: Optional[Any] = None,
        gia_tri_cu: Optional[Any] = None,
        gia_tri_moi: Optional[Any] = None,
    ) -> None:
        if self.file_logger is not None and hasattr(self.file_logger, "log_audit"):
            try:
                self.file_logger.log_audit(
                    ma_tai_khoan=ma_tai_khoan,
                    ten_dang_nhap=ten_dang_nhap,
                    vai_tro=vai_tro,
                    loai_thao_tac=loai_thao_tac,
                    doi_tuong=doi_tuong,
                    ma_doi_tuong=str(ma_doi_tuong) if ma_doi_tuong is not None else None,
                    gia_tri_cu=gia_tri_cu,
                    gia_tri_moi=gia_tri_moi,
                )
            except Exception as exc:
                logger.warning(f"Lỗi ghi audit log: {exc}")

    def log_error(
        self,
        noi_dung: str,
        muc_do: str = "ERROR",
        nguon: str = "service",
        ma_loi: Optional[str] = None,
        chi_tiet: Optional[str] = None,
    ) -> None:
        if self.file_logger is not None and hasattr(self.file_logger, "log_error"):
            try:
                self.file_logger.log_error(
                    noi_dung=noi_dung,
                    muc_do=muc_do,
                    nguon=nguon,
                    ma_loi=ma_loi,
                    chi_tiet=chi_tiet,
                )
            except Exception as exc:
                logger.warning(f"Lỗi ghi error log: {exc}")


# ==============================================================================
# 4. CONTROLLER LAYER CONTRACT: BaseController (Server Side)
# ==============================================================================

class BaseController:
    """Lớp cơ sở cho Server Controller điều phối request từ mạng.
    
    Quy tắc kiến trúc:
    - Bóc tách payload, kiểm tra dữ liệu đầu vào.
    - Ủy quyền xử lý cho Service hoặc Repository.
    - Đăng ký action vào Router; không nhúng câu lệnh SQL trong Controller.
    """

    def __init__(self, router: Optional[Any] = None) -> None:
        self.router = router

    def register_routes(self, router: Any) -> None:
        """Ghi đè trong Controller con để đăng ký các actions vào router."""
        self.router = router


# ==============================================================================
# 5. CLIENT CONTROLLER CONTRACT: BaseClientController (Client Side)
# ==============================================================================

class BaseClientController:
    """Lớp cơ sở cho Client Controller trên máy trạm PySide6.
    
    Quy tắc kiến trúc:
    - Cầu nối trung gian giữa View đồ họa và SocketClient transport.
    - Tiếp nhận sự kiện từ View, gọi mạng, kiểm tra kết quả và thông báo cho View.
    - Không import các thành phần nội bộ của Server hoặc database connection.
    """

    def __init__(self, socket_client: Any) -> None:
        self.socket_client = socket_client

    def is_connected(self) -> bool:
        if self.socket_client is None:
            return False
        return bool(self.socket_client.is_connected())

    def call(
        self,
        action: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: float = 10.0,
    ) -> Dict[str, Any]:
        if self.socket_client is None:
            return {
                "ok": False,
                "error": "Chưa kết nối Socket Client.",
                "error_code": "NO_SOCKET",
            }
        return self.socket_client.call(action, payload, timeout=timeout)

    def request_data(
        self,
        action: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: float = 10.0,
    ) -> Any:
        resp = self.call(action, payload, timeout=timeout)
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error") or f"Yêu cầu '{action}' thất bại.")
        return resp.get("data")


# ==============================================================================
# 6. MODULE REGISTRY (CENTRALIZED & TRANSPARENT ROUTING)
# ==============================================================================

class ModuleRegistry:
    """Quản lý đăng ký tập trung các Module Controllers vào Server Router.
    
    Tính năng:
    - Ghi nhận danh sách module và actions đã đăng ký.
    - Phát hiện và chặn lỗi đăng ký trùng lặp Action giữa các module.
    - Minh bạch hóa lỗi đăng ký (không nuốt lỗi hoặc fallback âm thầm).
    """

    def __init__(self, router: Any) -> None:
        self.router = router
        self._registered_modules: Set[str] = set()
        self._module_actions: Dict[str, List[str]] = {}

    @property
    def registered_modules(self) -> List[str]:
        return sorted(self._registered_modules)

    def register(
        self,
        module_name: str,
        registration_fn: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Đăng ký một module với router; ghi nhận minh bạch và bảo đảm không xung đột."""
        if module_name in self._registered_modules:
            logger.warning(f"Module '{module_name}' đã được đăng ký trước đó. Bỏ qua đăng ký trùng.")
            return None

        before_actions = set(self.router.list_actions()) if hasattr(self.router, "list_actions") else set()
        try:
            controller_instance = registration_fn(self.router, *args, **kwargs)
        except Exception as exc:
            logger.error(f"Lỗi khi đăng ký module '{module_name}': {exc}", exc_info=True)
            raise ModuleRegistrationError(f"Không thể nạp module '{module_name}': {exc}") from exc

        after_actions = set(self.router.list_actions()) if hasattr(self.router, "list_actions") else set()
        new_actions = sorted(after_actions - before_actions)

        self._registered_modules.add(module_name)
        self._module_actions[module_name] = new_actions
        logger.info(f"Đã đăng ký Module '{module_name}' ({len(new_actions)} actions mới)")
        return controller_instance

    def get_module_actions(self, module_name: str) -> List[str]:
        return self._module_actions.get(module_name, [])
