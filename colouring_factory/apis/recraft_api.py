"""Everything Doodle says to Recraft."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ..models import DrawingOrder
from . import web

LABEL = "Recraft"
_URL = "https://external.api.recraft.ai/v1"
# How far a changed picture may move from the original. Recraft calls 0
# "almost identical".
_CHANGE_STRENGTH = 0.15


def draw(prompt: str, order: DrawingOrder) -> tuple[bytes, dict[str, Any]]:
    body: dict[str, Any] = {
        "prompt": prompt,
        "model": order.model,
        "size": order.size,
        "n": 1,
        "response_format": "b64_json",
    }
    about: dict[str, Any] = {"size": order.size}
    if order.seed is not None:
        body["random_seed"] = about["random_seed"] = order.seed
    with web.explained(LABEL):
        reply = _ask("images/generations", order.api_key, body=body)
        picture = _picture_in(reply)
    if reply.get("style_id"):
        about["style_id"] = reply["style_id"]
    return picture, about


def change(
    instruction: str, pictures: Sequence[bytes], order: DrawingOrder
) -> tuple[bytes, dict[str, Any]]:
    """Redraw one picture. Recraft takes no more than one, so generators.py has
    already turned away a request with people in it."""

    (picture, *_more) = pictures
    form = web.multipart_body(
        {
            "prompt": instruction,
            "strength": str(_CHANGE_STRENGTH),
            "model": order.model,
            "n": "1",
            "response_format": "b64_json",
        },
        {"image": ("doodle.png", picture, web.mime_for(picture))},
    )
    with web.explained(LABEL):
        changed = _picture_in(_ask("images/imageToImage", order.api_key, form=form))
    return changed, {"strength": _CHANGE_STRENGTH}


def _ask(
    path: str, api_key: str, *, timeout: float = web.DRAWING_TIMEOUT, **sent
) -> Any:
    return web.fetch_json(
        f"{_URL}/{path}",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=timeout,
        **sent,
    )


def _picture_in(reply: Any) -> bytes:
    pictures = reply.get("data")
    return web.picture_from(pictures[0]) if pictures else b""


def check_key(api_key: str) -> dict[str, Any]:
    """Recraft says what is left in the account as well."""

    with web.explained(LABEL):
        account = _ask("users/me", api_key, timeout=30)
    return {"credits": account["credits"]} if "credits" in account else {}
