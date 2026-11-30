"""Tầng Model & Data Access cho Module M03 — Thông báo & Cảnh báo Khẩn cấp.

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: Workflow 01 (1.10, 2.7, 3.6)
Bảng CSDL liên quan: thong_bao, nguoi_nhan_thong_bao, tai_khoan, nhan_vien, cu_dan.
Quy tắc:
- Kế thừa BaseRepository từ shared.base.
- 100% Parameterized queries (%s), bảo vệ an toàn ACID.
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from typing import Any, Dict, List, Optional, Sequence

from shared.base import BaseRepository
from shared.constants import (
    AccountStatus,
    NotifyAckStatus,
    NotifyRecipientGroups,
    Roles,
)


class NotificationRepository(BaseRepository):
    """Kho truy xuất dữ liệu thông báo và người nhận trong PostgreSQL."""

    def resolve_sender_nhan_vien_id(self, ma_tai_khoan: int) -> Optional[int]:
        """Truy vấn ma_nhan_vien từ ma_tai_khoan nếu session chưa có sẵn."""
        row = self.fetch_one(
            "SELECT ma_nhan_vien FROM nhan_vien WHERE ma_tai_khoan = %s",
            (int(ma_tai_khoan),),
        )
        if row and row.get("ma_nhan_vien") is not None:
            return int(row["ma_nhan_vien"])
        return None

    def fetch_target_accounts(
        self,
        nhom_nguoi_nhan: str,
        ma_tai_khoan_ca_nhan: Optional[int] = None,
        sender_account_id: Optional[int] = None,
        db_conn: Optional[Any] = None,
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách tài khoản hợp lệ dựa theo nhóm người nhận."""
        conn = db_conn or self.db
        if nhom_nguoi_nhan == NotifyRecipientGroups.CA_NHAN.value:
            return conn.fetch_all(
                """
                SELECT ma_tai_khoan, ten_dang_nhap, vai_tro
                FROM tai_khoan
                WHERE ma_tai_khoan = %s AND trang_thai = %s
                """,
                (ma_tai_khoan_ca_nhan, AccountStatus.HOAT_DONG.value),
            )
        if nhom_nguoi_nhan == NotifyRecipientGroups.CU_DAN.value:
            return conn.fetch_all(
                """
                SELECT ma_tai_khoan, ten_dang_nhap, vai_tro
                FROM tai_khoan
                WHERE vai_tro = %s AND trang_thai = %s
                ORDER BY ma_tai_khoan ASC
                """,
                (Roles.CU_DAN.value, AccountStatus.HOAT_DONG.value),
            )
        if nhom_nguoi_nhan == NotifyRecipientGroups.NHAN_VIEN.value:
            return conn.fetch_all(
                """
                SELECT ma_tai_khoan, ten_dang_nhap, vai_tro
                FROM tai_khoan
                WHERE vai_tro = %s AND trang_thai = %s
                ORDER BY ma_tai_khoan ASC
                """,
                (Roles.NHAN_VIEN.value, AccountStatus.HOAT_DONG.value),
            )
        # tat_ca: toàn bộ tài khoản đang hoạt động (trừ chính người gửi nếu có tài khoản khác)
        rows = conn.fetch_all(
            """
            SELECT ma_tai_khoan, ten_dang_nhap, vai_tro
            FROM tai_khoan
            WHERE trang_thai = %s
            ORDER BY ma_tai_khoan ASC
            """,
            (AccountStatus.HOAT_DONG.value,),
        )
        if sender_account_id is not None:
            filtered = [r for r in rows if int(r["ma_tai_khoan"]) != int(sender_account_id)]
            if filtered:
                return filtered
        return rows

    def insert_notification(
        self,
        ma_nguoi_gui: int,
        tieu_de: str,
        noi_dung: str,
        loai_thong_bao: str,
        muc_do: str,
        nhom_nguoi_nhan: str,
        db_conn: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Tạo bản ghi thông báo mới vào bảng thong_bao."""
        conn = db_conn or self.db
        row = conn.execute_returning(
            """
            INSERT INTO thong_bao (
                ma_nguoi_gui, tieu_de, noi_dung, loai_thong_bao, muc_do, nhom_nguoi_nhan, thoi_gian_gui
            ) VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
            RETURNING ma_thong_bao, ma_nguoi_gui, tieu_de, noi_dung, loai_thong_bao, muc_do, nhom_nguoi_nhan, thoi_gian_gui
            """,
            (ma_nguoi_gui, tieu_de, noi_dung, loai_thong_bao, muc_do, nhom_nguoi_nhan),
        )
        return row or {}

    def insert_recipient(
        self,
        ma_thong_bao: int,
        ma_tai_khoan_nhan: int,
        trang_thai_gui: str,
        trang_thai_tiep_nhan: str,
        db_conn: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Ghi nhận người nhận thông báo vào bảng nguoi_nhan_thong_bao."""
        conn = db_conn or self.db
        row = conn.execute_returning(
            """
            INSERT INTO nguoi_nhan_thong_bao (
                ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui, so_lan_gui_lai,
                trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            ) VALUES (%s, %s, %s, 0, %s, FALSE, NULL)
            RETURNING ma_tiep_nhan, ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui,
                      so_lan_gui_lai, trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            """,
            (ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui, trang_thai_tiep_nhan),
        )
        return row or {}

    def get_notification_by_id(
        self, ma_thong_bao: int, db_conn: Optional[Any] = None
    ) -> Optional[Dict[str, Any]]:
        """Lấy thông tin chi tiết một thông báo theo ID."""
        conn = db_conn or self.db
        return conn.fetch_one(
            """
            SELECT ma_thong_bao, ma_nguoi_gui, tieu_de, noi_dung, loai_thong_bao,
                   muc_do, nhom_nguoi_nhan, thoi_gian_gui
            FROM thong_bao
            WHERE ma_thong_bao = %s
            """,
            (int(ma_thong_bao),),
        )

    def get_recipients_by_notification(
        self, ma_thong_bao: int, db_conn: Optional[Any] = None
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách người nhận của một thông báo."""
        conn = db_conn or self.db
        return conn.fetch_all(
            """
            SELECT ma_tiep_nhan, ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui,
                   so_lan_gui_lai, trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            FROM nguoi_nhan_thong_bao
            WHERE ma_thong_bao = %s
            ORDER BY ma_tiep_nhan ASC
            """,
            (int(ma_thong_bao),),
        )

    def update_recipient_retry(
        self,
        ma_tiep_nhan: int,
        new_send_status: str,
        db_conn: Optional[Any] = None,
    ) -> Optional[Dict[str, Any]]:
        """Cập nhật trạng thái gửi lại và tăng biến đếm so_lan_gui_lai."""
        conn = db_conn or self.db
        return conn.execute_returning(
            """
            UPDATE nguoi_nhan_thong_bao
            SET so_lan_gui_lai = so_lan_gui_lai + 1,
                trang_thai_gui = %s
            WHERE ma_tiep_nhan = %s
            RETURNING ma_tiep_nhan, ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui,
                      so_lan_gui_lai, trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            """,
            (new_send_status, int(ma_tiep_nhan)),
        )

    def list_sent_notifications(
        self, where_sql: str = "1=1", params: Sequence[Any] = ()
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách các thông báo đã phát hành theo bộ lọc."""
        return self.fetch_all(
            f"""
            SELECT tb.ma_thong_bao,
                   tb.ma_nguoi_gui,
                   COALESCE(nv.ho_ten, 'Ban Quản Lý') AS ten_nguoi_gui,
                   tb.tieu_de,
                   tb.noi_dung,
                   tb.loai_thong_bao,
                   tb.muc_do,
                   tb.nhom_nguoi_nhan,
                   tb.thoi_gian_gui
            FROM thong_bao tb
            LEFT JOIN nhan_vien nv ON nv.ma_nhan_vien = tb.ma_nguoi_gui
            WHERE {where_sql}
            ORDER BY tb.thoi_gian_gui DESC, tb.ma_thong_bao DESC
            """,
            params,
        )

    def get_all_recipients_detail(self) -> List[Dict[str, Any]]:
        """Lấy toàn bộ thông tin chi tiết người nhận phục vụ tổng hợp thống kê phát hành."""
        return self.fetch_all(
            """
            SELECT nn.ma_tiep_nhan,
                   nn.ma_thong_bao,
                   nn.ma_tai_khoan_nhan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   COALESCE(cd.ho_ten, nv.ho_ten, tk.ten_dang_nhap) AS ho_ten_nhan,
                   nn.trang_thai_gui,
                   nn.so_lan_gui_lai,
                   nn.trang_thai_tiep_nhan,
                   nn.da_doc,
                   nn.thoi_gian_tiep_nhan
            FROM nguoi_nhan_thong_bao nn
            JOIN tai_khoan tk ON tk.ma_tai_khoan = nn.ma_tai_khoan_nhan
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            ORDER BY nn.ma_tiep_nhan ASC
            """
        )

    def auto_ack_inbox(self, ma_tai_khoan: int, db_conn: Optional[Any] = None) -> int:
        """Tự động chuyển trạng thái chua_tiep_nhan thành da_tiep_nhan khi người dùng mở hộp thư."""
        conn = db_conn or self.db
        return conn.execute(
            """
            UPDATE nguoi_nhan_thong_bao
            SET trang_thai_tiep_nhan = %s,
                thoi_gian_tiep_nhan = COALESCE(thoi_gian_tiep_nhan, CURRENT_TIMESTAMP)
            WHERE ma_tai_khoan_nhan = %s
              AND trang_thai_tiep_nhan = %s
            """,
            (
                NotifyAckStatus.DA_TIEP_NHAN.value,
                int(ma_tai_khoan),
                NotifyAckStatus.CHUA_TIEP_NHAN.value,
            ),
        )

    def get_user_inbox(
        self, ma_tai_khoan: int, db_conn: Optional[Any] = None
    ) -> List[Dict[str, Any]]:
        """Lấy toàn bộ danh sách thông báo gửi tới tài khoản hiện tại."""
        conn = db_conn or self.db
        return conn.fetch_all(
            """
            SELECT nn.ma_tiep_nhan,
                   nn.ma_thong_bao,
                   nn.ma_tai_khoan_nhan,
                   nn.trang_thai_gui,
                   nn.so_lan_gui_lai,
                   nn.trang_thai_tiep_nhan,
                   nn.da_doc,
                   nn.thoi_gian_tiep_nhan,
                   tb.tieu_de,
                   tb.noi_dung,
                   tb.loai_thong_bao,
                   tb.muc_do,
                   tb.nhom_nguoi_nhan,
                   tb.thoi_gian_gui,
                   COALESCE(nv.ho_ten, 'Ban Quản Lý') AS ten_nguoi_gui
            FROM nguoi_nhan_thong_bao nn
            JOIN thong_bao tb ON tb.ma_thong_bao = nn.ma_thong_bao
            LEFT JOIN nhan_vien nv ON nv.ma_nhan_vien = tb.ma_nguoi_gui
            WHERE nn.ma_tai_khoan_nhan = %s
            ORDER BY
                (CASE WHEN tb.loai_thong_bao = 'khan_cap' OR tb.muc_do = 'khan_cap' THEN 0 ELSE 1 END) ASC,
                (CASE WHEN nn.da_doc = FALSE THEN 0 ELSE 1 END) ASC,
                tb.thoi_gian_gui DESC,
                nn.ma_tiep_nhan DESC
            """,
            (int(ma_tai_khoan),),
        )

    def get_user_notification_detail(
        self, ma_thong_bao: int, ma_tai_khoan: int
    ) -> Optional[Dict[str, Any]]:
        """Lấy chi tiết một thông báo thuộc sở hữu của người dùng hiện tại."""
        return self.fetch_one(
            """
            SELECT nn.ma_tiep_nhan,
                   nn.ma_thong_bao,
                   nn.ma_tai_khoan_nhan,
                   nn.trang_thai_gui,
                   nn.so_lan_gui_lai,
                   nn.trang_thai_tiep_nhan,
                   nn.da_doc,
                   nn.thoi_gian_tiep_nhan,
                   tb.tieu_de,
                   tb.noi_dung,
                   tb.loai_thong_bao,
                   tb.muc_do,
                   tb.nhom_nguoi_nhan,
                   tb.thoi_gian_gui,
                   COALESCE(nv.ho_ten, 'Ban Quản Lý') AS ten_nguoi_gui
            FROM nguoi_nhan_thong_bao nn
            JOIN thong_bao tb ON tb.ma_thong_bao = nn.ma_thong_bao
            LEFT JOIN nhan_vien nv ON nv.ma_nhan_vien = tb.ma_nguoi_gui
            WHERE nn.ma_thong_bao = %s AND nn.ma_tai_khoan_nhan = %s
            """,
            (int(ma_thong_bao), int(ma_tai_khoan)),
        )

    def mark_as_read(
        self, ma_thong_bao: int, ma_tai_khoan: int
    ) -> Optional[Dict[str, Any]]:
        """Đánh dấu một thông báo đã đọc và đã tiếp nhận."""
        return self.execute_returning(
            """
            UPDATE nguoi_nhan_thong_bao
            SET da_doc = TRUE,
                trang_thai_tiep_nhan = %s,
                thoi_gian_tiep_nhan = COALESCE(thoi_gian_tiep_nhan, CURRENT_TIMESTAMP)
            WHERE ma_thong_bao = %s AND ma_tai_khoan_nhan = %s
            RETURNING ma_tiep_nhan, ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui,
                      so_lan_gui_lai, trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            """,
            (NotifyAckStatus.DA_TIEP_NHAN.value, int(ma_thong_bao), int(ma_tai_khoan)),
        )

    def mark_all_as_read(self, ma_tai_khoan: int) -> int:
        """Đánh dấu tất cả thông báo chưa đọc của tài khoản thành đã đọc."""
        return self.execute(
            """
            UPDATE nguoi_nhan_thong_bao
            SET da_doc = TRUE,
                trang_thai_tiep_nhan = %s,
                thoi_gian_tiep_nhan = COALESCE(thoi_gian_tiep_nhan, CURRENT_TIMESTAMP)
            WHERE ma_tai_khoan_nhan = %s AND da_doc = FALSE
            """,
            (NotifyAckStatus.DA_TIEP_NHAN.value, int(ma_tai_khoan)),
        )

    def ack_emergency(
        self, ma_thong_bao: int, ma_tai_khoan: int
    ) -> Optional[Dict[str, Any]]:
        """Xác nhận đã tiếp nhận thông báo khẩn cấp (ACK Workflow 01)."""
        return self.execute_returning(
            """
            UPDATE nguoi_nhan_thong_bao
            SET trang_thai_tiep_nhan = %s,
                thoi_gian_tiep_nhan = COALESCE(thoi_gian_tiep_nhan, CURRENT_TIMESTAMP)
            WHERE ma_thong_bao = %s AND ma_tai_khoan_nhan = %s
            RETURNING ma_tiep_nhan, ma_thong_bao, ma_tai_khoan_nhan, trang_thai_gui,
                      so_lan_gui_lai, trang_thai_tiep_nhan, da_doc, thoi_gian_tiep_nhan
            """,
            (NotifyAckStatus.DA_TIEP_NHAN.value, int(ma_thong_bao), int(ma_tai_khoan)),
        )
