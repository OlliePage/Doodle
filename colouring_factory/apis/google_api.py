"""Everything Doodle says to Google Gemini."""

from __future__ import annotations

import base64
from collections.abc import Sequence
from typing import Any

from ..errors import GeneratorError
from ..models import DrawingOrder
from . import web

LABEL = "Google Gemini"
_ASK_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def draw(prompt: str, order: DrawingOrder) -> tuple[bytes, dict[str, Any]]:
    return change(prompt, (), order)


def change(
    instruction: str, pictures: Sequence[bytes], order: DrawingOrder
) -> tuple[bytes, dict[str, Any]]:
    """The same request as drawing, with a block for each picture after the
    words."""

    with web.explained(LABEL):
        reply = _ask(
            order.api_key,
            {
                "model": order.model,
                "input": _blocks_of(instruction, pictures),
                "response_format": {
                    "type": "image",
                    "mime_type": "image/png",
                    "aspect_ratio": order.size,
                    "image_size": "2K",
                },
            },
            timeout=web.DRAWING_TIMEOUT,
        )
        picture = web.picture_from({"b64_json": _first(reply, "image", "data")})
    if not picture:
        raise GeneratorError(
            f"{LABEL} returned no image. It may have declined the description.",
            provider=LABEL,
            code="content",
        )
    return picture, {"size": order.size}


def write(model: str, api_key: str, instruction: str, *pictures: bytes) -> str:
    """What the text model answers. Its errors are left as they are, for
    model_watch to see whether the model has gone."""

    asked = _blocks_of(instruction, pictures) if pictures else instruction
    reply = _ask(api_key, {"model": model, "input": asked}, timeout=60)
    return _first(reply, "text", "text")


def _ask(api_key: str, body: dict[str, Any], *, timeout: float) -> Any:
    return web.fetch_json(
        _ASK_URL, headers={"x-goog-api-key": api_key}, body=body, timeout=timeout
    )


def _blocks_of(instruction: str, pictures: Sequence[bytes]) -> list[dict[str, str]]:
    return [
        {"type": "text", "text": instruction},
        *(
            {
                "type": "image",
                "mime_type": web.mime_for(picture),
                "data": base64.b64encode(picture).decode("ascii"),
            }
            for picture in pictures
        ),
    ]


def _first(reply: Any, kind: str, field: str) -> str:
    """The first block of this kind in a reply, which holds its thoughts too."""

    for step in reply.get("steps") or ():
        for block in step.get("content") or ():
            if block.get("type") == kind and block.get(field):
                return str(block[field])
    return ""


def list_models(api_key: str) -> list[str]:
    """The ones that draw. Nothing in the list says so but their names."""

    with web.explained(LABEL):
        listed = web.fetch_json(
            f"{_MODELS_URL}?pageSize=1000",
            headers={"x-goog-api-key": api_key},
            timeout=30,
        )
    names = [
        str(model.get("name", "")).removeprefix("models/")
        for model in listed.get("models", [])
    ]
    return [name for name in names if "image" in name or "banana" in name]


def check_key(api_key: str) -> dict[str, Any]:
    with web.explained(LABEL):
        web.fetch_json(_MODELS_URL, headers={"x-goog-api-key": api_key}, timeout=30)
    return {}
