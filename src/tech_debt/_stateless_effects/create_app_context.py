import logging
from dataclasses import dataclass

from tech_debt._entities.app_context import AppContext
from tech_debt._entities.language import Language
from tech_debt._entities.logger import Logger
from tech_debt._stateless_effects.get_app_language import get_app_language


@dataclass
class _StandardLogger:
    logger: logging.Logger

    def log_info(self, message: str, /) -> None:
        self.logger.info(message)

    def log_error(self, message: str, /) -> None:
        self.logger.error(message)


@dataclass
class _DefaultAppContext:
    language: Language
    logger: Logger


def create_app_context() -> AppContext:
    return _DefaultAppContext(
        get_app_language(), _StandardLogger(logging.getLogger("tech_debt"))
    )
