from __future__ import annotations

import json
import os
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from .providers import get_provider
from .storage import data_root


def credentials_path() -> Path:
    return data_root() / "credentials.json"


def load_credentials() -> dict[str, str]:
    path = credentials_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {
        str(provider_id): str(value).strip()
        for provider_id, value in payload.items()
        if isinstance(value, str) and value.strip()
    }


def save_provider_key(provider_id: str, api_key: str) -> None:
    key = api_key.strip()
    if not key:
        raise ValueError("The API key is empty.")
    _write_credentials({**load_credentials(), provider_id: key})


def delete_provider_key(provider_id: str) -> None:
    values = load_credentials()
    if values.pop(provider_id, None) is None:
        return
    if values:
        _write_credentials(values)
    else:
        credentials_path().unlink()


def _write_credentials(values: Mapping[str, str]) -> None:
    """Kept where only this user can read it, on disks that can do that."""

    path = credentials_path()
    with suppress(OSError):
        path.parent.chmod(0o700)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(values, indent=2), encoding="utf-8")
    with suppress(OSError):
        temporary.chmod(0o600)
    temporary.replace(path)


def resolve_provider_key(
    provider_id: str,
    session_keys: Mapping[str, str] | None = None,
) -> tuple[str, str]:
    if session_keys:
        session_value = str(session_keys.get(provider_id, "")).strip()
        if session_value:
            return session_value, "this session"

    spec = get_provider(provider_id)
    environment_value = os.getenv(spec.env_var, "").strip()
    if environment_value:
        return environment_value, spec.env_var

    saved_value = load_credentials().get(provider_id, "").strip()
    if saved_value:
        return saved_value, "this Mac"

    return "", ""


def mask_key(api_key: str) -> str:
    key = api_key.strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "••••••••"
    return f"{key[:4]}••••{key[-4:]}"
