"""Language of the text the backend itself writes (catalog: `app.messages`).

Two different languages are in play:

* messages answering a request follow the caller's UI (`Accept-Language`);
  without a request (Celery workers) they use `DEFAULT_LANGUAGE`;
* text saved in an ontology is shared by every user, so it follows the
  instance (`content_language`), never whoever triggered the build.
"""
from contextvars import ContextVar

from app.config import settings
from app.messages import MESSAGES

LANGUAGES = ("it", "en", "zh")
_OUTPUT_LANGUAGES = {
    "italian": "it", "italiano": "it", "it": "it",
    "english": "en", "inglese": "en", "en": "en",
    "chinese": "zh", "cinese": "zh", "zh": "zh", "中文": "zh",
}

LANGUAGE_NAMES = {"it": "Italian", "en": "English", "zh": "Chinese"}

_request_language: ContextVar[str | None] = ContextVar("request_language", default=None)


def _default_language() -> str:
    return settings.default_language if settings.default_language in LANGUAGES else "en"


def request_language() -> str:
    """Language of the current request's UI, or the default one outside a request."""
    return _request_language.get() or _default_language()


def content_language() -> str:
    """Language of generated text that is stored with the ontology."""
    return _OUTPUT_LANGUAGES.get(settings.llm_output_language.strip().lower()) or _default_language()


def tr(key: str, *, language: str | None = None, **values) -> str:
    """Message `key` in `language`, by default the one of the current request."""
    language = language or _request_language.get() or _default_language()
    return MESSAGES[key][language].format(**values)


def tr_content(key: str, **values) -> str:
    """Message `key` in the language of the stored ontology text."""
    return tr(key, language=content_language(), **values)


def variants(key: str, **values) -> list[str]:
    """Message `key` in every language, to recognize text stored earlier."""
    return [text.format(**values) for text in MESSAGES[key].values()]


def parse_accept_language(header: str) -> str | None:
    """First supported language of an `Accept-Language` header, by weight."""
    choices = []
    for item in header.split(","):
        tag, _, params = item.strip().partition(";")
        language = tag.strip().lower().split("-")[0]
        if language not in LANGUAGES:
            continue
        try:
            weight = float(params.strip().removeprefix("q=")) if params else 1.0
        except ValueError:
            continue
        choices.append((weight, language))
    return max(choices, key=lambda c: c[0])[1] if choices else None


class LanguageMiddleware:
    """Makes the caller's language available to `tr` for the whole request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        header = dict(scope["headers"]).get(b"accept-language", b"").decode("latin-1")
        token = _request_language.set(parse_accept_language(header))
        try:
            await self.app(scope, receive, send)
        finally:
            _request_language.reset(token)
