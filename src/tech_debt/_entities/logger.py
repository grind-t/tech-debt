from typing import Protocol


class Logger(Protocol):
    def log_info(self, message: str, /) -> None: ...

    def log_error(self, message: str, /) -> None: ...
