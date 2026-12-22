"""Asking whichever service is connected for words."""

from __future__ import annotations

import json
import re
from typing import Any

from .apis import google_api, openai_api
from .errors import GeneratorError
from .model_watch import ask_text
from .providers import get_provider


def ask(
    provider_id: str,
    api_key: str,
    instruction: str,
    *pictures: bytes,
    purpose: str,
    code: str,
) -> str:
    """The text model's answer, or a GeneratorError saying it could not
    `purpose`, with `code` for anything other than a lost connection."""

    spec = get_provider(provider_id)
    if not spec.text_model:
        raise GeneratorError(f"{spec.label} has no text model.", code="no_text_model")
    if not api_key.strip():
        raise GeneratorError(f"{spec.label} is not connected.", code="missing_key")
    api = google_api if spec.id == "google" else openai_api
    try:
        return ask_text(
            spec,
            lambda model: api.write(model, api_key.strip(), instruction, *pictures),
        )
    except GeneratorError:
        raise
    except OSError as exc:
        raise GeneratorError(
            f"Could not reach {spec.label} to {purpose}.", code="network"
        ) from exc
    except Exception as exc:
        raise GeneratorError(
            f"{spec.label} could not {purpose}: {exc}", code=code
        ) from exc


def json_in(reply: str, brackets: str) -> Any:
    """The JSON in an answer, between the first and last of these `brackets`:
    models put a sentence before it, or a code fence round it, unasked."""

    first, last = reply.find(brackets[0]), reply.rfind(brackets[1])
    if first < 0:
        raise ValueError(f"There was no {brackets} in the answer.")
    return json.loads(reply[first : last + 1])


def list_in(reply: str) -> list[str]:
    try:
        return [str(item).strip() for item in json_in(reply, "[]")]
    except ValueError as exc:
        raise GeneratorError(
            "The text model did not return a list.", code="brief_format"
        ) from exc


def same_words(text: str) -> str:
    """For telling whether two answers say the same thing."""

    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
