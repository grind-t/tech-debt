from typing import Protocol

from tech_debt._entities.language import Language
from tech_debt._entities.logger import Logger


class AppContext(Protocol):
    language: Language
    logger: Logger
