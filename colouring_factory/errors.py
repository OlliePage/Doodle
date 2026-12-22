"""What can go wrong when a service is asked for something, in plain words."""

from __future__ import annotations

from urllib.error import HTTPError


class GeneratorError(RuntimeError):
    """A failure that can be explained directly in the interface. `code` finds
    its entry in guidance.py."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "",
        code: str = "unknown",
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.code = code
        self.status_code = status_code


_MESSAGES = {
    "model_gone": "{service} no longer offers the model Doodle asked for.",
    "authentication": "{service} did not accept that API key. Create a fresh key and paste it again.",
    "billing": "{service} needs API billing or available credits before it can draw this Doodle.",
    "verification": "{service} requires account or organisation verification before image generation can be used.",
    "permission": "That {service} key is recognised, but it is not allowed to generate images.",
    "rate_limit": "{service} is temporarily rate-limiting requests. Wait briefly, then try again.",
    "content": "The image provider declined that description. Rephrase the idea and try again.",
    "network": "Doodle could not reach {service}. Check the internet connection and try again.",
}

# Tried in this order, because a refusal often mentions more than one of them.
# Google documents 401 for a rejected key but returns 400 with "API key not
# valid" for a malformed one, so the wording is matched as well as the number.
_SIGNS: tuple[tuple[str, int | None, tuple[str, ...]], ...] = (
    (
        "authentication",
        401,
        (
            "incorrect api key",
            "invalid api key",
            "api key not valid",
            "api_key_invalid",
            "invalid token",
            "authentication",
        ),
    ),
    (
        "billing",
        None,
        (
            "billing",
            "insufficient_quota",
            "insufficient quota",
            "credit balance",
            "api units",
            "payment",
        ),
    ),
    ("verification", None, ("verify", "verification")),
    ("permission", 403, ("permission", "not allowed")),
    ("rate_limit", 429, ("rate limit", "too many requests", "quota_exceeded")),
    (
        "content",
        None,
        ("content policy", "safety system", "moderation", "safety violation"),
    ),
    ("network", None, ("timed out", "connection", "network", "name resolution")),
)


def status_of(exc: Exception) -> int | None:
    """The number the service answered with. urllib and OpenAI's package keep
    it in different places."""

    return exc.code if isinstance(exc, HTTPError) else getattr(exc, "status_code", None)


def explain(service: str, exc: Exception, *, details: str = "") -> GeneratorError:
    """The same failure in words a parent can act on. `details` is whatever
    else the service said, beyond the exception itself."""

    status = status_of(exc)
    code = _code_for(exc, status, f"{details} {exc}".lower())
    message = _MESSAGES.get(
        code,
        "{service} image generation failed: "
        + (str(exc).strip() or "unknown provider error"),
    )
    return GeneratorError(
        message.replace("{service}", service),
        provider=service,
        code=code,
        status_code=status,
    )


def _code_for(exc: Exception, status: int | None, words: str) -> str:
    # OpenAI answers a withdrawn model with 404 and "model_not_found". The same
    # words on a 403 mean this key may not use it, which is a different fix.
    if (status == 404 and "model" in words) or (
        "model_not_found" in words and status != 403
    ):
        return "model_gone"
    for code, number, signs in _SIGNS:
        if (number is not None and status == number) or any(
            sign in words for sign in signs
        ):
            return code
    return "network" if isinstance(exc, OSError) else "unknown"
