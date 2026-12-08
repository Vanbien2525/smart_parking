"""Định dạng bản xem trước của gói TCP cho cửa sổ Server và tệp TXT."""

from datetime import datetime
from typing import Any

from modules.core_network.server.services.packet_summary import embedded_file
from modules.core_network.shared.protocol import Actions


def endpoint_text(host: str, port: int | None) -> str:
    if not host:
        return "—"
    if port is None:
        return host
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def timestamp_text(value: str | datetime | None) -> str:
    if isinstance(value, datetime):
        return value.strftime("%H:%M:%S %d-%m-%Y")
    text = str(value or "")
    try:
        return datetime.fromisoformat(text).strftime("%H:%M:%S %d-%m-%Y")
    except ValueError:
        return text or "—"


def packet_size_text(size: int) -> str:
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MiB"
    if size >= 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size} B"


def packet_file_lines(packet: dict) -> list[str]:
    lines = []
    for file in packet.get("files") or []:
        size = file["bytes"]
        size_label = packet_size_text(size)
        if size >= 1024:
            size_label += f" ({size:,} B)"
        format_label = file["format"] if file["format"] != "Base64" else "Tệp Base64"
        lines.append(f"{format_label} · {size_label} · {file['field']}")
    return lines


def _redact_saved_files(value: Any, field: str = "") -> Any:
    """Che Base64 đã lưu trong log cũ, kể cả chuỗi xem trước bị cắt ở ký tự thứ 1000."""
    if isinstance(value, dict):
        return {key: _redact_saved_files(item, str(key).casefold()) for key, item in value.items()}
    if isinstance(value, list):
        return [_redact_saved_files(item, field) for item in value]
    if isinstance(value, str) and embedded_file(value.removesuffix("…"), field):
        return "[Đã che]"
    return value


def request_preview(record: dict) -> dict:
    redacted = record.get("action") in (Actions.AUTH_LOGIN, Actions.AUTH_LOGOUT)
    return {
        "request_id": record.get("request_id"),
        "action": record.get("action"),
        "payload": "[Dữ liệu xác thực đã che]" if redacted else _redact_saved_files(record.get("payload")),
    }


def response_preview(record: dict) -> dict:
    redacted = record.get("action") in (Actions.AUTH_LOGIN, Actions.AUTH_LOGOUT)
    preview = {
        "request_id": record.get("request_id"),
        "ok": record.get("ok"),
        "data": "[Dữ liệu xác thực đã che]" if redacted else _redact_saved_files(record.get("response_data")),
    }
    if record.get("error_code"):
        preview["error_code"] = record["error_code"]
    return preview


def response_status(record: dict) -> str:
    if record.get("response_sent") is False:
        status = "Gửi phản hồi thất bại"
    elif record.get("ok") is True:
        status = "Thành công"
    elif record.get("ok") is False:
        status = "Thất bại"
    else:
        status = "Chưa ghi nhận kết quả"
    if record.get("duration_ms") is not None:
        status += f" · {record['duration_ms']:.1f} ms"
    return status
