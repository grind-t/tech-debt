from collections.abc import Sequence
from pathlib import PurePath

from tech_debt._entities.language import DEFAULT_LANGUAGE, Language


def get_search_step_prompt(
    paths: Sequence[PurePath], language: Language = DEFAULT_LANGUAGE
) -> str:
    locations = ", ".join(map(str, paths))
    if language == "ru":
        return f"Поищи технический долг в {locations}"
    return f"Search for technical debt in {locations}"
