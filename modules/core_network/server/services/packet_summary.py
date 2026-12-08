"""Nhận diện tệp trong gói JSON để hiển thị kích thước mà không lưu byte tệp."""

import re
from itertools import islice
from typing import Any


_IMAGE_FIELDS = {"anh_dai_dien", "anh_vao", "anh_ra", "anh_xe", "anh_cavet", "anh_cavet_bo_sung"}
_BASE64_PREFIX = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_SIGNATURES = (("iVBORw0KGgo", "PNG"), ("/9j/", "JPEG"), ("R0lGOD", "GIF"), ("UklGR", "WebP"),
               ("JVBERi0", "PDF"), ("UEsDB", "ZIP"))


def embedded_file(value: Any, field: str) -> dict | None:
    if not isinstance(value, str) or not value:
        return None
    mime = ""
    if value.startswith("data:"):
        header, separator, _ = value[:120].partition(",")
        if not separator or not header.endswith(";base64"):
            return None
        mime = header[5:-7]
        data_start = len(header) + 1
    elif "base64" in field or field.endswith("_b64") or (field in _IMAGE_FIELDS and len(value) >= 64):
        data_start = 0
    else:
        return None
    length = len(value) - data_start
    prefix = value[data_start:data_start + 64]
    if length < 4 or length % 4 or not _BASE64_PREFIX.fullmatch(prefix):
        return None
    kind = next((name for signature, name in _SIGNATURES if prefix.startswith(signature)), "")
    if field in _IMAGE_FIELDS and not (mime.startswith("image/") or kind in ("PNG", "JPEG", "GIF", "WebP")):
        return None
    padding = 2 if value.endswith("==") else int(value.endswith("="))
    return {"field": field[:80], "format": kind or mime or "Base64", "bytes": length // 4 * 3 - padding}


def describe_packet(payload: Any, wire_bytes: int) -> dict:
    files: list[dict] = []
    remaining = 500

    def visit(value: Any, field: str = "", depth: int = 0) -> None:
        nonlocal remaining
        if remaining <= 0 or depth > 8 or len(files) >= 12:
            return
        remaining -= 1
        if isinstance(value, dict):
            for key, child in islice(value.items(), 80):
                visit(child, str(key).casefold(), depth + 1)
        elif isinstance(value, (list, tuple)):
            for child in islice(value, 40):
                visit(child, field, depth + 1)
        elif file := embedded_file(value, field):
            files.append(file)

    visit(payload)
    return {"wire_bytes": wire_bytes, "files": files}
