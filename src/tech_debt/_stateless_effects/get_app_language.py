import locale
import os

from tech_debt._entities.language import DEFAULT_LANGUAGE, Language


def get_app_language() -> Language:
    configured_language = _parse_language(os.getenv("TECH_DEBT_APP_LANG"))
    if configured_language is not None:
        return configured_language

    try:
        locale_name, _ = locale.getlocale()
    except ValueError:
        return DEFAULT_LANGUAGE

    return _parse_language(locale_name) or DEFAULT_LANGUAGE


def _parse_language(value: str | None) -> Language | None:
    language = (value or "").strip().replace("-", "_").partition("_")[0].lower()
    match language:
        case "ru" | "russian":
            return "ru"
        case "en" | "english":
            return "en"
        case _:
            return None
