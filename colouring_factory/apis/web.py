"""Asking for something over the web, and saying plainly why it did not come."""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ..errors import GeneratorError, explain

# As long as a drawing is ever waited for.
DRAWING_TIMEOUT = 240.0


def fetch(url: str | Request, *, timeout: float) -> bytes:
    with urlopen(url, timeout=timeout) as response:
        return response.read()


def fetch_json(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout: float,
    body: Any = None,
    form: tuple[bytes, str] | None = None,
) -> Any:
    """Send `body` as JSON, or a `form` made by multipart_body, or neither."""

    headers = {**headers, "Accept": "application/json"}
    data = None
    if form is not None:
        data, headers["Content-Type"] = form
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    request = Request(
        url, data=data, headers=headers, method="GET" if data is None else "POST"
    )
    return json.loads(fetch(request, timeout=timeout))


@contextmanager
def explained(service: str) -> Iterator[None]:
    """Whatever goes wrong inside comes out as a GeneratorError."""

    try:
        yield
    except GeneratorError:
        raise
    except Exception as exc:
        details = ""
        if isinstance(exc, HTTPError):
            with suppress(OSError):
                details = exc.read().decode("utf-8", errors="replace")
        raise explain(service, exc, details=details) from exc


def picture_from(item: Mapping[str, Any]) -> bytes:
    """The picture in a reply, whichever way it was sent, or b"" for none."""

    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    if item.get("url"):
        return fetch(str(item["url"]), timeout=120)
    return b""


def mime_for(payload: bytes) -> str:
    """Name the format from the bytes rather than asserting one: a page Doodle
    drew is a PNG, and a photograph is usually a JPEG."""

    if payload.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def multipart_body(
    fields: Mapping[str, str], files: Mapping[str, tuple[str, bytes, str]]
) -> tuple[bytes, str]:
    """A form with files in it, and the content type to send it as."""

    boundary = f"----doodle{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode()
        )
    for name, (filename, payload, content_type) in files.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode()
        )
        parts.append(payload + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"
