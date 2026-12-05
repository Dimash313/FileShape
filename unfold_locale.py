"""Isolated language-only contract for FileUnfold's RU/EN surfaces."""

import re
from typing import Final, Literal, TypeGuard


Locale = Literal["ru", "en"]
_SUPPORTED_LOCALES: Final[frozenset[Locale]] = frozenset(("ru", "en"))
_DEFAULT_LOCALE: Final[Locale] = "en"
_PLATFORM_TAG = re.compile(r"([A-Za-z]{2})(?:-(?:[A-Za-z]{2}|[0-9]{3}))?")


class UnsupportedLocaleRoute(ValueError):
    """The explicit route segment is outside the canonical locale allowlist."""


def _is_supported(value: object) -> TypeGuard[Locale]:
    return type(value) is str and len(value) == 2 and value in _SUPPORTED_LOCALES


def _platform_locale(value: object) -> Locale | None:
    if type(value) is not str or len(value) > 6:
        return None
    tag = _PLATFORM_TAG.fullmatch(value)
    if tag is None:
        return None
    language = tag[1].lower()
    return language if _is_supported(language) else None


def resolve_locale(
    *,
    route: str | None = None,
    manual: str | None = None,
    saved: str | None = None,
    platform: str | None = None,
) -> Locale:
    """Resolve one display language without reading or updating any state."""
    if route is not None:
        if not _is_supported(route):
            raise UnsupportedLocaleRoute("Unsupported explicit locale route")
        return route
    if _is_supported(manual):
        return manual
    if _is_supported(saved):
        return saved
    return _platform_locale(platform) or _DEFAULT_LOCALE
