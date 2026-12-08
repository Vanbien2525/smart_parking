"""Xuất lịch sử TCP và sự kiện Server thành văn bản UTF-8 dễ đọc."""

import json
from collections.abc import Iterator
from datetime import datetime
from textwrap import indent

from modules.core_network.shared.admin_logs import log_action_label
from server.packet_format import (
    endpoint_text, packet_file_lines, packet_size_text, request_preview, response_preview, response_status,
    timestamp_text,
)


_STEPS = {
    "request_received": "Nhận gói",
    "request_processing": "Xử lý",
    "client_request": "Phản hồi",
}
_ACTIVITY_LABELS = {
    "client_connected": "Client đã kết nối",
    "client_disconnected": "Client đã ngắt kết nối",
    "frame_rejected": "Khung tin TCP bị từ chối",
}
_EVENT_LABELS = {
    "auth": "Xác thực",
    "audit": "Thao tác nghiệp vụ",
    "error": "Nhật ký hệ thống",
    "parking_history": "Lịch sử bãi xe",
}
_SEPARATOR = "─" * 72


def _group_records(records: list[dict]) -> tuple[list[dict], list[dict]]:
    exchanges = []
    events = []
    tracked = {}
    legacy_open = {}
    for record in records:
        step = record.get("event")
        if record.get("log_type") != "activity" or step not in _STEPS:
            events.append(record)
            continue

        if exchange_id := record.get("exchange_id"):
            exchange = tracked.get(exchange_id)
            if exchange is None:
                exchange = tracked[exchange_id] = {}
                exchanges.append(exchange)
        else:
            # Bản ghi cũ dùng mã yêu cầu của Client. Một mã có thể được dùng lại sau khi phản hồi.
            peer = record.get("session_id") or (record.get("ip_address"), record.get("port"))
            key = (peer, record.get("request_id"), record.get("action"))
            exchange = legacy_open.get(key)
            if exchange is None or step in exchange:
                exchange = legacy_open[key] = {}
                exchanges.append(exchange)
            if step == "client_request":
                legacy_open.pop(key)
        exchange[step] = record
    return exchanges, events


def _peer(record: dict) -> str:
    return endpoint_text(str(record.get("ip_address") or ""), record.get("port"))


def _packet_lines(packet: dict) -> list[str]:
    lines = []
    if (wire_bytes := packet.get("wire_bytes")) is not None:
        lines.append(f"  Dung lượng gói TCP · {packet_size_text(wire_bytes)}")
    files = packet_file_lines(packet)
    if files:
        lines.append("  Tệp đính kèm")
        lines.extend(f"    {file}" for file in files)
    return lines


def _json_preview(document: dict) -> str:
    return indent(json.dumps(document, ensure_ascii=False, indent=2), "    ")


def _exchange_lines(exchange: dict) -> list[str]:
    inbound = exchange.get("request_received")
    outbound = exchange.get("client_request")
    identity = inbound or outbound or exchange["request_processing"]
    action = identity.get("action") or "—"
    lines = [_SEPARATOR, f"Yêu cầu · {action}", f"Socket Client · {_peer(identity)}"]
    if request_id := identity.get("request_id"):
        lines.append(f"Mã yêu cầu · {request_id}")
    if page := identity.get("initial_page"):
        lines.append(f"Tải trang · {page}")
    elif identity.get("periodic_refresh"):
        lines.append("Làm mới nền")

    for step, label in _STEPS.items():
        record = exchange.get(step)
        timestamp = timestamp_text(record.get("timestamp") if record else None)
        lines.append(f"[{timestamp}] {label}")
        if record is None:
            lines.append("  Chưa ghi nhận phản hồi" if step == "client_request" else "  Chưa có bản ghi bước này")
        if step == "request_received":
            # Một số bản ghi cũ chỉ lưu dữ liệu gửi kèm trong bản ghi phản hồi.
            source = inbound or outbound
            if source is not None:
                lines.extend(_packet_lines(source.get("request_packet") or {}))
                title = "  Client gửi" if inbound is not None else "  Client gửi (theo bản ghi phản hồi)"
                lines.extend((title, _json_preview(request_preview(source))))
        elif step == "client_request" and record is not None:
            lines.append(f"  Kết quả · {response_status(record)}")
            lines.extend(_packet_lines(record.get("response_packet") or {}))
            lines.extend(("  Server trả về", _json_preview(response_preview(record))))
    return lines


def _event_lines(record: dict) -> list[str]:
    log_type = record.get("log_type")
    event = record.get("event")
    action = record.get("loai_thao_tac") or record.get("action")
    label = _ACTIVITY_LABELS.get(event) or log_action_label(action) or _EVENT_LABELS.get(log_type, "Sự kiện Server")
    timestamp = timestamp_text(record.get("timestamp"))
    lines = [f"[{timestamp}] {label} · IP/Socket {_peer(record)}"]
    packet = record.get("request_packet") or {}
    lines.extend(_packet_lines(packet))
    header_fields = {"timestamp", "log_type", "ip_address", "port", "request_packet"}
    extra = {key: value for key, value in record.items() if key not in header_fields and value is not None and value != ""}
    if extra:
        lines.append(_json_preview(extra))
    return lines


def log_text_blocks(records: list[dict], server_endpoint: str, exported_at: datetime) -> Iterator[str]:
    """Giữ các bước cùng một lượt TCP liền nhau và giữ lại nhật ký hệ thống."""
    exchanges, events = _group_records(records)
    yield ("NHẬT KÝ SERVER SMART PARKING\n"
           f"Xuất lúc · {timestamp_text(exported_at)}\n"
           f"Socket Server khi xuất · {server_endpoint}\n\n"
           f"LUỒNG GÓI TIN TCP · {len(exchanges)} lượt\n")
    for exchange in exchanges:
        yield "\n".join(_exchange_lines(exchange)) + "\n\n"
    yield f"\nSỰ KIỆN HỆ THỐNG VÀ NGHIỆP VỤ · {len(events)} bản ghi\n{_SEPARATOR}\n"
    for record in events:
        yield "\n".join(_event_lines(record)) + "\n\n"
