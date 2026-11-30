"""Tầng Model & Data Access cho Giám sát Bãi xe 2D/3D (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.6 & 2.6 (Giám sát bãi xe, ô đỗ trống/đang đỗ, bản đồ tổng quan 2D/3D)
Bảng CSDL liên quan: khu_vuc, vi_tri_do, quan_ly_phuong_tien_ra_vao, phan_bo_cho_do, phuong_tien, cu_dan.
Quy tắc:
- Kế thừa BaseRepository từ shared.base.
- 100% Parameterized queries (%s), an toàn và bảo mật.
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from typing import Any, Dict, List, Optional, Sequence

from shared.base import BaseRepository
from shared.constants import SlotStatus


class MonitorRepository(BaseRepository):
    """Kho truy xuất dữ liệu trạng thái ô đỗ, khu vực và xe đang đỗ."""

    def get_active_resident_parkings(
        self,
        ma_khu_vuc: str = "",
        bien_so_xe: str = "",
        ma_loai_xe: str = "",
    ) -> List[Dict[str, Any]]:
        """Truy vấn các xe cư dân đang có mặt trong bãi (dang_trong_bai = TRUE)."""
        rows = self.fetch_all(
            """
            SELECT ql.ma_quan_ly_xe,
                   ql.ma_phuong_tien,
                   COALESCE(v.ma_khu_vuc, ql.ma_khu_vuc_phan_cong) AS ma_khu_vuc,
                   ql.ma_vi_tri_co_dinh AS ma_vi_tri,
                   ql.thoi_gian_vao,
                   pt.bien_so_xe,
                   pt.ma_loai_xe,
                   pt.ten_hang_dong_xe,
                   pt.mau_xe,
                   cd.ho_ten AS ten_chu_xe,
                   cd.ma_can_ho
            FROM quan_ly_phuong_tien_ra_vao ql
            JOIN phuong_tien pt ON pt.ma_phuong_tien = ql.ma_phuong_tien
            JOIN cu_dan cd ON cd.ma_cu_dan = pt.ma_cu_dan
            LEFT JOIN vi_tri_do v ON v.ma_vi_tri = ql.ma_vi_tri_co_dinh
            WHERE ql.dang_trong_bai = TRUE
            ORDER BY ql.thoi_gian_vao DESC NULLS LAST, pt.bien_so_xe ASC
            """
        )
        items: List[Dict[str, Any]] = []
        plate_filter = bien_so_xe.strip().upper()
        zone_filter = ma_khu_vuc.strip().upper()
        type_filter = ma_loai_xe.strip().upper()

        for row in rows:
            if zone_filter and str(row.get("ma_khu_vuc") or "").upper() != zone_filter:
                continue
            if type_filter and str(row.get("ma_loai_xe") or "").upper() != type_filter:
                continue
            if plate_filter and plate_filter not in str(row.get("bien_so_xe") or "").upper():
                continue
            items.append(
                {
                    "ma_luot_gui": f"CD-{row.get('ma_quan_ly_xe')}",
                    "loai_khach": "cu_dan",
                    "bien_so_xe": row.get("bien_so_xe") or "",
                    "ma_loai_xe": row.get("ma_loai_xe") or "",
                    "ma_khu_vuc": row.get("ma_khu_vuc") or "",
                    "ma_vi_tri": row.get("ma_vi_tri") or "",
                    "thoi_gian_vao": str(row.get("thoi_gian_vao") or ""),
                    "ten_chu_xe": row.get("ten_chu_xe") or "",
                    "ma_can_ho": row.get("ma_can_ho") or "",
                    "ten_hang_dong_xe": row.get("ten_hang_dong_xe") or "",
                }
            )
        return items

    def count_active_resident_parkings(self) -> int:
        """Đếm tổng số xe cư dân đang có mặt trong bãi."""
        row = self.fetch_one(
            "SELECT COUNT(*) AS so_luong FROM quan_ly_phuong_tien_ra_vao WHERE dang_trong_bai = TRUE"
        )
        return int((row or {}).get("so_luong") or 0)

    def get_available_slots(
        self,
        ma_khu_vuc: str = "",
        include_allocated: bool = False,
    ) -> List[Dict[str, Any]]:
        """Truy vấn danh sách các vị trí đỗ đang trống (hoặc đã phân chỗ nhưng chưa đỗ)."""
        allowed_statuses = (
            [SlotStatus.TRONG.value, SlotStatus.DA_PHAN_CHO.value]
            if include_allocated
            else [SlotStatus.TRONG.value]
        )
        placeholders = ", ".join(["%s"] * len(allowed_statuses))
        conditions = [f"v.trang_thai_vi_tri IN ({placeholders})"]
        params: List[Any] = list(allowed_statuses)

        if ma_khu_vuc:
            conditions.append("v.ma_khu_vuc = %s")
            params.append(ma_khu_vuc.strip().upper())

        where_sql = " AND ".join(conditions)
        return self.fetch_all(
            f"""
            SELECT v.ma_vi_tri,
                   v.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   v.ten_vi_tri,
                   v.nhom_vi_tri,
                   v.trang_thai_vi_tri,
                   v.thoi_gian_cap_nhat
            FROM vi_tri_do v
            JOIN khu_vuc kv ON kv.ma_khu_vuc = v.ma_khu_vuc
            WHERE {where_sql}
            ORDER BY v.ma_khu_vuc ASC, v.ma_vi_tri ASC
            """,
            params,
        )

    def get_all_zones(self) -> List[Dict[str, Any]]:
        """Lấy thông tin danh mục toàn bộ khu vực đỗ xe."""
        return self.fetch_all(
            """
            SELECT ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho,
                   so_xe_dang_gui, trang_thai_khu_vuc, ly_do_ngung
            FROM khu_vuc
            ORDER BY ma_khu_vuc ASC
            """
        )

    def get_raw_slots(
        self, ma_khu_vuc: str = "", status_filter: str = ""
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách các ô đỗ để tổng hợp bản đồ 2D/3D."""
        conditions = ["1=1"]
        params: List[Any] = []
        if ma_khu_vuc:
            conditions.append("v.ma_khu_vuc = %s")
            params.append(ma_khu_vuc.strip().upper())
        if status_filter:
            conditions.append("v.trang_thai_vi_tri = %s")
            params.append(status_filter.strip())

        return self.fetch_all(
            f"""
            SELECT v.ma_vi_tri,
                   v.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   v.ten_vi_tri,
                   v.nhom_vi_tri,
                   v.trang_thai_vi_tri,
                   v.ly_do_ngung,
                   v.thoi_gian_cap_nhat
            FROM vi_tri_do v
            JOIN khu_vuc kv ON kv.ma_khu_vuc = v.ma_khu_vuc
            WHERE {" AND ".join(conditions)}
            ORDER BY v.ma_khu_vuc ASC, v.ma_vi_tri ASC
            """,
            params,
        )

    def get_allocated_slots(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các ô đỗ đã được phân bổ hiệu lực cho căn hộ."""
        return self.fetch_all(
            """
            SELECT pb.ma_vi_tri,
                   pb.ma_can_ho,
                   pb.loai_cho_cap,
                   pt.bien_so_xe,
                   cd.ho_ten AS ten_chu_xe
            FROM phan_bo_cho_do pb
            LEFT JOIN quan_ly_phuong_tien_ra_vao ql ON ql.ma_vi_tri_co_dinh = pb.ma_vi_tri
            LEFT JOIN phuong_tien pt ON pt.ma_phuong_tien = ql.ma_phuong_tien
            LEFT JOIN cu_dan cd ON cd.ma_cu_dan = pt.ma_cu_dan
            WHERE pb.trang_thai_su_dung = 'dang_hieu_luc'
            """
        )

    def get_slot_stats(self) -> List[Dict[str, Any]]:
        """Thống kê số lượng ô đỗ theo từng trạng thái."""
        return self.fetch_all(
            """
            SELECT trang_thai_vi_tri, COUNT(*) AS so_luong
            FROM vi_tri_do
            GROUP BY trang_thai_vi_tri
            """
        )
