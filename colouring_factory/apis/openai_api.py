"""Everything Doodle says to OpenAI."""

from __future__ import annotations

import base64
from collections.abc import Sequence
from io import BytesIO
from typing import Any

from ..errors import GeneratorError
from ..models import DrawingOrder
from . import web

LABEL = "OpenAI"
_MODELS_URL = "https://api.openai.com/v1/models"


def _client(api_key: str, *, timeout: float, retries: int) -> Any:
    # Here because the package is slow to load, and the homepage never needs it.
    from openai import OpenAI

    return OpenAI(api_key=api_key, timeout=timeout, max_retries=retries)


def draw(prompt: str, order: DrawingOrder) -> tuple[bytes, dict[str, Any]]:
    with web.explained(LABEL):
        client = _client(order.api_key, timeout=web.DRAWING_TIMEOUT, retries=2)
        reply = client.images.generate(
            model=order.model,
            prompt=prompt,
            size=order.size,
            quality=order.quality,
            background="opaque",
        )
        picture, revised = _picture_in(reply)
    about = {"size": order.size, "quality": order.quality}
    return picture, {**about, "revised_prompt": revised} if revised else about


def change(
    instruction: str, pictures: Sequence[bytes], order: DrawingOrder
) -> tuple[bytes, dict[str, Any]]:
    """Redraw the first picture, or draw from all of them. Pictures of people
    go as extra "image" parts, so the model can copy them and not only follow a
    written description."""

    parts = [
        (f"doodle{index}.png", BytesIO(picture), web.mime_for(picture))
        for index, picture in enumerate(pictures)
    ]
    request: dict[str, Any] = {
        "model": order.model,
        "image": parts[0] if len(parts) == 1 else parts,
        "prompt": instruction,
        "size": order.size,
        "quality": order.quality,
    }
    if _takes_input_fidelity(order.model):
        request["input_fidelity"] = "high"
    with web.explained(LABEL):
        client = _client(order.api_key, timeout=web.DRAWING_TIMEOUT, retries=2)
        picture, _revised = _picture_in(client.images.edit(**request))
    return picture, {"size": order.size, "quality": order.quality}


def _picture_in(reply: Any) -> tuple[bytes, str]:
    if not reply.data:
        return b"", ""
    item = reply.data[0]
    picture = web.picture_from({"b64_json": item.b64_json, "url": item.url})
    return picture, getattr(item, "revised_prompt", None) or ""


def _takes_input_fidelity(model: str) -> bool:
    """Whether this model can be told how closely to follow the input picture.

    OpenAI's image generation guide instructs: "For gpt-image-2, omit this
    parameter; the API doesn't allow changing it because the model processes
    every image input at high fidelity automatically." Sending it anyway
    returns no picture, which reached a user pressing Colour it in for me on
    2026-08-30. The gpt-image-1 family still has to be asked for high, and the
    mini does not take it at all.
    """

    return model.startswith("gpt-image-1") and "mini" not in model


def write(model: str, api_key: str, instruction: str, *pictures: bytes) -> str:
    """What the text model answers. Its errors are left as they are, for
    model_watch to see whether the model has gone."""

    content: Any = instruction
    if pictures:
        content = [
            {"type": "text", "text": instruction},
            *(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{web.mime_for(picture)};base64,"
                        + base64.b64encode(picture).decode("ascii")
                    },
                }
                for picture in pictures
            ),
        ]
    reply = _client(api_key, timeout=60.0, retries=1).chat.completions.create(
        model=model, messages=[{"role": "user", "content": content}]
    )
    return str(reply.choices[0].message.content or "")


def _models(api_key: str, *, timeout: float) -> list[dict[str, Any]]:
    with web.explained(LABEL):
        return web.fetch_json(
            _MODELS_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )["data"]


def list_models(api_key: str) -> list[str]:
    """The ones that draw. Nothing in the list says so but their names."""

    names = [str(model.get("id", "")) for model in _models(api_key, timeout=30)]
    return [name for name in names if "image" in name]


def model_end_dates(api_key: str, *, timeout: float) -> dict[str, dict[str, Any]]:
    """When each model this key can use will be shut down, if OpenAI has said.

    `shutdown_date` is null until an end is announced, at least three months
    ahead for drawing models.
    """

    return {
        str(model["id"]): {
            "ends": model.get("shutdown_date"),
            "created": int(model.get("created") or 0),
        }
        for model in _models(api_key, timeout=timeout)
    }


def check_key(api_key: str) -> dict[str, Any]:
    try:
        _models(api_key, timeout=30)
    except GeneratorError as exc:
        # A restricted key may not list the models and yet still draw.
        if exc.status_code != 403:
            raise
    return {}
