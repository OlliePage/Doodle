"""Which models Doodle depends on, when they end, and what has gone wrong.

OpenAI withdrew the text model Doodle used on 11 December 2026. Every feature
that asked it anything had a quiet fallback, so titles, word lists and scene
ideas all got worse for ten days and nothing said so. This asks OpenAI for the
end dates it publishes, moves writing to a backup when a model goes, and keeps
a record of each fallback for the screens to show.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError

from .generators import GeneratorError, _normalise_error, model_end_dates
from .providers import ProviderSpec, get_provider
from .storage import data_root

MAX_PROBLEMS = 100
# The homepage is already on screen when this runs, so it can be let go early.
_CHECK_TIMEOUT = 6.0
# Drawing and naming a sheet happen at once, each able to report a fault.
_LOCK = threading.RLock()


def models_path() -> Path:
    return data_root() / "models.json"


def problems_path() -> Path:
    return data_root() / "problems.json"


def _read(path: Path, kind: type) -> Any:
    """What was saved, or nothing at all: neither file is worth an error."""

    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return kind()
    return saved if isinstance(saved, kind) else kind()


def _write(path: Path, content: Any) -> None:
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(content, indent=2), encoding="utf-8")
        temporary.replace(path)
    except OSError:
        return


# --- When models end -------------------------------------------------------


@dataclass(frozen=True)
class Standing:
    gone: bool = False
    ends: date | None = None
    days_left: int | None = None


def _saved(provider_id: str) -> dict[str, Any]:
    entry = _read(models_path(), dict).get(provider_id)
    return entry if isinstance(entry, dict) else {}


def _save(provider_id: str, entry: dict[str, Any]) -> None:
    everything = _read(models_path(), dict)
    everything[provider_id] = entry
    _write(models_path(), everything)


def checked_on(provider_id: str) -> date | None:
    try:
        return date.fromisoformat(str(_saved(provider_id).get("checked", "")))
    except ValueError:
        return None


def refresh(provider_id: str, api_key: str, *, today: date | None = None) -> None:
    """Ask for the end dates, at most once a day. Keeps the last answer if the
    provider cannot be reached. Only OpenAI publishes them."""

    today = today or date.today()
    if provider_id != "openai" or not api_key.strip():
        return
    if checked_on(provider_id) == today:
        return
    try:
        models = model_end_dates(api_key.strip(), timeout=_CHECK_TIMEOUT)
    except GeneratorError:
        return
    if models:
        with _LOCK:
            _save(provider_id, {"checked": today.isoformat(), "models": models})


def standing(provider_id: str, model: str, *, today: date | None = None) -> Standing:
    today = today or date.today()
    saved = _saved(provider_id)
    if model in saved.get("found_gone", []):
        return Standing(gone=True)
    models = saved.get("models") or {}
    if not models:
        return Standing()
    if model not in models:
        return Standing(gone=True)
    try:
        ends = date.fromisoformat(str(models[model].get("ends")))
    except ValueError:
        return Standing()
    return Standing(gone=ends < today, ends=ends, days_left=(ends - today).days)


def replacements(
    provider_id: str, model: str, *, today: date | None = None, count: int = 2
) -> list[str]:
    """The newest drawing models with no end date, from the provider's own list."""

    models = _saved(provider_id).get("models") or {}
    lasting = [
        name
        for name, about in models.items()
        # The dated names are fixed copies of the plain ones beside them.
        if "image" in name
        and name != model
        and not about.get("ends")
        and not re.search(r"-\d{4}-\d{2}-\d{2}$", name)
    ]
    return sorted(lasting, key=lambda name: -models[name].get("created", 0))[:count]


# --- Writing, with a backup ------------------------------------------------


def _text_models(spec: ProviderSpec) -> tuple[str, ...]:
    named = tuple(name for name in (spec.text_model, *spec.text_backups) if name)
    working = tuple(name for name in named if not standing(spec.id, name).gone)
    # With every one apparently gone there is nothing to lose by trying.
    return working or named


def text_model_in_use(spec: ProviderSpec) -> str:
    return next(iter(_text_models(spec)), "")


