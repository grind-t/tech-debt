from tech_debt._entities.language import DEFAULT_LANGUAGE, Language


def get_format_step_prompt(language: Language = DEFAULT_LANGUAGE) -> str:
    if language == "ru":
        return "Оформи все находки по заданной схеме."
    return "Format all findings according to the provided schema."
