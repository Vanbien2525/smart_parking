"""Hệ thống ghi và truy vấn nhật ký JSONL theo ngày (append-only, thread-safe)."""

import json
import math
import threading
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from itertools import islice
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from modules.core_network.server.models.session_manager import ClientSession
from modules.core_network.server.services.packet_summary import embedded_file
from modules.core_network.shared.constants import AuthResults, LogLevels

VALID_LOG_TYPES = ("auth", "audit", "error", "parking_history", "activity")
_LOG_BACKLOG_LIMIT = 300
SENSITIVE_FIELDS = ("mat_khau", "password", "otp", "token", "secret", "base64", "_b64", "anh_dai_dien", "dia_chi",
                    "cccd", "cmnd")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _to_date(value: Optional[Union[str, date, datetime]]) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _activity_preview(value: Any, depth: int = 0, field: str = "") -> Any:
    """Tạo bản sao JSON gọn để ghi nhật ký, che trường xác thực và ảnh nhúng."""
    if isinstance(value, str):
        if field and embedded_file(value, field):
            return "[Đã che]"
        if value.startswith("data:") and ";base64," in value[:120]:
            return "[Ảnh Base64]"
        return value if len(value) <= 1000 else value[:1000] + "…"
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if depth >= 6 and isinstance(value, (dict, list, tuple)):
        return {"so_muc": len(value), "rut_gon": True}
    if isinstance(value, dict):
        preview = {}
        for key, item in islice(value.items(), 40):
            child_field = str(key).casefold()
            if child_field in ("xac_nhan", "authorization", "api_key") or any(
                term in child_field for term in SENSITIVE_FIELDS
            ):
                preview[str(key)[:120]] = "[Đã che]"
            else:
                preview[str(key)[:120]] = _activity_preview(item, depth + 1, child_field)
        if len(value) > 40:
            preview["_so_truong_con_lai"] = len(value) - 40
        return preview
    if isinstance(value, (list, tuple)):
        if len(value) > 12:
            return {"so_muc": len(value), "rut_gon": True}
        return [_activity_preview(item, depth + 1, field) for item in value]
    return value


