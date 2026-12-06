import asyncio
from collections.abc import Sequence
from functools import partial
from pathlib import PurePath

from openai_codex import AsyncCodex
from toolkit.boolean import ensure

from tech_debt._entities.agent_config import DEFAULT_CONFIG, AgentConfig
from tech_debt._entities.app_context import AppContext
from tech_debt._entities.defect import Defect
from tech_debt._entities.language import DEFAULT_LANGUAGE, Language
from tech_debt._entities.logger import Logger
from tech_debt._stateful_effects.codex_session import CodexSession
from tech_debt._stateless_effects.create_app_context import create_app_context
from tech_debt._stateless_effects.get_app_language import get_app_language
from tech_debt._stateless_effects.list_search_files import list_search_files
from tech_debt._stateless_workflows.search_tech_debt import (
    search_tech_debt as _search_tech_debt,
)

__all__ = [
    "DEFAULT_LANGUAGE",
    "AgentConfig",
    "AppContext",
    "Defect",
    "Language",
    "Logger",
    "get_app_language",
    "search_tech_debt",
]


async def search_tech_debt(
    paths: Sequence[PurePath],
    *,
    config: AgentConfig = DEFAULT_CONFIG,
    parallelism: int = 1,
) -> list[Defect]:
    ensure(parallelism >= 1, "parallelism must be greater than zero")
    ensure(paths, "Search paths must not be empty")
    files = await asyncio.to_thread(list_search_files, paths)
    ctx = create_app_context()

    codex = AsyncCodex()
    try:
        return await _search_tech_debt(
            partial(CodexSession.create, codex, config),
            files,
            parallelism,
            ctx=ctx,
        )
    finally:
        await codex.close()
