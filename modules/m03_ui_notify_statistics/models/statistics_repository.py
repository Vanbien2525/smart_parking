"""Tầng Model & Data Access cho Thống kê & Báo cáo Lịch sử (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.8 & 1.9 (Thống kê lượt xe, so sánh cư dân vs vãng lai, doanh thu và tra cứu lịch sử)
Bảng CSDL liên quan: bao_cao_luot_va_thu_phi, giao_dich_thanh_toan, nhan_vien.
Quy tắc:
- Kế thừa BaseRepository từ shared.base.
- 100% Parameterized queries (%s), an toàn và bảo mật.
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from typing import Any, Dict, List, Optional

from shared.base import BaseRepository
from shared.constants import TransactionStatus


class StatisticsRepository(BaseRepository):
    """Kho truy xuất dữ liệu báo cáo thống kê lượt xe, tài chính và nhân sự."""

    def get_turns_from_reports(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
    ) -> List[Dict[str, Any]]:
        """Lấy tổng lượt xe từ bảng bao_cao_luot_va_thu_phi theo ngày."""
        conds = ["1=1"]
        params: List[Any] = []
        if start_date:
            conds.append("ngay_ghi_nhan >= %s")
            params.append(start_date[:10])
        if end_date:
            conds.append("ngay_ghi_nhan <= %s")
            params.append(end_date[:10])
        if ma_khu_vuc:
            conds.append("ma_khu_vuc = %s")
            params.append(ma_khu_vuc.strip().upper())

        return self.fetch_all(
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(so_luot_oto_vang_lai + so_luot_xemay_vang_lai + so_luot_xe_cu_dan), 0) AS tong_luot
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            params,
        )

    def get_resident_vs_visitor_reports(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
    ) -> List[Dict[str, Any]]:
        """Lấy dữ liệu phân loại cư dân và vãng lai từ bảng bao_cao_luot_va_thu_phi."""
        conds = ["1=1"]
        params: List[Any] = []
        if start_date:
            conds.append("ngay_ghi_nhan >= %s")
            params.append(start_date[:10])
        if end_date:
            conds.append("ngay_ghi_nhan <= %s")
            params.append(end_date[:10])
        if ma_khu_vuc:
            conds.append("ma_khu_vuc = %s")
            params.append(ma_khu_vuc.strip().upper())

        return self.fetch_all(
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(so_luot_oto_vang_lai), 0) AS vl_oto,
                   COALESCE(SUM(so_luot_xemay_vang_lai), 0) AS vl_xemay,
                   COALESCE(SUM(so_luot_xe_cu_dan), 0) AS cd_tong
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            params,
        )

    def get_monthly_resident_revenue(
        self,
        start_date: str = "",
        end_date: str = "",
    ) -> List[Dict[str, Any]]:
        """Lấy doanh thu thanh toán phí tháng cư dân từ giao_dich_thanh_toan."""
        tx_conds = ["trang_thai_giao_dich = %s"]
        tx_params: List[Any] = [TransactionStatus.THANH_TOAN_THANH_CONG.value]
        if start_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) >= %s")
            tx_params.append(start_date[:10])
        if end_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) <= %s")
            tx_params.append(end_date[:10])

        return self.fetch_all(
            f"""
            SELECT DATE(thoi_gian_giao_dich) AS ngay_gd,
                   COALESCE(SUM(so_tien_thanh_toan), 0) AS tong_tien
            FROM giao_dich_thanh_toan
            WHERE {" AND ".join(tx_conds)}
            GROUP BY DATE(thoi_gian_giao_dich)
            ORDER BY ngay_gd ASC
            """,
            tx_params,
        )

    def get_visitor_report_revenue(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
    ) -> List[Dict[str, Any]]:
        """Lấy doanh thu thu phí vãng lai từ bảng bao_cao_luot_va_thu_phi."""
        rep_conds = ["1=1"]
        rep_params: List[Any] = []
        if start_date:
            rep_conds.append("ngay_ghi_nhan >= %s")
            rep_params.append(start_date[:10])
        if end_date:
            rep_conds.append("ngay_ghi_nhan <= %s")
            rep_params.append(end_date[:10])
        if ma_khu_vuc:
            rep_conds.append("ma_khu_vuc = %s")
            rep_params.append(ma_khu_vuc.strip().upper())

        return self.fetch_all(
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(tong_tien_thu_vang_lai), 0) AS tien_vang_lai
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(rep_conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            rep_params,
        )

    def get_staff_name(self, ma_nhan_vien: int) -> str:
        """Lấy họ tên nhân viên phục vụ hiển thị lịch sử vào/ra."""
        row = self.fetch_one(
            "SELECT ho_ten FROM nhan_vien WHERE ma_nhan_vien = %s",
            (int(ma_nhan_vien),),
        )
        return str((row or {}).get("ho_ten") or "")
