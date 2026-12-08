import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
import bcrypt
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.otp_service import OTPService
from modules.core_network.server.network.router import BusinessError
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.shared.constants import AccountStatus, AuthResults, Roles
from modules.core_network.shared.validators import validate_cccd, validate_email, validate_phone


def _resolve_db(db_provider: Any = None) -> Any:
    """Lấy module/provider DB mặc định nếu chưa truyền vào."""
    if db_provider is not None:
        return db_provider
    from modules.auth_infra_billing.database import db as default_db

    return default_db

def hash_password(raw_password: str) -> str:
    """Băm mật khẩu bằng bcrypt."""
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")

def verify_password(raw_password: str, hashed_password: str) -> bool:
    """Kiểm tra mật khẩu thô khớp với chuỗi bcrypt hash."""
    if not raw_password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(raw_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False

def validate_new_password(new_password: str, confirm_password: str) -> str:
    """Kiểm tra độ mạnh cơ bản và xác nhận mật khẩu mới."""
    if not new_password or len(new_password) < 6:
        raise BusinessError("Mật khẩu mới phải có ít nhất 6 ký tự.")
    if len(new_password) > 100:
        raise BusinessError("Mật khẩu mới không được vượt quá 100 ký tự.")
    if new_password != confirm_password:
        raise BusinessError("Mật khẩu xác nhận không khớp.")
    return new_password

def parse_apartment_code(
    ma_can_ho: str,
    toa_nha: Optional[str] = None,
    so_tang: Optional[Any] = None,
) -> Tuple[str, str, int]:
    """Chuẩn hóa mã căn hộ và tự động tách (ma_can_ho, toa_nha, so_tang)."""
    code = (ma_can_ho or "").strip().upper()
    if not code or len(code) > 20:
        raise BusinessError("Mã căn hộ không hợp lệ (1–20 ký tự).")

    parsed_tower = (toa_nha or "").strip().upper()
    parsed_floor: Optional[int] = None
    if so_tang not in (None, ""):
        try:
            parsed_floor = int(so_tang)
        except (TypeError, ValueError) as exc:
            raise BusinessError("Số tầng phải là số nguyên hợp lệ.") from exc

    m = re.match(r"^([A-Z]+)(\d{1,3})(?:[-_]\d+)?$", code)
    if m:
        if not parsed_tower:
            parsed_tower = m.group(1)
        if parsed_floor is None:
            raw_digits = m.group(2)
            # Nếu dạng A101 (3 chữ số không dấu gạch) -> tầng 1; A12-05 -> tầng 12
            if "-" not in code and "_" not in code and len(raw_digits) >= 3:
                parsed_floor = int(raw_digits[:-2])
            else:
                parsed_floor = int(raw_digits)

    if not parsed_tower:
        alpha = re.match(r"^([A-Z]+)", code)
        parsed_tower = alpha.group(1) if alpha else "A"
    if parsed_floor is None or parsed_floor < 0:
        parsed_floor = 1

    return code, parsed_tower, parsed_floor

class AuthHRModel:

    def __init__(
        self,
        session_manager: SessionManager,
        file_logger: FileLogger,
        otp_service: Optional[OTPService] = None,
        db_provider: Any = None,
        *,
        staff_shift_starter: Optional[Callable[[Any, int, datetime], Optional[Dict[str, Any]]]] = None,
    ) -> None:
        self.session_manager = session_manager
        self.file_logger = file_logger
        self.otp_service = otp_service
        self._db_provider = db_provider
        self._staff_shift_starter = staff_shift_starter

    def _db(self) -> Any:
        return _resolve_db(self._db_provider)

    @staticmethod
    def _build_public_user(row: Dict[str, Any]) -> Dict[str, Any]:
        """Chuẩn hóa thông tin tài khoản trả về Client (tuyệt đối ẩn mat_khau_bam)."""
        vai_tro = str(row.get("vai_tro") or "")
        ho_ten = row.get("cd_ho_ten") or row.get("nv_ho_ten") or row.get("ten_dang_nhap")
        identity = {
            "ma_tai_khoan": row.get("ma_tai_khoan"),
            "ten_dang_nhap": row.get("ten_dang_nhap"),
            "vai_tro": vai_tro,
            "trang_thai": row.get("trang_thai"),
            "ly_do_khoa": row.get("ly_do_khoa"),
            "ho_ten": ho_ten,
            "ma_cu_dan": row.get("ma_cu_dan"),
            "ma_can_ho": row.get("ma_can_ho"),
            "ma_nhan_vien": row.get("ma_nhan_vien"),
            "ma_nhan_vien_code": row.get("ma_nhan_vien_code"),
            "chuc_vu": row.get("chuc_vu"),
            "email": row.get("cd_email") or row.get("nv_email") or "",
            "so_dien_thoai": row.get("cd_sdt") or row.get("nv_sdt") or "",
            "so_cccd": row.get("cd_cccd") or row.get("nv_cccd") or "",
            **({"anh_dai_dien": row.get("anh_dai_dien")} if vai_tro == Roles.CU_DAN.value else {}),
            "dia_chi": row.get("dia_chi") or "",
        }
        if vai_tro in (Roles.NHAN_VIEN.value, Roles.QUAN_LY.value):
            identity["anh_dai_dien"] = row.get("nv_anh_dai_dien")
            identity["dia_chi"] = row.get("nv_dia_chi") or ""
        return identity

    def login(self, session, ten_dang_nhap, mat_khau) -> Dict[str, Any]:
        """Xác thực tài khoản 4 vai trò, kiểm tra trạng thái khóa và bind vào SessionManager."""
        if not ten_dang_nhap or not mat_khau:
            self.file_logger.log_auth(
                ten_dang_nhap=ten_dang_nhap,
                ket_qua=AuthResults.THAT_BAI,
                ip_address=session.ip_address,
                ly_do="Thiếu tên đăng nhập hoặc mật khẩu",
            )
            raise BusinessError("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.")

        db = self._db()
        row = db.fetch_one(
            """
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.mat_khau_bam,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   cd.ma_cu_dan,
                   cd.ma_can_ho,
                   cd.ho_ten AS cd_ho_ten,
                   cd.so_cccd AS cd_cccd,
                   cd.so_dien_thoai AS cd_sdt,
                   cd.email AS cd_email,
                   cd.dia_chi, cd.anh_dai_dien,
                   nv.ma_nhan_vien,
                   nv.ma_nhan_vien_code,
                   nv.ho_ten AS nv_ho_ten,
                   nv.so_cccd AS nv_cccd,
                   nv.so_dien_thoai AS nv_sdt,
                   nv.email AS nv_email,
                   nv.anh_dai_dien AS nv_anh_dai_dien,
                   nv.dia_chi AS nv_dia_chi,
                   nv.chuc_vu,
                   ch.so_cho_oto_mac_dinh,
                   ch.so_cho_oto_mua_them,
                   CASE WHEN tk.vai_tro IN ('nhan_vien', 'cu_dan') THEN (
                       SELECT COUNT(*)
                       FROM nguoi_nhan_thong_bao nn
                       WHERE nn.ma_tai_khoan_nhan = tk.ma_tai_khoan
                           AND nn.da_doc = FALSE
                   ) ELSE 0 END AS unread_notifications
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN can_ho ch ON ch.ma_can_ho = cd.ma_can_ho
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE tk.ten_dang_nhap = %s
            """,
            (ten_dang_nhap,),
        )
        if not row:
            self.file_logger.log_auth(
                ten_dang_nhap=ten_dang_nhap,
                ket_qua=AuthResults.THAT_BAI,
                ip_address=session.ip_address,
                ly_do="Tài khoản không tồn tại",
            )
            raise BusinessError("Tên đăng nhập hoặc mật khẩu không chính xác.")

        if not verify_password(mat_khau, str(row.get("mat_khau_bam") or "")):
            self.file_logger.log_auth(
                ten_dang_nhap=ten_dang_nhap,
                ket_qua=AuthResults.THAT_BAI,
                ma_tai_khoan=row.get("ma_tai_khoan"),
                vai_tro=row.get("vai_tro"),
                ip_address=session.ip_address,
                ly_do="Sai mật khẩu",
            )
            raise BusinessError("Tên đăng nhập hoặc mật khẩu không chính xác.")

        if row.get("trang_thai") != AccountStatus.HOAT_DONG.value:
            reason = str(row.get("ly_do_khoa") or "Tài khoản đang tạm khóa")
            self.file_logger.log_auth(
                ten_dang_nhap=ten_dang_nhap,
                ket_qua=AuthResults.BI_KHOA,
                ma_tai_khoan=row.get("ma_tai_khoan"),
                vai_tro=row.get("vai_tro"),
                ip_address=session.ip_address,
                ly_do=reason,
            )
            raise BusinessError(f"Tài khoản đang bị tạm khóa: {reason}")

        shift = None
        if row.get("vai_tro") == Roles.NHAN_VIEN.value:
            from modules.auth_infra_billing.database.staff_schedule import start_shift, work_now

            staff_id = row.get("ma_nhan_vien")
            begin = self._staff_shift_starter or start_shift
            shift = begin(db, staff_id, work_now()) if staff_id is not None else None
            if not shift or shift.get("trang_thai_ca") == "da_dong":
                reason = "Ca đã chốt. Vui lòng đăng nhập vào ca tiếp theo." if shift else (
                    "Tài khoản nhân viên chỉ được đăng nhập trong ca đã xếp."
                )
                self.file_logger.log_auth(
                    ten_dang_nhap=ten_dang_nhap,
                    ket_qua=AuthResults.THAT_BAI,
                    ma_tai_khoan=row.get("ma_tai_khoan"),
                    vai_tro=row.get("vai_tro"),
                    ip_address=session.ip_address,
                    ly_do=reason,
                )
                raise BusinessError(reason)

        user_info = self._build_public_user(row)
        if user_info["ma_can_ho"]:
            user_info["so_cho_oto_mac_dinh"] = row.get("so_cho_oto_mac_dinh")
            user_info["so_cho_oto_mua_them"] = row.get("so_cho_oto_mua_them")
        self.session_manager.bind_authenticated_user(
            session.session_id, {**user_info, "ma_lich_ca": shift["ma_lich_ca"] if shift else None},
        )
        self.file_logger.log_auth(
            ten_dang_nhap=ten_dang_nhap,
            ket_qua=AuthResults.THANH_CONG,
            ma_tai_khoan=user_info["ma_tai_khoan"],
            vai_tro=user_info["vai_tro"],
            ip_address=session.ip_address,
            ly_do="Đăng nhập thành công",
            ho_ten=user_info["ho_ten"],
        )
        return {
            "session_id": session.session_id,
            "vai_tro": user_info["vai_tro"],
            "user": user_info,
            "unread_notifications": int(row.get("unread_notifications") or 0),
        }

    def logout(self, session) -> Dict[str, Any]:
        """Đăng xuất phiên hiện tại để Server đóng kết nối sau khi gửi phản hồi."""
        ten_dang_nhap = session.ten_dang_nhap or ""
        ma_tai_khoan = session.ma_tai_khoan
        vai_tro = session.vai_tro
        ho_ten = session.ho_ten
        self.session_manager.clear_authenticated_user(session.session_id)
        if ten_dang_nhap:
            self.file_logger.log_auth(
                ten_dang_nhap=ten_dang_nhap,
                ket_qua=AuthResults.THANH_CONG,
                ma_tai_khoan=ma_tai_khoan,
                vai_tro=vai_tro,
                ip_address=session.ip_address,
                ly_do="Đăng xuất",
                ho_ten=ho_ten,
                loai_thao_tac="DANG_XUAT",
            )
        return {"logged_out": True}

    def change_password(
        self, session, raw_mat_khau_hien_tai, raw_mat_khau_moi, raw_xac_nhan_mat_khau
    ) -> Dict[str, Any]:
        """Kiểm tra mật khẩu hiện tại, băm mật khẩu mới và ghi audit log."""
        if session.ma_tai_khoan is None:
            raise BusinessError("Phiên đăng nhập không hợp lệ.")

        mat_khau_hien_tai = str(raw_mat_khau_hien_tai or "")
        mat_khau_moi = str(raw_mat_khau_moi or "")
        xac_nhan = str(raw_xac_nhan_mat_khau or "")

        if not mat_khau_hien_tai:
            raise BusinessError("Vui lòng nhập mật khẩu hiện tại.")
        validate_new_password(mat_khau_moi, xac_nhan)
        if mat_khau_moi == mat_khau_hien_tai:
            raise BusinessError("Mật khẩu mới phải khác mật khẩu hiện tại.")

        db = self._db()
        row = db.fetch_one(
            "SELECT ma_tai_khoan, mat_khau_bam FROM tai_khoan WHERE ma_tai_khoan = %s",
            (int(session.ma_tai_khoan),),
        )
        if not row or not verify_password(mat_khau_hien_tai, str(row.get("mat_khau_bam") or "")):
            raise BusinessError("Mật khẩu hiện tại không chính xác.")

        new_hash = hash_password(mat_khau_moi)
        db.execute(
            "UPDATE tai_khoan SET mat_khau_bam = %s WHERE ma_tai_khoan = %s",
            (new_hash, int(session.ma_tai_khoan)),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="DOI_MAT_KHAU",
            doi_tuong="tai_khoan",
            ma_doi_tuong=session.ma_tai_khoan,
            gia_tri_cu={"password": "***"},
            gia_tri_moi={"password": "***"},
        )
        return {"updated": True, "message": "Đổi mật khẩu thành công."}

    def _require_otp_service(self) -> OTPService:
        if self.otp_service is None:
            raise BusinessError("Dịch vụ OTP chưa được khởi tạo trên Server.")
        return self.otp_service

    def request_otp(self, email) -> Dict[str, Any]:
        """4.1.3: Tra cứu email trong cu_dan/nhan_vien và gửi mã OTP 6 số qua SMTP."""
        if not validate_email(email):
            raise BusinessError("Địa chỉ email không hợp lệ.")

        db = self._db()
        account = db.fetch_one(
            """
            SELECT tk.ma_tai_khoan, tk.ten_dang_nhap, tk.vai_tro, tk.trang_thai
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE LOWER(COALESCE(cd.email, nv.email, '')) = %s
            LIMIT 1
            """,
            (email,),
        )
        if not account:
            raise BusinessError("Không tìm thấy tài khoản nào gắn với địa chỉ email này.")
        if account.get("trang_thai") != AccountStatus.HOAT_DONG.value:
            raise BusinessError("Tài khoản gắn với email này đang tạm khóa, không thể khôi phục mật khẩu.")

        otp_svc = self._require_otp_service()
        try:
            return otp_svc.request_otp(email=email, ma_tai_khoan=int(account["ma_tai_khoan"]))
        except RuntimeError as exc:
            raise BusinessError(str(exc)) from exc

    def resend_otp(self, ma_yeu_cau_otp) -> Dict[str, Any]:
        """4.1.4: Kiểm tra cooldown 60s, vô hiệu mã cũ và gửi lại OTP mới."""
        if not ma_yeu_cau_otp:
            raise BusinessError("Thiếu mã yêu cầu OTP (`ma_yeu_cau_otp`).")
        otp_svc = self._require_otp_service()
        try:
            return otp_svc.resend_otp(ma_yeu_cau_otp)
        except RuntimeError as exc:
            raise BusinessError(str(exc)) from exc

    def verify_otp(self, ma_yeu_cau_otp, ma_otp) -> Dict[str, Any]:
        """4.1.5: Xác minh mã OTP 6 số và cấp `reset_token` có thời hạn."""
        if not ma_yeu_cau_otp or not ma_otp:
            raise BusinessError("Vui lòng nhập đầy đủ mã yêu cầu và mã OTP 6 số.")
        otp_svc = self._require_otp_service()
        return otp_svc.verify_otp(ma_yeu_cau_otp, ma_otp)

    def reset_password(self, reset_token, mat_khau_moi, xac_nhan) -> Dict[str, Any]:
        """4.1.6: Đặt lại mật khẩu mới bằng `reset_token` và thu hồi mọi phiên cũ."""
        if not reset_token:
            raise BusinessError("Thiếu `reset_token` xác thực OTP.")
        validate_new_password(mat_khau_moi, xac_nhan)

        otp_svc = self._require_otp_service()
        ma_tai_khoan = otp_svc.consume_reset_token(reset_token)
        new_hash = hash_password(mat_khau_moi)

        db = self._db()
        acc = db.fetch_one(
            "SELECT ma_tai_khoan, ten_dang_nhap, vai_tro FROM tai_khoan WHERE ma_tai_khoan = %s",
            (ma_tai_khoan,),
        )
        db.execute(
            "UPDATE tai_khoan SET mat_khau_bam = %s WHERE ma_tai_khoan = %s",
            (new_hash, ma_tai_khoan),
        )
        revoked = self.session_manager.revoke_user_sessions(
            ma_tai_khoan,
            "Đặt lại mật khẩu qua OTP",
        )
        self.file_logger.log_audit(
            ma_tai_khoan=ma_tai_khoan,
            ten_dang_nhap=(acc or {}).get("ten_dang_nhap") or "",
            vai_tro=(acc or {}).get("vai_tro") or "",
            loai_thao_tac="DAT_LAI_MAT_KHAU_OTP",
            doi_tuong="tai_khoan",
            ma_doi_tuong=ma_tai_khoan,
            gia_tri_cu={"password": "***"},
            gia_tri_moi={"password": "***", "revoked_sessions": revoked},
        )
        return {
            "reset": True,
            "ma_tai_khoan": ma_tai_khoan,
            "revoked_sessions": revoked,
            "message": "Đặt lại mật khẩu thành công. Vui lòng đăng nhập lại.",
        }

    def _fetch_account_row(self, db: Any, ma_tai_khoan: int) -> Optional[Dict[str, Any]]:
        return db.fetch_one(
            """
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   cd.ma_cu_dan,
                   cd.ma_can_ho,
                   cd.ho_ten AS cd_ho_ten,
                   cd.so_cccd AS cd_cccd,
                   cd.so_dien_thoai AS cd_sdt,
                   cd.email AS cd_email,
                   cd.dia_chi, cd.anh_dai_dien,
                   ch.toa_nha,
                   ch.so_tang,
                   ch.so_cho_oto_mac_dinh,
                   ch.so_cho_oto_mua_them,
                   nv.ma_nhan_vien,
                   nv.ma_nhan_vien_code,
                   nv.ho_ten AS nv_ho_ten,
                   nv.so_cccd AS nv_cccd,
                   nv.so_dien_thoai AS nv_sdt,
                   nv.email AS nv_email,
                   nv.anh_dai_dien AS nv_anh_dai_dien,
                   nv.dia_chi AS nv_dia_chi,
                   nv.chuc_vu
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN can_ho ch ON ch.ma_can_ho = cd.ma_can_ho
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE tk.ma_tai_khoan = %s
            """,
            (int(ma_tai_khoan),),
        )

    def _check_unique_contact(
        self,
        db: Any,
        *,
        so_cccd: str,
        email: str,
        exclude_tai_khoan: Optional[int] = None,
    ) -> None:
        """Kiểm tra trùng CCCD hoặc Email trên toàn bộ bảng cu_dan & nhan_vien."""
        excl = int(exclude_tai_khoan) if exclude_tai_khoan is not None else -1
        dup = db.fetch_one(
            """
            SELECT 'cccd' AS field FROM cu_dan WHERE so_cccd = %s AND ma_tai_khoan <> %s
            UNION ALL
            SELECT 'cccd' AS field FROM nhan_vien WHERE so_cccd = %s AND ma_tai_khoan <> %s
            UNION ALL
            SELECT 'email' AS field FROM cu_dan WHERE LOWER(email) = LOWER(%s) AND ma_tai_khoan <> %s
            UNION ALL
            SELECT 'email' AS field FROM nhan_vien WHERE LOWER(email) = LOWER(%s) AND ma_tai_khoan <> %s
            LIMIT 1
            """,
            (so_cccd, excl, so_cccd, excl, email, excl, email, excl),
        )
        if dup:
            if dup.get("field") == "cccd":
                raise BusinessError(f"Số CCCD '{so_cccd}' đã được sử dụng bởi tài khoản khác.")
            raise BusinessError(f"Email '{email}' đã được sử dụng bởi tài khoản khác.")

    def get_profile(self, session) -> Dict[str, Any]:
        """1.2.4 / 2.1.4 / 3.1.4 / 4.1.7: Xem hồ sơ cá nhân của tài khoản đang đăng nhập."""
        if session.ma_tai_khoan is None:
            raise BusinessError("Phiên đăng nhập không hợp lệ.")
        db = self._db()
        row = self._fetch_account_row(db, int(session.ma_tai_khoan))
        if not row:
            raise BusinessError("Không tìm thấy hồ sơ tài khoản.")
        profile = self._build_public_user(row)
        profile["ngay_tao"] = row.get("ngay_tao")
        profile["toa_nha"] = row.get("toa_nha")
        profile["so_tang"] = row.get("so_tang")
        profile["so_cho_oto_mac_dinh"] = row.get("so_cho_oto_mac_dinh")
        profile["so_cho_oto_mua_them"] = row.get("so_cho_oto_mua_them")
        return {"profile": profile}

    def update_profile(
        self, session, raw_ho_ten, raw_so_cccd, raw_so_dien_thoai, raw_email, raw_dia_chi, avatar=None
    ) -> Dict[str, Any]:
        """1.2.4 / 2.1.4 / 3.1.4: Cập nhật hồ sơ cá nhân (chặn Admin 4.1.7 chỉ xem)."""
        if session.ma_tai_khoan is None:
            raise BusinessError("Phiên đăng nhập không hợp lệ.")
        if session.vai_tro == Roles.ADMIN.value:
            raise PermissionError("Tài khoản Admin chỉ có quyền xem hồ sơ cá nhân.")

        db = self._db()
        current_row = self._fetch_account_row(db, int(session.ma_tai_khoan))
        if not current_row:
            raise BusinessError("Không tìm thấy hồ sơ tài khoản.")

        old_profile = self._build_public_user(current_row)
        ho_ten = str(raw_ho_ten if raw_ho_ten is not None else old_profile["ho_ten"]).strip()
        so_cccd = str(raw_so_cccd if raw_so_cccd is not None else old_profile["so_cccd"]).strip()
        so_dien_thoai = str(
            raw_so_dien_thoai if raw_so_dien_thoai is not None else old_profile["so_dien_thoai"]
        ).strip()
        email = str(raw_email if raw_email is not None else old_profile["email"]).strip().lower()
        dia_chi = str(raw_dia_chi if raw_dia_chi is not None else old_profile["dia_chi"]).strip()

        if not ho_ten:
            raise BusinessError("Họ và tên không được để trống.")
        if not validate_cccd(so_cccd):
            raise BusinessError("Số CCCD/CMND phải gồm 9 hoặc 12 chữ số.")
        if not validate_phone(so_dien_thoai):
            raise BusinessError("Số điện thoại không đúng định dạng Việt Nam.")
        if not validate_email(email):
            raise BusinessError("Địa chỉ email không hợp lệ.")

        if len(dia_chi) > 255:
            raise BusinessError("Địa chỉ không được vượt quá 255 ký tự.")

        self._check_unique_contact(
            db,
            so_cccd=so_cccd,
            email=email,
            exclude_tai_khoan=int(session.ma_tai_khoan),
        )

        if avatar is not None:
            import base64
            if not isinstance(avatar, str) or len(avatar) > 350_000:
                raise BusinessError("Ảnh đại diện quá lớn.")
            try:
                data = base64.b64decode(avatar, validate=True)
            except ValueError as exc:
                raise BusinessError("Ảnh đại diện không hợp lệ.") from exc
            if not data.startswith(bytes.fromhex("FFD8FF")):
                raise BusinessError("Ảnh đại diện phải ở định dạng JPEG.")

        account_id = int(session.ma_tai_khoan)
        changes = {column: value for column, supplied, value in (
            ("ho_ten", raw_ho_ten, ho_ten),
            ("so_cccd", raw_so_cccd, so_cccd),
            ("so_dien_thoai", raw_so_dien_thoai, so_dien_thoai),
            ("email", raw_email, email),
            ("dia_chi", raw_dia_chi, dia_chi or None),
            ("anh_dai_dien", avatar, avatar),
        ) if supplied is not None}
        if changes:
            table = "cu_dan" if session.vai_tro == Roles.CU_DAN.value else "nhan_vien"
            assignments = ", ".join(f"{column} = %s" for column in changes)
            db.execute(f"UPDATE {table} SET {assignments} WHERE ma_tai_khoan = %s", (*changes.values(), account_id))

        updated_row = self._fetch_account_row(db, account_id)
        new_profile = self._build_public_user(updated_row or current_row)
        self.session_manager.update_account_name(account_id, new_profile["ho_ten"])
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="CAP_NHAT_HO_SO",
            doi_tuong="ho_so_ca_nhan",
            ma_doi_tuong=session.ma_tai_khoan,
            gia_tri_cu={
                "ho_ten": old_profile["ho_ten"],
                "so_cccd": old_profile["so_cccd"],
                "so_dien_thoai": old_profile["so_dien_thoai"],
                "email": old_profile["email"],
            },
            gia_tri_moi={
                "ho_ten": new_profile["ho_ten"],
                "so_cccd": new_profile["so_cccd"],
                "so_dien_thoai": new_profile["so_dien_thoai"],
                "email": new_profile["email"],
            },
        )
        return {"profile": new_profile}

    def create_resident(self, session, payload, ho_ten, so_cccd, dia_chi, raw_can_ho) -> Dict[str, Any]:
        """1.3.1: Tạo tài khoản cư dân mới, tự động upsert căn hộ nếu chưa tồn tại."""
        email = str(payload.get("email") or "").strip().lower()
        so_dien_thoai = str(payload.get("so_dien_thoai") or "").strip()
        ten_dang_nhap = str(payload.get("ten_dang_nhap") or "").strip()
        mat_khau = str(payload.get("mat_khau_ban_dau") or payload.get("mat_khau") or "")

        if not ho_ten or not ten_dang_nhap:
            raise BusinessError("Vui lòng nhập đầy đủ họ tên và tên đăng nhập.")
        if not validate_cccd(so_cccd):
            raise BusinessError("Số CCCD/CMND phải gồm 9 hoặc 12 chữ số.")
        if not validate_phone(so_dien_thoai):
            raise BusinessError("Số điện thoại không đúng định dạng Việt Nam.")
        if not validate_email(email):
            raise BusinessError("Địa chỉ email không hợp lệ.")
        if len(mat_khau) < 6:
            raise BusinessError("Mật khẩu ban đầu phải có ít nhất 6 ký tự.")
        if len(dia_chi) > 255:
            raise BusinessError("Địa chỉ không được vượt quá 255 ký tự.")

        ma_can_ho, toa_nha, so_tang = parse_apartment_code(
            raw_can_ho,
            toa_nha=payload.get("toa_nha"),
            so_tang=payload.get("so_tang"),
        )

        db = self._db()
        pw_hash = hash_password(mat_khau)

        with db.transaction() as tx:
            dup_user = tx.fetch_one(
                "SELECT ma_tai_khoan FROM tai_khoan WHERE ten_dang_nhap = %s",
                (ten_dang_nhap,),
            )
            if dup_user:
                raise BusinessError(f"Tên đăng nhập '{ten_dang_nhap}' đã tồn tại.")

            self._check_unique_contact(tx, so_cccd=so_cccd, email=email)

            existing_apt = tx.fetch_one(
                "SELECT ma_can_ho, toa_nha, so_tang, so_cho_oto_mac_dinh, so_cho_oto_mua_them FROM can_ho WHERE ma_can_ho = %s",
                (ma_can_ho,),
            )
            auto_created_apartment = False
            if not existing_apt:
                tx.execute(
                    """
                    INSERT INTO can_ho (
                        ma_can_ho, toa_nha, so_tang,
                        so_cho_oto_mac_dinh, so_cho_oto_mua_them, trang_thai_can_ho
                    ) VALUES (%s, %s, %s, 1, 0, 'dang_su_dung')
                    """,
                    (ma_can_ho, toa_nha, so_tang),
                )
                auto_created_apartment = True
            else:
                toa_nha, so_tang = existing_apt["toa_nha"], existing_apt["so_tang"]

            tk_row = tx.execute_returning(
                """
                INSERT INTO tai_khoan (ten_dang_nhap, mat_khau_bam, vai_tro, trang_thai)
                VALUES (%s, %s, %s, %s)
                RETURNING ma_tai_khoan, ten_dang_nhap, vai_tro, trang_thai, ngay_tao
                """,
                (ten_dang_nhap, pw_hash, Roles.CU_DAN.value, AccountStatus.HOAT_DONG.value),
            )
            ma_tai_khoan = int(tk_row["ma_tai_khoan"])

            cd_row = tx.execute_returning(
                """
                INSERT INTO cu_dan (
                    ma_tai_khoan, ma_can_ho, ho_ten, so_cccd, so_dien_thoai, email, dia_chi
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING ma_cu_dan, ma_tai_khoan, ma_can_ho, ho_ten, so_cccd, so_dien_thoai, email, dia_chi
                """,
                (ma_tai_khoan, ma_can_ho, ho_ten, so_cccd, so_dien_thoai, email, dia_chi or None),
            )

        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="TAO_CU_DAN",
            doi_tuong="tai_khoan",
            ma_doi_tuong=ma_tai_khoan,
            gia_tri_cu=None,
            gia_tri_moi={
                "ten_dang_nhap": ten_dang_nhap,
                "ma_can_ho": ma_can_ho,
                "auto_created_apartment": auto_created_apartment,
                "ho_ten": ho_ten,
            },
        )
        return {
            "resident": {
                **cd_row,
                "ten_dang_nhap": ten_dang_nhap,
                "vai_tro": Roles.CU_DAN.value,
                "trang_thai": AccountStatus.HOAT_DONG.value,
                "toa_nha": toa_nha,
                "so_tang": so_tang,
            },
            "auto_created_apartment": auto_created_apartment,
        }

    def search_residents(self, keyword, ma_can_ho, ma_cu_dan, trang_thai) -> Dict[str, Any]:
        """1.3.2: Tìm kiếm cư dân theo tên, mã căn hộ, mã cư dân, trạng thái."""

        conditions = ["1=1"]
        params: List[Any] = []
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                "(cd.ho_ten ILIKE %s OR tk.ten_dang_nhap ILIKE %s "
                "OR cd.email ILIKE %s OR cd.so_dien_thoai ILIKE %s OR cd.ma_can_ho ILIKE %s)"
            )
            params.extend([like, like, like, like, like])
        if ma_can_ho:
            conditions.append("cd.ma_can_ho ILIKE %s")
            params.append(f"%{ma_can_ho}%")
        if ma_cu_dan not in (None, ""):
            try:
                conditions.append("cd.ma_cu_dan = %s")
                params.append(int(ma_cu_dan))
            except (TypeError, ValueError) as exc:
                raise BusinessError("Mã cư dân phải là số nguyên.") from exc
        if trang_thai:
            conditions.append("tk.trang_thai = %s")
            params.append(trang_thai)

        where_sql = " AND ".join(conditions)
        db = self._db()
        rows = db.fetch_all(
            f"""
            SELECT cd.ma_cu_dan,
                   cd.ma_tai_khoan,
                   cd.ma_can_ho,
                   cd.ho_ten,
                   cd.so_cccd,
                   cd.so_dien_thoai,
                   cd.email,
                   cd.dia_chi,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   ch.toa_nha,
                   ch.so_tang,
                   ch.so_cho_oto_mac_dinh,
                   ch.so_cho_oto_mua_them
            FROM cu_dan cd
            JOIN tai_khoan tk ON tk.ma_tai_khoan = cd.ma_tai_khoan
            JOIN can_ho ch ON ch.ma_can_ho = cd.ma_can_ho
            WHERE {where_sql}
            ORDER BY cd.ma_cu_dan ASC
            """,
            tuple(params),
        )
        apartments = db.fetch_all(
            "SELECT ma_can_ho, toa_nha, so_tang FROM can_ho ORDER BY ma_can_ho ASC"
        )
        return {
            "total": len(rows),
            "items": rows,
            "apartments": apartments,
        }

    def get_resident(self, ma_cu_dan, ma_tai_khoan) -> Dict[str, Any]:
        """1.3.3: Xem chi tiết hồ sơ cư dân, căn hộ và trạng thái tài khoản."""
        if ma_cu_dan is None and ma_tai_khoan is None:
            raise BusinessError("Vui lòng cung cấp `ma_cu_dan` hoặc `ma_tai_khoan`.")

        db = self._db()
        if ma_cu_dan is not None:
            row = db.fetch_one(
                """
                SELECT cd.ma_cu_dan, cd.ma_tai_khoan, cd.ma_can_ho, cd.ho_ten,
                       cd.so_cccd, cd.so_dien_thoai, cd.email, cd.dia_chi, cd.anh_dai_dien,
                       tk.ten_dang_nhap, tk.vai_tro, tk.trang_thai, tk.ly_do_khoa, tk.ngay_tao,
                       ch.toa_nha, ch.so_tang, ch.so_cho_oto_mac_dinh, ch.so_cho_oto_mua_them, ch.trang_thai_can_ho
                FROM cu_dan cd
                JOIN tai_khoan tk ON tk.ma_tai_khoan = cd.ma_tai_khoan
                JOIN can_ho ch ON ch.ma_can_ho = cd.ma_can_ho
                WHERE cd.ma_cu_dan = %s
                """,
                (int(ma_cu_dan),),
            )
        else:
            row = db.fetch_one(
                """
                SELECT cd.ma_cu_dan, cd.ma_tai_khoan, cd.ma_can_ho, cd.ho_ten,
                       cd.so_cccd, cd.so_dien_thoai, cd.email, cd.dia_chi, cd.anh_dai_dien,
                       tk.ten_dang_nhap, tk.vai_tro, tk.trang_thai, tk.ly_do_khoa, tk.ngay_tao,
                       ch.toa_nha, ch.so_tang, ch.so_cho_oto_mac_dinh, ch.so_cho_oto_mua_them, ch.trang_thai_can_ho
                FROM cu_dan cd
                JOIN tai_khoan tk ON tk.ma_tai_khoan = cd.ma_tai_khoan
                JOIN can_ho ch ON ch.ma_can_ho = cd.ma_can_ho
                WHERE cd.ma_tai_khoan = %s
                """,
                (int(ma_tai_khoan),),
            )

        if not row:
            raise BusinessError("Không tìm thấy hồ sơ cư dân.")
        return {"resident": row}

    def _set_account_status(
        self,
        session: ClientSession,
        *,
        ma_tai_khoan: int,
        new_status: str,
        ly_do_khoa: Optional[str],
        expected_roles: tuple[str, ...],
        action_label: str,
    ) -> Dict[str, Any]:
        """Helper dùng chung để khóa/mở khóa tài khoản, thu hồi phiên và ghi audit log."""
        if ma_tai_khoan == session.ma_tai_khoan and new_status == AccountStatus.TAM_KHOA.value:
            raise BusinessError("Không thể tự khóa tài khoản đang đăng nhập của chính mình.")

        db = self._db()
        acc = db.fetch_one(
            "SELECT ma_tai_khoan, ten_dang_nhap, vai_tro, trang_thai, ly_do_khoa FROM tai_khoan WHERE ma_tai_khoan = %s",
            (int(ma_tai_khoan),),
        )
        if not acc:
            raise BusinessError(f"Không tìm thấy tài khoản mã {ma_tai_khoan}.")
        if acc.get("vai_tro") not in expected_roles:
            raise BusinessError("Loại tài khoản không khớp với thao tác yêu cầu.")

        old_status = str(acc.get("trang_thai") or "")
        old_reason = acc.get("ly_do_khoa")
        clean_reason = (ly_do_khoa or "").strip() if new_status == AccountStatus.TAM_KHOA.value else None
        if new_status == AccountStatus.TAM_KHOA.value and not clean_reason:
            raise BusinessError("Vui lòng nhập lý do ngừng hoạt động tài khoản.")

        db.execute(
            "UPDATE tai_khoan SET trang_thai = %s, ly_do_khoa = %s WHERE ma_tai_khoan = %s",
            (new_status, clean_reason, int(ma_tai_khoan)),
        )

        revoked = 0
        if new_status == AccountStatus.TAM_KHOA.value:
            revoked = self.session_manager.revoke_user_sessions(
                int(ma_tai_khoan),
                f"Tài khoản đã bị tạm khóa: {clean_reason}",
            )

        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac=action_label,
            doi_tuong="tai_khoan",
            ma_doi_tuong=int(ma_tai_khoan),
            gia_tri_cu={"trang_thai": old_status, "ly_do_khoa": old_reason},
            gia_tri_moi={"trang_thai": new_status, "ly_do_khoa": clean_reason, "revoked_sessions": revoked},
        )
        return {
            "ma_tai_khoan": int(ma_tai_khoan),
            "trang_thai": new_status,
            "ly_do_khoa": clean_reason,
            "revoked_sessions": revoked,
        }

    def _resolve_resident_account_id(self, payload: Dict[str, Any]) -> int:
        if payload.get("ma_tai_khoan") is not None:
            return int(payload["ma_tai_khoan"])
        if payload.get("ma_cu_dan") is not None:
            row = self._db().fetch_one(
                "SELECT ma_tai_khoan FROM cu_dan WHERE ma_cu_dan = %s",
                (int(payload["ma_cu_dan"]),),
            )
            if row:
                return int(row["ma_tai_khoan"])
        raise BusinessError("Không xác định được tài khoản cư dân cần thao tác.")

    def deactivate_resident(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.3.4: Ngừng hoạt động tài khoản cư dân và thu hồi mọi phiên đang mở."""
        ma_tk = self._resolve_resident_account_id(payload)
        return self._set_account_status(
            session,
            ma_tai_khoan=ma_tk,
            new_status=AccountStatus.TAM_KHOA.value,
            ly_do_khoa=str(payload.get("ly_do_khoa") or payload.get("ly_do") or ""),
            expected_roles=(Roles.CU_DAN.value,),
            action_label="KHOA_TK_CU_DAN",
        )

    def activate_resident(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.3.5: Kích hoạt lại tài khoản cư dân."""
        ma_tk = self._resolve_resident_account_id(payload)
        return self._set_account_status(
            session,
            ma_tai_khoan=ma_tk,
            new_status=AccountStatus.HOAT_DONG.value,
            ly_do_khoa=None,
            expected_roles=(Roles.CU_DAN.value,),
            action_label="KICH_HOAT_TK_CU_DAN",
        )

    @staticmethod
    def _role_for_position(chuc_vu: str) -> str:
        pos = (chuc_vu or "").strip().lower()
        if "quan_ly" in pos or "quản lý" in pos:
            return Roles.QUAN_LY.value
        return Roles.NHAN_VIEN.value

    def _resolve_staff_account_id(self, payload: Dict[str, Any]) -> int:
        if payload.get("ma_tai_khoan") is not None:
            return int(payload["ma_tai_khoan"])
        if payload.get("ma_nhan_vien") is not None:
            row = self._db().fetch_one(
                "SELECT ma_tai_khoan FROM nhan_vien WHERE ma_nhan_vien = %s",
                (int(payload["ma_nhan_vien"]),),
            )
            if row:
                return int(row["ma_tai_khoan"])
        raise BusinessError("Không xác định được tài khoản nhân viên cần thao tác.")

    def create_staff(self, session, payload, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai) -> Dict[str, Any]:
        """1.3.6: Thêm nhân viên / quản lý mới trong 1 transaction ACID."""
        email = str(payload.get("email") or "").strip().lower()
        chuc_vu = str(payload.get("chuc_vu") or "nhan_vien_bai_xe").strip()
        ten_dang_nhap = str(payload.get("ten_dang_nhap") or "").strip()
        mat_khau = str(payload.get("mat_khau_ban_dau") or payload.get("mat_khau") or "")

        if not ma_nhan_vien_code or not ho_ten or not ten_dang_nhap:
            raise BusinessError("Vui lòng nhập đầy đủ mã nhân viên, họ tên và tên đăng nhập.")
        if chuc_vu not in ("nhan_vien_bai_xe", "quan_ly_chung_cu"):
            raise BusinessError("Chức vụ phải là `nhan_vien_bai_xe` hoặc `quan_ly_chung_cu`.")
        if not validate_cccd(so_cccd):
            raise BusinessError("Số CCCD/CMND phải gồm 9 hoặc 12 chữ số.")
        if not validate_phone(so_dien_thoai):
            raise BusinessError("Số điện thoại không đúng định dạng Việt Nam.")
        if not validate_email(email):
            raise BusinessError("Địa chỉ email không hợp lệ.")
        if len(mat_khau) < 6:
            raise BusinessError("Mật khẩu ban đầu phải có ít nhất 6 ký tự.")

        vai_tro = self._role_for_position(chuc_vu)
        pw_hash = hash_password(mat_khau)
        db = self._db()

        with db.transaction() as tx:
            if tx.fetch_one("SELECT ma_tai_khoan FROM tai_khoan WHERE ten_dang_nhap = %s", (ten_dang_nhap,)):
                raise BusinessError(f"Tên đăng nhập '{ten_dang_nhap}' đã tồn tại.")
            if tx.fetch_one(
                "SELECT ma_nhan_vien FROM nhan_vien WHERE ma_nhan_vien_code = %s",
                (ma_nhan_vien_code,),
            ):
                raise BusinessError(f"Mã nhân viên '{ma_nhan_vien_code}' đã tồn tại.")
            self._check_unique_contact(tx, so_cccd=so_cccd, email=email)

            tk_row = tx.execute_returning(
                """
                INSERT INTO tai_khoan (ten_dang_nhap, mat_khau_bam, vai_tro, trang_thai)
                VALUES (%s, %s, %s, %s)
                RETURNING ma_tai_khoan, ten_dang_nhap, vai_tro, trang_thai, ngay_tao
                """,
                (ten_dang_nhap, pw_hash, vai_tro, AccountStatus.HOAT_DONG.value),
            )
            ma_tai_khoan = int(tk_row["ma_tai_khoan"])
            nv_row = tx.execute_returning(
                """
                INSERT INTO nhan_vien (
                    ma_tai_khoan, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai, email, chuc_vu
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING ma_nhan_vien, ma_tai_khoan, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai, email, chuc_vu
                """,
                (ma_tai_khoan, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai, email, chuc_vu),
            )

        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="TAO_NHAN_VIEN",
            doi_tuong="nhan_vien",
            ma_doi_tuong=nv_row["ma_nhan_vien"],
            gia_tri_cu=None,
            gia_tri_moi={
                "ma_nhan_vien_code": ma_nhan_vien_code,
                "ten_dang_nhap": ten_dang_nhap,
                "vai_tro": vai_tro,
                "chuc_vu": chuc_vu,
            },
        )
        return {
            "staff": {
                **nv_row,
                "ten_dang_nhap": ten_dang_nhap,
                "vai_tro": vai_tro,
                "trang_thai": AccountStatus.HOAT_DONG.value,
            }
        }

    def list_staff(self, keyword, ma_nhan_vien_code, chuc_vu, trang_thai, *, exclude_account=None) -> Dict[str, Any]:
        """1.3.7: Xem danh sách nhân viên lọc theo từ khóa, mã NV, chức vụ, trạng thái."""

        conditions = ["1=1"]
        params: List[Any] = []
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                "(nv.ho_ten ILIKE %s OR nv.ma_nhan_vien_code ILIKE %s "
                "OR tk.ten_dang_nhap ILIKE %s OR nv.email ILIKE %s OR nv.so_dien_thoai ILIKE %s)"
            )
            params.extend([like, like, like, like, like])
        if ma_nhan_vien_code:
            conditions.append("nv.ma_nhan_vien_code ILIKE %s")
            params.append(f"%{ma_nhan_vien_code}%")
        if chuc_vu:
            conditions.append("nv.chuc_vu = %s")
            params.append(chuc_vu)
        if trang_thai:
            conditions.append("tk.trang_thai = %s")
            params.append(trang_thai)
        if exclude_account is not None:
            conditions.append("nv.ma_tai_khoan <> %s")
            params.append(exclude_account)

        where_sql = " AND ".join(conditions)
        rows = self._db().fetch_all(
            f"""
            SELECT nv.ma_nhan_vien,
                   nv.ma_tai_khoan,
                   nv.ma_nhan_vien_code,
                   nv.ho_ten,
                   nv.so_cccd,
                   nv.so_dien_thoai,
                   nv.email,
                   nv.chuc_vu,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao
            FROM nhan_vien nv
            JOIN tai_khoan tk ON tk.ma_tai_khoan = nv.ma_tai_khoan
            WHERE {where_sql}
            ORDER BY nv.ma_nhan_vien ASC
            """,
            tuple(params),
        )
        return {"total": len(rows), "items": rows}

    @staticmethod
    def _staff_profile(db, ma_nhan_vien) -> Dict[str, Any]:
        if ma_nhan_vien is None:
            raise BusinessError("Thiếu mã nhân viên.")
        try:
            staff_id = int(ma_nhan_vien)
        except (TypeError, ValueError) as exc:
            raise BusinessError("Mã nhân viên phải là số nguyên.") from exc
        row = db.fetch_one(
            """
            SELECT nv.ma_nhan_vien, nv.ma_tai_khoan, nv.ma_nhan_vien_code, nv.ho_ten,
                   nv.so_cccd, nv.so_dien_thoai, nv.email, nv.chuc_vu, nv.dia_chi, nv.anh_dai_dien,
                   tk.ten_dang_nhap, tk.vai_tro, tk.trang_thai, tk.ly_do_khoa
            FROM nhan_vien nv
            JOIN tai_khoan tk ON tk.ma_tai_khoan = nv.ma_tai_khoan
            WHERE nv.ma_nhan_vien = %s
            """,
            (staff_id,),
        )
        if not row:
            raise BusinessError(f"Không tìm thấy nhân viên mã {staff_id}.")
        return row

    def get_staff(self, ma_nhan_vien) -> Dict[str, Any]:
        return {"staff": self._staff_profile(self._db(), ma_nhan_vien)}

    def update_staff(self, session, payload, ma_nhan_vien) -> Dict[str, Any]:
        """1.3.8: Sửa hồ sơ nhân viên và đồng bộ vai trò nếu đổi chức vụ."""
        db = self._db()
        old_row = self._staff_profile(db, ma_nhan_vien)

        ho_ten = str(payload.get("ho_ten") if payload.get("ho_ten") is not None else old_row["ho_ten"]).strip()
        so_cccd = str(payload.get("so_cccd") if payload.get("so_cccd") is not None else old_row["so_cccd"]).strip()
        so_dien_thoai = str(
            payload.get("so_dien_thoai") if payload.get("so_dien_thoai") is not None else old_row["so_dien_thoai"]
        ).strip()
        email = str(payload.get("email") if payload.get("email") is not None else old_row["email"]).strip().lower()
        chuc_vu = str(payload.get("chuc_vu") if payload.get("chuc_vu") is not None else old_row["chuc_vu"]).strip()

        if not ho_ten:
            raise BusinessError("Họ tên nhân viên không được để trống.")
        if chuc_vu not in ("nhan_vien_bai_xe", "quan_ly_chung_cu"):
            raise BusinessError("Chức vụ phải là `nhan_vien_bai_xe` hoặc `quan_ly_chung_cu`.")
        if not validate_cccd(so_cccd):
            raise BusinessError("Số CCCD/CMND phải gồm 9 hoặc 12 chữ số.")
        if not validate_phone(so_dien_thoai):
            raise BusinessError("Số điện thoại không đúng định dạng Việt Nam.")
        if not validate_email(email):
            raise BusinessError("Địa chỉ email không hợp lệ.")

        ma_tai_khoan = int(old_row["ma_tai_khoan"])
        new_role = self._role_for_position(chuc_vu)
        self._check_unique_contact(db, so_cccd=so_cccd, email=email, exclude_tai_khoan=ma_tai_khoan)

        with db.transaction() as tx:
            updated = tx.execute_returning(
                """
                UPDATE nhan_vien
                SET ho_ten = %s, so_cccd = %s, so_dien_thoai = %s, email = %s, chuc_vu = %s
                WHERE ma_nhan_vien = %s
                RETURNING ma_nhan_vien, ma_tai_khoan, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai, email, chuc_vu
                """,
                (ho_ten, so_cccd, so_dien_thoai, email, chuc_vu, int(ma_nhan_vien)),
            )
            tx.execute(
                "UPDATE tai_khoan SET vai_tro = %s WHERE ma_tai_khoan = %s",
                (new_role, ma_tai_khoan),
            )

        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="SUA_NHAN_VIEN",
            doi_tuong="nhan_vien",
            ma_doi_tuong=int(ma_nhan_vien),
            gia_tri_cu={
                "ho_ten": old_row["ho_ten"],
                "so_cccd": old_row["so_cccd"],
                "so_dien_thoai": old_row["so_dien_thoai"],
                "email": old_row["email"],
                "chuc_vu": old_row["chuc_vu"],
            },
            gia_tri_moi={
                "ho_ten": ho_ten,
                "so_cccd": so_cccd,
                "so_dien_thoai": so_dien_thoai,
                "email": email,
                "chuc_vu": chuc_vu,
            },
        )
        return {
            "staff": {
                **updated,
                "ten_dang_nhap": old_row["ten_dang_nhap"],
                "vai_tro": new_role,
                "trang_thai": old_row["trang_thai"],
            }
        }

    def deactivate_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.3.9: Ngừng hoạt động tài khoản nhân viên và thu hồi phiên kết nối."""
        ma_tk = self._resolve_staff_account_id(payload)
        return self._set_account_status(
            session,
            ma_tai_khoan=ma_tk,
            new_status=AccountStatus.TAM_KHOA.value,
            ly_do_khoa=str(payload.get("ly_do_khoa") or payload.get("ly_do") or ""),
            expected_roles=(Roles.NHAN_VIEN.value, Roles.QUAN_LY.value),
            action_label="KHOA_TK_NHAN_VIEN",
        )

    def activate_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.3.10: Kích hoạt lại tài khoản nhân viên."""
        ma_tk = self._resolve_staff_account_id(payload)
        return self._set_account_status(
            session,
            ma_tai_khoan=ma_tk,
            new_status=AccountStatus.HOAT_DONG.value,
            ly_do_khoa=None,
            expected_roles=(Roles.NHAN_VIEN.value, Roles.QUAN_LY.value),
            action_label="KICH_HOAT_TK_NHAN_VIEN",
        )
