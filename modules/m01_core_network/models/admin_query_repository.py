"""Tầng Model / Repository cho Truy vấn CSDL Dashboard (1.1) & Admin Read-Only (4.2).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Bảng CSDL liên quan: tai_khoan, cu_dan, nhan_vien, yeu_cau_dang_ky_xe, yeu_cau_mua_them_cho,
                    khu_vuc, vi_tri_do, quan_ly_phuong_tien_ra_vao, hoa_don_thang,
                    giao_dich_thanh_toan, bao_cao_luot_va_thu_phi.
Quy tắc:
- Kế thừa BaseRepository từ shared.base.
- 100% Parameterized queries (%s), tuyệt đối chỉ đọc (Read-Only) và ẩn mat_khau_bam.
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from typing import Any, Dict, List, Optional, Sequence

from shared.base import BaseRepository
from shared.constants import (
    InvoiceStatus,
    RequestStatus,
    Roles,
    SlotStatus,
    TransactionStatus,
    ZoneStatus,
)


class AdminQueryRepository(BaseRepository):
    """Kho truy vấn chỉ đọc phục vụ Dashboard Quản lý (1.1) và Admin Tài khoản (4.2)."""

    def _safe_db(self) -> Any:
        try:
            db = self.db
        except ImportError:
            return None
        if self._db_provider is None and hasattr(db, "_POOL"):
            pool = getattr(db, "_POOL", None)
            if pool is None or getattr(pool, "closed", False):
                return None
        return db

    def is_db_available(self) -> bool:
        """Kiểm tra provider DB đã được tiêm hoặc ConnectionPool đã sẵn sàng hay chưa."""
        return self._safe_db() is not None

    def _safe_fetch_one(
        self, query: str, params: Optional[Sequence[Any]] = None
    ) -> Optional[Dict[str, Any]]:
        db = self._safe_db()
        if db is None:
            return None
        try:
            return db.fetch_one(query, params)
        except Exception:
            return None

    def _safe_fetch_all(
        self, query: str, params: Optional[Sequence[Any]] = None
    ) -> List[Dict[str, Any]]:
        db = self._safe_db()
        if db is None:
            return []
        try:
            return db.fetch_all(query, params)
        except Exception:
            return []

    # ==========================================================================
    # DASHBOARD QUẢN LÝ (1.1.1 – 1.1.4)
    # ==========================================================================
    def get_pending_vehicle_requests(self, limit: int = 20) -> List[Dict[str, Any]]:
        """1.1.1: Lấy danh sách yêu cầu đăng ký/sửa/ngừng xe đang chờ duyệt."""
        return self._safe_fetch_all(
            """
            SELECT y.ma_yeu_cau_xe AS ma_yeu_cau,
                   'dang_ky_xe' AS nhom_yeu_cau,
                   y.loai_yeu_cau,
                   y.ngay_gui_yeu_cau AS thoi_gian_gui,
                   cd.ho_ten AS ten_cu_dan,
                   cd.ma_can_ho,
                   pt.bien_so_xe
            FROM yeu_cau_dang_ky_xe y
            JOIN cu_dan cd ON cd.ma_cu_dan = y.ma_cu_dan
            LEFT JOIN phuong_tien pt ON pt.ma_phuong_tien = y.ma_phuong_tien
            WHERE y.trang_thai_duyet = %s
            ORDER BY y.ngay_gui_yeu_cau DESC
            LIMIT %s
            """,
            (RequestStatus.CHO_DUYET.value, int(limit)),
        )

    def get_pending_slot_requests(self, limit: int = 20) -> List[Dict[str, Any]]:
        """1.1.1: Lấy danh sách yêu cầu mua thêm chỗ đỗ đang chờ duyệt."""
        return self._safe_fetch_all(
            """
            SELECT y.ma_yeu_cau_cho AS ma_yeu_cau,
                   'mua_them_cho' AS nhom_yeu_cau,
                   'mua_them_cho' AS loai_yeu_cau,
                   y.ngay_gui_yeu_cau AS thoi_gian_gui,
                   cd.ho_ten AS ten_cu_dan,
                   y.ma_can_ho,
                   y.nhu_cau_vi_tri AS bien_so_xe
            FROM yeu_cau_mua_them_cho y
            JOIN cu_dan cd ON cd.ma_cu_dan = y.ma_cu_dan
            WHERE y.trang_thai_duyet = %s
            ORDER BY y.ngay_gui_yeu_cau DESC
            LIMIT %s
            """,
            (RequestStatus.CHO_DUYET.value, int(limit)),
        )

    def get_zones_capacity(self) -> List[Dict[str, Any]]:
        """1.1.2: Lấy sức chứa và số xe đang gửi theo khu vực."""
        return self._safe_fetch_all(
            """
            SELECT ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui, trang_thai_khu_vuc
            FROM khu_vuc
            ORDER BY ma_khu_vuc
            """
        )

    def get_slot_status_counts(self) -> List[Dict[str, Any]]:
        """1.1.2: Đếm số vị trí đỗ theo từng trạng thái."""
        return self._safe_fetch_all(
            """
            SELECT trang_thai_vi_tri, COUNT(*) AS so_luong
            FROM vi_tri_do
            GROUP BY trang_thai_vi_tri
            """
        )

    def count_active_resident_vehicles(self) -> int:
        """1.1.2: Đếm số xe cư dân đang có mặt trong bãi."""
        row = self._safe_fetch_one(
            "SELECT COUNT(*) AS so_luong FROM quan_ly_phuong_tien_ra_vao WHERE dang_trong_bai = TRUE"
        )
        return int((row or {}).get("so_luong") or 0)

    def get_monthly_invoice_summary(self, ky_thu: str) -> Dict[str, Any]:
        """1.1.3: Tổng hợp công nợ và hóa đơn tháng của cư dân theo kỳ thu."""
        row = self._safe_fetch_one(
            """
            SELECT
                COALESCE(SUM(tong_tien_phai_thu), 0) AS tong_phai_thu,
                COALESCE(SUM(CASE WHEN trang_thai_hoa_don = %s THEN tong_tien_phai_thu ELSE 0 END), 0) AS da_thu_cu_dan,
                COALESCE(SUM(CASE WHEN trang_thai_hoa_don IN (%s, %s) THEN tong_tien_phai_thu ELSE 0 END), 0) AS con_no_cu_dan,
                COUNT(CASE WHEN trang_thai_hoa_don = %s THEN 1 END) AS so_hoa_don_da_thu,
                COUNT(CASE WHEN trang_thai_hoa_don IN (%s, %s) THEN 1 END) AS so_hoa_don_chua_thu
            FROM hoa_don_thang
            WHERE ky_thu_thang_nam = %s
            """,
            (
                InvoiceStatus.DA_THANH_TOAN.value,
                InvoiceStatus.CHUA_THANH_TOAN.value,
                InvoiceStatus.QUA_HAN.value,
                InvoiceStatus.DA_THANH_TOAN.value,
                InvoiceStatus.CHUA_THANH_TOAN.value,
                InvoiceStatus.QUA_HAN.value,
                ky_thu,
            ),
        )
        return row or {}

    def get_daily_visitor_revenue(self, today_str: str) -> float:
        """1.1.3: Doanh thu khách vãng lai trong ngày."""
        row = self._safe_fetch_one(
            """
            SELECT COALESCE(SUM(tong_tien_thu_vang_lai), 0) AS doanh_thu_vang_lai
            FROM bao_cao_luot_va_thu_phi
            WHERE ngay_ghi_nhan = %s
            """,
            (today_str,),
        )
        return float((row or {}).get("doanh_thu_vang_lai") or 0)

    def get_monthly_transaction_total(self, ky_thu: str) -> float:
        """1.1.3: Tổng giao dịch thanh toán thành công trong kỳ thu."""
        row = self._safe_fetch_one(
            """
            SELECT COALESCE(SUM(so_tien_thanh_toan), 0) AS tong_giao_dich_thanh_cong
            FROM giao_dich_thanh_toan g
            JOIN hoa_don_thang h ON h.ma_hoa_don = g.ma_hoa_don
            WHERE h.ky_thu_thang_nam = %s AND g.trang_thai_giao_dich = %s
            """,
            (ky_thu, TransactionStatus.THANH_TOAN_THANH_CONG.value),
        )
        return float((row or {}).get("tong_giao_dich_thanh_cong") or 0)

    def get_stopped_zones(self) -> List[Dict[str, Any]]:
        """1.1.4: Danh sách khu vực đang ngừng sử dụng."""
        return self._safe_fetch_all(
            """
            SELECT ma_khu_vuc, ten_khu_vuc, ly_do_ngung
            FROM khu_vuc
            WHERE trang_thai_khu_vuc = %s
            """,
            (ZoneStatus.NGUNG_SU_DUNG.value,),
        )

    def get_stopped_slots(self, limit: int = 10) -> List[Dict[str, Any]]:
        """1.1.4: Danh sách vị trí đỗ đang ngừng sử dụng."""
        return self._safe_fetch_all(
            """
            SELECT ma_vi_tri, ma_khu_vuc, ly_do_ngung, thoi_gian_cap_nhat
            FROM vi_tri_do
            WHERE trang_thai_vi_tri = %s
            ORDER BY thoi_gian_cap_nhat DESC
            LIMIT %s
            """,
            (SlotStatus.NGUNG_SU_DUNG.value, int(limit)),
        )

    # ==========================================================================
    # ADMIN XEM & TRA CỨU TÀI KHOẢN (4.2.1 – 4.2.4)
    # ==========================================================================
    def list_accounts(
        self,
        vai_tro: str = "",
        trang_thai: str = "",
        keyword: str = "",
        only_managers: bool = False,
    ) -> List[Dict[str, Any]]:
        """4.2.1 / 4.2.3 / 4.2.4: Danh sách tài khoản hệ thống (tuyệt đối ẩn mat_khau_bam)."""
        effective_role = Roles.QUAN_LY.value if only_managers else vai_tro.strip()
        conditions = ["1=1"]
        params: List[Any] = []

        if effective_role:
            conditions.append("tk.vai_tro = %s")
            params.append(effective_role)
        if trang_thai.strip():
            conditions.append("tk.trang_thai = %s")
            params.append(trang_thai.strip())
        if keyword.strip():
            like = f"%{keyword.strip()}%"
            conditions.append(
                "(tk.ten_dang_nhap ILIKE %s OR COALESCE(cd.ho_ten, nv.ho_ten, '') ILIKE %s "
                "OR COALESCE(cd.email, nv.email, '') ILIKE %s)"
            )
            params.extend([like, like, like])

        where_sql = " AND ".join(conditions)
        return self._safe_fetch_all(
            f"""
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   COALESCE(cd.ho_ten, nv.ho_ten, tk.ten_dang_nhap) AS ho_ten,
                   COALESCE(cd.so_dien_thoai, nv.so_dien_thoai, '') AS so_dien_thoai,
                   COALESCE(cd.email, nv.email, '') AS email,
                   cd.ma_can_ho,
                   nv.ma_nhan_vien_code,
                   nv.chuc_vu
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE {where_sql}
            ORDER BY tk.ma_tai_khoan ASC
            """,
            tuple(params),
        )

    def get_account_detail(self, ma_tai_khoan: int) -> Optional[Dict[str, Any]]:
        """4.2.2 / 4.2.3 / 4.2.4: Chi tiết hồ sơ tài khoản, không bao gồm mật khẩu băm."""
        return self._safe_fetch_one(
            """
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   COALESCE(cd.ho_ten, nv.ho_ten, tk.ten_dang_nhap) AS ho_ten,
                   COALESCE(cd.so_cccd, nv.so_cccd, '') AS so_cccd,
                   COALESCE(cd.so_dien_thoai, nv.so_dien_thoai, '') AS so_dien_thoai,
                   COALESCE(cd.email, nv.email, '') AS email,
                   cd.ma_cu_dan,
                   cd.ma_can_ho,
                   cd.dia_chi,
                   nv.ma_nhan_vien,
                   nv.ma_nhan_vien_code,
                   nv.chuc_vu
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE tk.ma_tai_khoan = %s
            """,
            (int(ma_tai_khoan),),
        )
