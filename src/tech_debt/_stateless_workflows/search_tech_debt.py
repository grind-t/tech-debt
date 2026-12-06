import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from pathlib import PurePath
from typing import Final, Protocol, overload

from pydantic import TypeAdapter

from tech_debt._entities.app_context import AppContext
from tech_debt._entities.defect import Defect
from tech_debt._entities.formatted_findings import FormattedFindings
from tech_debt._entities.language import Language
from tech_debt._entities.minimal_findings import MinimalFindings
from tech_debt._stateless_computations.distribute_files import distribute_files
from tech_debt._stateless_computations.get_format_step_prompt import (
    get_format_step_prompt,
)
from tech_debt._stateless_computations.get_search_step_prompt import (
    get_search_step_prompt,
)

_LINES_PER_AGENT: Final = 2_000
_MAX_AGENTS: Final = 10


class AgentSession(Protocol):
    @overload
    async def next_turn[Response](
        self, prompt: str, schema: TypeAdapter[Response], /
    ) -> Response: ...

    @overload
    async def next_turn(self, prompt: str, schema: None = None, /) -> str: ...


async def search_tech_debt(
    create_session: Callable[[], Awaitable[AgentSession]],
    files: Mapping[PurePath, int],
    *,
    ctx: AppContext,
) -> list[Defect]:
    total_lines = sum(files.values())
    target_agents = (total_lines + _LINES_PER_AGENT - 1) // _LINES_PER_AGENT
    agent_count = min(len(files), _MAX_AGENTS, max(1, target_agents))
    distribution = distribute_files(files, agent_count) if agent_count else []
    ctx.logger.log_info(
        f"Selected {agent_count} search agent(s) for {len(files)} file(s) "
        f"with {total_lines} line(s)."
    )

    async with asyncio.TaskGroup() as group:
        searches = [
            group.create_task(
                _search_tech_debt_session(create_session, scope, ctx.language)
            )
            for scope in distribution
        ]
    return [defect for search in searches for defect in search.result()]


async def _search_tech_debt_session(
    create_session: Callable[[], Awaitable[AgentSession]],
    paths: Sequence[PurePath],
    language: Language,
) -> list[Defect]:
    session = await create_session()
    await session.next_turn(
        get_search_step_prompt(paths, language), TypeAdapter(MinimalFindings)
    )
    findings = await session.next_turn(
        get_format_step_prompt(language), TypeAdapter(FormattedFindings)
    )
    return findings.result
