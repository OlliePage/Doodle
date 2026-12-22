"""The drawing service in use: its key, its model, and how to connect it."""

from __future__ import annotations

from typing import NamedTuple

import streamlit as st

from colouring_factory.credentials import resolve_provider_key
from colouring_factory.generators import GeneratorError
from colouring_factory.providers import (
    DEFAULT_PROVIDER,
    PROVIDERS,
    ProviderSpec,
    get_provider,
)
from colouring_factory.storage import change_settings, load_settings

# Low quality renders fine detail such as a hat brim in pale grey that the
# black/white pass then breaks into a dotted line. Medium produces fewer of
# those strokes in the first place.
DEFAULT_QUALITY = "medium"
PORTRAIT_QUALITY = "high"
# Scenes with saved characters too: at medium the faces came back as a
# stock cartoon child (Ollie, 2 December 2026).
CAST_SCENE_QUALITY = "high"


def active_provider_id() -> str:
    configured = str(load_settings().get("image_provider", DEFAULT_PROVIDER)).lower()
    return configured if configured in PROVIDERS else DEFAULT_PROVIDER


def set_active_provider(provider_id: str) -> None:
    provider = provider_id if provider_id in PROVIDERS else DEFAULT_PROVIDER
    change_settings({"image_provider": provider})
    st.session_state.provider_choice = provider


def provider_key(provider_id: str | None = None) -> tuple[str, str]:
    provider = provider_id or active_provider_id()
    session_keys = st.session_state.get("session_provider_keys", {})
    return resolve_provider_key(provider, session_keys)


class Service(NamedTuple):
    """The drawing service in use. `key` is empty when it is not connected."""

    id: str
    spec: ProviderSpec
    key: str

    @property
    def can_draw_from_pictures(self) -> bool:
        """Needed for anybody saved, and for a dropped picture."""

        return bool(self.key) and self.spec.max_reference_images >= 1

    @property
    def can_describe_pictures(self) -> bool:
        """Describing is a text call, so it needs a text model instead."""

        return bool(self.key) and bool(self.spec.text_model)


def service_in_use() -> Service:
    provider_id = active_provider_id()
    key, _source = provider_key(provider_id)
    return Service(provider_id, get_provider(provider_id), key)


def model_for(provider_id: str, spec, settings: dict) -> str:
    """Resolve the saved model choice, falling back when it is unset or stale.

    Was three copies of the same two lines, each of which a fourth generation
    site would otherwise have repeated a fourth time.
    """

    model = str(settings.get(f"{provider_id}_model", spec.default_model))
    return (
        model
        if model in models_for(provider_id, spec, settings)
        else spec.default_model
    )


def models_for(provider_id: str, spec, settings: dict) -> list[str]:
    """The models Doodle ships with, then any the parent has added by name.

    Added ones live in settings rather than in the code, so a model released
    after this version of Doodle can be used the day it appears.
    """

    added = [str(name) for name in settings.get(f"{provider_id}_added_models", [])]
    return list(dict.fromkeys([*spec.models, *added]))


def model_line(provider_label: str, model: str) -> str:
    """Which model drew this picture, so a parent can keep track of it as the
    providers retire one model for the next. Blank for the sample pictures and
    portraits, which no image model drew."""

    if not model or provider_label not in {spec.label for spec in PROVIDERS.values()}:
        return ""
    return f"Drawn with {provider_label} · {model}"


def open_connect_screen(
    back_to: str,
    *,
    show: str = "",
    replace: bool = False,
    error: GeneratorError | None = None,
) -> None:
    """Ask for a key, and go `back_to` that screen once there is one.

    `show` is the service to have picked on arrival, `replace` asks for a new
    key even though there is one, and `error` is what went wrong with it.
    """

    st.session_state.connect_return = back_to
    st.session_state.connect_replace = replace
    st.session_state.connection_error = error and provider_connection_message(error)
    if show:
        st.session_state.provider_choice = show
    st.session_state.screen = "connect"


def provider_connection_message(error: GeneratorError) -> dict[str, object]:
    return {
        "message": str(error),
        "code": getattr(error, "code", "unknown"),
        "provider": getattr(error, "provider", "")
        or get_provider(active_provider_id()).label,
    }
