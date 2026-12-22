"""Asking whichever service is connected for a picture."""

from __future__ import annotations

from collections.abc import Sequence
from types import ModuleType
from typing import Any

from .apis import google_api, openai_api, recraft_api
from .errors import GeneratorError
from .models import DrawingOrder, GeneratedArtwork
from .providers import get_provider

_APIS: dict[str, ModuleType] = {
    "openai": openai_api,
    "google": google_api,
    "recraft": recraft_api,
}


def _api_for(provider_id: str) -> ModuleType:
    try:
        return _APIS[provider_id]
    except KeyError:
        raise GeneratorError(
            f"Unsupported image provider: {provider_id}", code="unsupported_provider"
        ) from None


def _order(api: ModuleType, api_key: str, purpose: str, **details: Any) -> DrawingOrder:
    if not api_key.strip():
        raise GeneratorError(
            f"Connect {api.LABEL} with an API key before {purpose} artwork.",
            provider=api.LABEL,
            code="missing_key",
        )
    return DrawingOrder(api_key=api_key.strip(), **details)


def generate_with_provider(
    *,
    provider_id: str,
    api_key: str,
    prompts: Sequence[str],
    model: str,
    size: str,
    quality: str = "low",
    random_seed: int | None = None,
) -> list[GeneratedArtwork]:
    """Draw one picture from each prompt."""

    api = _api_for(provider_id)
    drawn = []
    for index, prompt in enumerate(prompts):
        order = _order(
            api,
            api_key,
            "generating",
            model=model,
            size=size,
            quality=quality,
            # A place in the batch each, or every picture would be the same.
            seed=None if random_seed is None else random_seed + index,
        )
        picture, about = api.draw(prompt, order)
        if not picture:
            raise GeneratorError(
                f"{api.LABEL} returned no image data.", provider=api.LABEL
            )
        drawn.append(
            GeneratedArtwork(
                image_bytes=picture,
                prompt=prompt,
                provider=api.LABEL,
                model=model,
                metadata={"variant": index + 1, **about},
            )
        )
    return drawn


def refine_with_provider(
    *,
    provider_id: str,
    api_key: str,
    image_bytes: bytes | None = None,
    reference_images: Sequence[bytes] = (),
    prompt: str,
    model: str,
    size: str,
    quality: str = "medium",
) -> GeneratedArtwork:
    """Draw one picture from others: a change to `image_bytes`, a scene with
    the people in `reference_images`, or both."""

    api = _api_for(provider_id)
    limit = get_provider(provider_id).max_reference_images
    if reference_images and limit < 1:
        raise GeneratorError(
            f"{api.LABEL} cannot draw from a picture of someone.",
            provider=api.LABEL,
            code="no_reference_support",
        )
    if len(reference_images) > limit:
        raise GeneratorError(
            f"{api.LABEL} can look at {limit} pictures at a time. Choose fewer "
            "characters.",
            provider=api.LABEL,
            code="too_many_references",
        )
    pictures = [*([image_bytes] if image_bytes else []), *reference_images]
    if not pictures:
        raise GeneratorError(
            "This request carried no picture to draw from.",
            provider=api.LABEL,
            code="missing_picture",
        )
    instruction = prompt.strip()
    if not instruction:
        raise ValueError("Describe the change you would like.")

    order = _order(api, api_key, "changing", model=model, size=size, quality=quality)
    try:
        picture, about = api.change(instruction, pictures, order)
    except GeneratorError as error:
        # The service's own words cannot say whether it was the photograph or
        # the description it declined. Only here is it known there was one.
        if error.code == "content" and reference_images:
            raise GeneratorError(
                f"{api.LABEL} would not draw from that picture.",
                provider=api.LABEL,
                code="photo_declined",
                status_code=error.status_code,
            ) from error
        raise
    if not picture:
        raise GeneratorError(
            f"{api.LABEL} returned no changed image.",
            provider=api.LABEL,
            code="edit_failed",
        )
    return GeneratedArtwork(
        image_bytes=picture,
        prompt=instruction,
        provider=api.LABEL,
        model=model,
        metadata={"instruction": instruction, **about},
    )


def list_image_models(provider_id: str, api_key: str) -> list[str]:
    """The image models this key can use, as the service lists them today.

    Services retire image models every few months, so Doodle asks rather than
    relying only on the list it shipped with.
    """

    api = _api_for(provider_id)
    if not hasattr(api, "list_models"):
        raise GeneratorError(
            "This provider does not publish a list of its models. Add one by name "
            "from its documentation instead.",
            code="no_model_list",
        )
    return sorted(set(api.list_models(api_key.strip())))


def check_provider_connection(provider_id: str, api_key: str) -> dict[str, Any]:
    """Try a key without paying for a picture. Raises when it does not work,
    and returns what is left in the account where the service says."""

    return _api_for(provider_id).check_key(api_key.strip())
