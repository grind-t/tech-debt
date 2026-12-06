import asyncio
from collections.abc import Sequence
from functools import partial
from pathlib import PurePath

from openai_codex import AsyncCodex
from toolkit.boolean import ensure

from tech_debt._entities.agent_config import DEFAULT_CONFIG, AgentConfig
from tech_debt._entities.defect import Defect
from tech_debt._stateful_effects.codex_session import CodexSession
from tech_debt._stateless_effects.create_app_context import create_app_context
from tech_debt._stateless_effects.list_search_files import list_search_files
from tech_debt._stateless_workflows.search_tech_debt import (
    search_tech_debt as _search_tech_debt,
)

__all__ = ["AgentConfig", "Defect", "search_tech_debt"]


async def search_tech_debt(
    paths: Sequence[PurePath],
    *,
    config: AgentConfig = DEFAULT_CONFIG,
    max_agents: int = 10,
) -> list[Defect]:
    ensure(paths, "Search paths must not be empty")
    ensure(max_agents >= 1, "max_agents must be greater than zero")
    files = await asyncio.to_thread(list_search_files, paths)
    ctx = create_app_context()

    codex = AsyncCodex()
    try:
        return await _search_tech_debt(
            partial(CodexSession.create, codex, config),
            files,
            max_agents=max_agents,
            ctx=ctx,
        )
    finally:
        await codex.close()