class FileLogger:
    """Quản lý ghi và truy vấn log `.jsonl` theo ngày trong `storage/logs/`."""

    def __init__(self, logs_dir: Union[str, Path]) -> None:
        self.logs_dir = Path(logs_dir)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._request_fields: ContextVar[tuple[Dict[str, Any], set[str]] | None] = ContextVar(
            "log_request_fields", default=None,
        )
        self._pending_records: deque[tuple[str, str]] = deque(maxlen=_LOG_BACKLOG_LIMIT)

    @contextmanager
    def request_context(self, session: ClientSession, action: str = "", request_id: str = ""):
        fields = {
            "ip_address": session.ip_address,
            "ma_tai_khoan": session.ma_tai_khoan,
            "ten_dang_nhap": session.ten_dang_nhap,
            "vai_tro": session.vai_tro,
            "ho_ten": session.ho_ten,
            "action": action,
            "request_id": request_id[:120],
        }
        written: set[str] = set()
        token = self._request_fields.set((fields, written))
        try:
            yield written
        finally:
            self._request_fields.reset(token)

    def _get_log_file(self, log_type: str, log_date: Optional[date] = None) -> Path:
        if log_type not in VALID_LOG_TYPES:
            raise ValueError(f"Loại log không hợp lệ: {log_type}")
        day_str = (log_date or datetime.now().date()).isoformat()
        return self.logs_dir / f"{log_type}_{day_str}.jsonl"

    def _append_record(self, log_type: str, record: Dict[str, Any]) -> Dict[str, Any]:
        entry = {"timestamp": record.get("timestamp") or _now_iso(), **record}
        request = self._request_fields.get()
        if request and log_type in ("auth", "audit", "error"):
            context, _ = request
            if log_type == "audit":
                same_actor = record.get("ma_tai_khoan") == context.get("ma_tai_khoan")
                context = {**context, "ho_ten": context["ho_ten"] if same_actor else None}
            elif log_type == "auth":
                context = {"request_id": context["request_id"]}
            entry = {**{key: value for key, value in context.items() if value is not None and value != ""}, **entry}
        entry.setdefault("timestamp", _now_iso())
        line = json.dumps(entry, ensure_ascii=False, default=str)
        line = line.encode("utf-8", errors="backslashreplace").decode("utf-8")
        target_date = _to_date(entry["timestamp"]) or datetime.now().date()
        file_path = self._get_log_file(log_type, target_date)
        with self._lock:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with file_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            self._pending_records.append((log_type, line))
        if request:
            request[1].add(log_type)
        return entry

    def log_activity(self, event: str, **fields: Any) -> None:
        """Ghi vòng đời TCP và kết quả xử lý yêu cầu của Client."""
        for key in ("payload", "response_data"):
            if key in fields:
                preview = _activity_preview(fields[key])
                if len(json.dumps(preview, ensure_ascii=False, default=str)) > 16_000:
                    preview = {"rut_gon": True}
                fields[key] = preview
        self._append_record("activity", {"event": event, **fields})

    def enable_live_monitor(self) -> None:
        """Giữ mọi bản ghi chờ cho đến khi cửa sổ theo dõi đọc chúng."""
        with self._lock:
            if self._pending_records.maxlen is not None:
                self._pending_records = deque(self._pending_records)

    def take_pending_records(self) -> deque[tuple[str, str]]:
        """Chuyển các bản ghi mới sang cửa sổ mà không giữ khóa khi dựng bảng."""
        with self._lock:
            records = self._pending_records
            self._pending_records = deque(maxlen=records.maxlen)
            return records

    def log_auth(
        self,
        ten_dang_nhap: str,
        ket_qua: str = AuthResults.THANH_CONG,
        ma_tai_khoan: Optional[int] = None,
        vai_tro: Optional[str] = None,
        ip_address: str = "",
        ly_do: str = "",
        timestamp: Optional[str] = None,
        *,
        ho_ten: Optional[str] = None,
        loai_thao_tac: str = "DANG_NHAP",
    ) -> Dict[str, Any]:
        """Ghi log đăng nhập (auth_YYYY-MM-DD.jsonl) phục vụ 4.4.2 và 4.2.2."""
        return self._append_record(
            "auth",
            {
                "timestamp": timestamp or _now_iso(),
                "ma_tai_khoan": ma_tai_khoan,
                "ten_dang_nhap": ten_dang_nhap,
                "vai_tro": vai_tro,
                "ip_address": ip_address,
                "ho_ten": ho_ten,
                "loai_thao_tac": loai_thao_tac,
                "ket_qua": str(ket_qua),
                "ly_do": ly_do,
            },
        )

    def log_audit(
        self,
        ma_tai_khoan: Optional[int],
        ten_dang_nhap: str,
        vai_tro: str,
        loai_thao_tac: str,
        doi_tuong: str,
        ma_doi_tuong: Any = None,
        gia_tri_cu: Any = None,
        gia_tri_moi: Any = None,
        timestamp: Optional[str] = None,
        *,
        ket_qua: str | None = None,
        noi_dung: str | None = None,
        muc_do: str | None = None,
    ) -> Dict[str, Any]:
        """Ghi log thao tác nghiệp vụ (audit_YYYY-MM-DD.jsonl) phục vụ 4.4.1 và 4.2.5."""
        return self._append_record(
            "audit",
            {
                "timestamp": timestamp or _now_iso(),
                "ma_tai_khoan": ma_tai_khoan,
                "ten_dang_nhap": ten_dang_nhap,
                "vai_tro": vai_tro,
                "loai_thao_tac": loai_thao_tac,
                "doi_tuong": doi_tuong,
                "ma_doi_tuong": ma_doi_tuong,
                "gia_tri_cu": gia_tri_cu,
                "gia_tri_moi": gia_tri_moi,
                **{key: value for key, value in (("ket_qua", ket_qua), ("noi_dung", noi_dung), ("muc_do", muc_do))
                   if value is not None},
            },
        )

    def log_error(
        self,
        noi_dung: str,
        muc_do: str = LogLevels.ERROR,
        nguon: str = "server",
        ma_loi: str = "ERR_INTERNAL",
        chi_tiet: Any = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ghi log lỗi & cảnh báo hệ thống (error_YYYY-MM-DD.jsonl) phục vụ 4.4.3 và 1.1.4."""
        return self._append_record(
            "error",
            {
                "timestamp": timestamp or _now_iso(),
                "muc_do": str(muc_do),
                "nguon": nguon,
                "ma_loi": ma_loi,
                "noi_dung": noi_dung,
                "chi_tiet": chi_tiet,
            },
        )

    def log_parking_history(
        self,
        ma_luot_gui: str,
        loai_khach: str,
        bien_so_xe: str,
        ma_loai_xe: str,
        ma_khu_vuc: Optional[str] = None,
        ma_vi_tri: Optional[str] = None,
        thoi_gian_vao: Optional[str] = None,
        thoi_gian_ra: Optional[str] = None,
        anh_vao: Optional[str] = None,
        anh_ra: Optional[str] = None,
        tien_thu: float = 0,
        ma_nhan_vien_vao: Optional[int] = None,
        ma_nhan_vien_ra: Optional[int] = None,
        trang_thai: str = "dang_gui",
        extra: Optional[Dict[str, Any]] = None,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Ghi lịch sử xe vào/ra bãi (parking_history_YYYY-MM-DD.jsonl)."""
        payload: Dict[str, Any] = {
            "timestamp": timestamp or _now_iso(),
            "ma_luot_gui": ma_luot_gui,
            "loai_khach": loai_khach,
            "bien_so_xe": bien_so_xe,
            "ma_loai_xe": ma_loai_xe,
            "ma_khu_vuc": ma_khu_vuc,
            "ma_vi_tri": ma_vi_tri,
            "thoi_gian_vao": thoi_gian_vao,
            "thoi_gian_ra": thoi_gian_ra,
            "anh_vao": anh_vao,
            "anh_ra": anh_ra,
            "tien_thu": tien_thu,
            "ma_nhan_vien_vao": ma_nhan_vien_vao,
            "ma_nhan_vien_ra": ma_nhan_vien_ra,
            "trang_thai": trang_thai,
        }
        if extra:
            payload.update(extra)
        return self._append_record("parking_history", payload)

    def _matches_filters(self, record: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        for key, expected in filters.items():
            if expected is None or expected == "":
                continue
            if key == "keyword":
                kw = str(expected).strip().lower()
                haystack = json.dumps(record, ensure_ascii=False, default=str).lower()
                if kw not in haystack:
                    return False
                continue

            if key == "bien_so_chinh_xac":
                if str(record.get("bien_so_xe") or "").strip().upper() != str(expected).strip().upper():
                    return False
                continue

            actual = record.get(key)
            if actual is None:
                return False

            if key in ("ten_dang_nhap", "bien_so_xe", "loai_thao_tac", "nguon", "ma_loi"):
                if str(expected).strip().lower() not in str(actual).lower():
                    return False
            elif str(actual) != str(expected):
                return False
        return True

    def query_logs(
        self,
        log_type: str,
        start_date: Optional[Union[str, date, datetime]] = None,
        end_date: Optional[Union[str, date, datetime]] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 200,
        *, distinct_by: Optional[str] = None, predicate: Optional[Callable[[Dict[str, Any]], bool]] = None,
    ) -> List[Dict[str, Any]]:
        """Truy vấn log `.jsonl` theo loại, khoảng ngày và bộ lọc; trả về mới nhất trước."""
        if log_type not in VALID_LOG_TYPES:
            raise ValueError(f"Loại log không hợp lệ: {log_type}")

        start_d = _to_date(start_date)
        end_d = _to_date(end_date)
        active_filters = filters or {}

        with self._lock:
            files = sorted(self.logs_dir.glob(f"{log_type}_*.jsonl"), reverse=True)

        results: List[Dict[str, Any]] = []
        seen = set()
        for file_path in files:
            date_part = file_path.stem.replace(f"{log_type}_", "", 1)
            file_date = _to_date(date_part)
            if file_date is not None:
                if start_d is not None and file_date < start_d:
                    continue
                if end_d is not None and file_date > end_d:
                    continue

            with self._lock:
                if not file_path.exists():
                    continue
                lines = file_path.read_text(encoding="utf-8").splitlines()

            for raw_line in reversed(lines):
                raw_line = raw_line.strip()
                if not raw_line:
                    continue
                try:
                    record = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(record, dict):
                    continue
                if active_filters and not self._matches_filters(record, active_filters):
                    continue
                if predicate is not None and not predicate(record):
                    continue
                if distinct_by and record.get(distinct_by):
                    value = record[distinct_by]
                    if value in seen:
                        continue
                    seen.add(value)
                results.append(record)
                if limit > 0 and len(results) >= limit:
                    return results

        return results

    def records_for_export(self) -> List[Dict[str, Any]]:
        """Đọc toàn bộ nhật ký đã lưu, kể cả các phiên Server trước."""
        with self._lock:
            records = [
                {**record, "log_type": log_type}
                for log_type in VALID_LOG_TYPES
                for record in reversed(self.query_logs(log_type, limit=0))
            ]
        records.sort(key=lambda record: str(record.get("timestamp") or ""))
        return records

    def get_last_login_for_account(self, ma_tai_khoan: int) -> Optional[Dict[str, Any]]:
        """Lấy lần đăng nhập thành công gần nhất, tương thích nhật ký cũ."""
        def is_login(record: Dict[str, Any]) -> bool:
            action = record.get("loai_thao_tac")
            if action:
                return action == "DANG_NHAP"
            return str(record.get("ly_do") or "").strip().casefold() not in ("đăng xuất", "dang xuat")

        rows = self.query_logs(
            "auth",
            filters={"ma_tai_khoan": ma_tai_khoan, "ket_qua": AuthResults.THANH_CONG.value},
            limit=1,
            predicate=is_login,
        )
        return rows[0] if rows else None