def _status(exc: Exception) -> int | None:
    # Google's refusals are urllib errors, which keep the number elsewhere.
    return exc.code if isinstance(exc, HTTPError) else getattr(exc, "status_code", None)


def _has_gone(exc: Exception) -> bool:
    if isinstance(exc, GeneratorError):
        return exc.code == "model_gone"
    status = _status(exc)
    return status == 404 or ("model_not_found" in str(exc) and status != 403)


def _mark_gone(provider_id: str, model: str, gone: bool) -> None:
    with _LOCK:
        saved = _saved(provider_id)
        before = set(saved.get("found_gone", []))
        after = before | {model} if gone else before - {model}
        if after != before:
            _save(provider_id, {**saved, "found_gone": sorted(after)})


def ask_text(spec: ProviderSpec, call: Callable[[str], str]) -> str:
    """Put a question to the text model, or to its backup once it has gone."""

    gone: Exception | None = None
    for model in _text_models(spec):
        try:
            answer = call(model)
        except Exception as exc:
            if not _has_gone(exc):
                raise
            gone = exc
            _mark_gone(spec.id, model, True)
        else:
            _mark_gone(spec.id, model, False)
            return answer
    raise GeneratorError(
        f"{spec.label} has withdrawn the models Doodle writes with.",
        provider=spec.label,
        code="model_gone",
    ) from gone


# --- What went wrong -------------------------------------------------------

_REASONS = {
    "model_gone": "{label} has withdrawn the model Doodle used for it.",
    "authentication": "{label} did not accept the key.",
    "billing": "The {label} account needs credit.",
    "verification": "{label} wants the account verified first.",
    "permission": "The {label} key is not allowed to do this.",
    "rate_limit": "{label} was too busy to answer.",
    "content": "{label} declined the request.",
    "photo_declined": "{label} would not look at the photo.",
    "network": "Doodle could not reach {label}.",
}
_UNUSABLE = "{label} sent an answer Doodle could not use."
# Not faults: the parent has not connected a provider that can do this.
_EXPECTED = {"missing_key", "no_text_model"}


def _own_words(exc: Exception) -> str:
    """What the provider said. A Google refusal keeps its reason in the body."""

    body = ""
    if isinstance(exc, HTTPError):
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    return f"{exc} {body}".strip()


def _explain(exc: Exception | None, label: str) -> tuple[str, str]:
    """The kind of fault, and the provider's own words for it."""

    if exc is None:
        return "", ""
    if isinstance(exc, GeneratorError):
        cause = exc.__cause__ if isinstance(exc.__cause__, Exception) else None
        # The features that ask wrap whatever went wrong, and call any web
        # error "network", even one where the provider answered and refused.
        vague = exc.code not in _REASONS.keys() | _EXPECTED or (
            exc.code == "network" and isinstance(cause, HTTPError)
        )
        if vague and cause:
            return _explain(cause, label)
        return exc.code, _own_words(cause or exc)
    words = _own_words(exc)
    if _has_gone(exc):
        return "model_gone", words
    code = _normalise_error(label, exc, status_code=_status(exc), details=words).code
    if code == "network" and isinstance(exc, HTTPError):
        code = ""
    return code, words


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def record_problem(
    feature: str, what: str, exc: Exception | None, provider_id: str
) -> None:
    """Keep what Doodle did instead, and why, for the screen and the record."""

    label = get_provider(provider_id).label
    code, words = _explain(exc, label)
    if code in _EXPECTED:
        return
    problem = {
        "at": now(),
        "feature": feature,
        "what": what,
        "why": _REASONS.get(code, _UNUSABLE).format(label=label),
        "detail": re.sub(r"\b(sk-|AIza)[\w*-]+", "[key]", words)[:300],
    }
    with _LOCK:
        _write(problems_path(), [*problems(), problem][-MAX_PROBLEMS:])


def problems(since: str = "") -> list[dict[str, str]]:
    """Every fault kept, oldest first, or only those from `since` onwards."""

    return [
        entry
        for entry in _read(problems_path(), list)
        if isinstance(entry, dict)
        and {"at", "feature", "what", "why"} <= entry.keys()
        and str(entry["at"]) >= since
    ]
