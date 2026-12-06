import asyncio
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from pydantic import TypeAdapter

import tech_debt
from tech_debt._entities.defect import Defect
from tech_debt._entities.formatted_findings import FormattedFindings
from tech_debt._entities.language import DEFAULT_LANGUAGE
from tech_debt._entities.logger import Logger
from tech_debt._entities.minimal_findings import MinimalFindings
from tech_debt._stateless_computations.distribute_files import distribute_files
from tech_debt._stateless_computations.get_format_step_prompt import (
    get_format_step_prompt,
)
from tech_debt._stateless_computations.get_search_step_prompt import (
    get_search_step_prompt,
)
from tech_debt._stateless_workflows.search_tech_debt import (
    AgentSession,
    search_tech_debt,
)

_PROJECT = PurePosixPath("/project")
_DISTRIBUTE_FILES = "tech_debt._stateless_workflows.search_tech_debt.distribute_files"


async def _run_search(create_session, files, *, language=DEFAULT_LANGUAGE, logger=None):
    return await search_tech_debt(
        create_session,
        files,
        max_agents=10,
        ctx=SimpleNamespace(
            language=language,
            logger=Mock(spec_set=Logger) if logger is None else logger,
        ),
    )


def test_public_search_respects_default_and_custom_max_agents(tmp_path, subtests):
    for index in range(12):
        (tmp_path / f"part_{index}.py").write_bytes(b"x\n" * 2_000)

    for max_agents, agent_count in [(None, 10), (2, 2), (12, 12)]:
        with subtests.test(max_agents=max_agents):
            client = Mock(close=AsyncMock())
            create_session = AsyncMock(
                side_effect=[_session([]) for _ in range(agent_count)]
            )
            with (
                patch("tech_debt.AsyncCodex", return_value=client),
                patch("tech_debt.CodexSession.create", create_session),
            ):
                search = (
                    tech_debt.search_tech_debt([tmp_path])
                    if max_agents is None
                    else tech_debt.search_tech_debt([tmp_path], max_agents=max_agents)
                )
                assert asyncio.run(search) == []

            assert create_session.await_count == agent_count
            client.close.assert_awaited_once_with()


def test_search_tech_debt_selects_and_logs_agent_count(subtests):
    cases = {
        "empty_files": ([0, 0], 1),
        "exact_line_budget": ([1_000, 1_000], 1),
        "above_line_budget": ([1_000, 1_001], 2),
        "multiple_search_sessions": ([2_000] * 5, 5),
        "limited_by_file_count": ([20_000, 20], 2),
        "limited_by_agent_cap": ([2_000] * 12, 10),
    }
    for name, (line_counts, agent_count) in cases.items():
        with subtests.test(msg=name):
            search_sessions = [_session([]) for _ in range(agent_count)]
            create_session = AsyncMock(side_effect=search_sessions)
            logger = Mock(spec_set=Logger)
            files = {
                _PROJECT / "src" / f"part_{index}.py": lines
                for index, lines in enumerate(line_counts)
            }

            result = asyncio.run(_run_search(create_session, files, logger=logger))

            assert result == []
            assert create_session.await_count == agent_count
            logger.log_info.assert_called_once_with(
                f"Selected {agent_count} search agent(s) for {len(files)} file(s) "
                f"with {sum(line_counts)} line(s)."
            )


def test_search_tech_debt_uses_distribution_for_single_search_session():
    session = _session([])
    create_session = AsyncMock(side_effect=[session])

    files = {_PROJECT / "src/main.py": 12, _PROJECT / "src/service.py": 42}
    with patch(_DISTRIBUTE_FILES, wraps=distribute_files) as distribute:
        asyncio.run(_run_search(create_session, files))

    distribute.assert_called_once_with(files, 1)
    create_session.assert_awaited_once_with()
    actual_prompts = [call.args[0] for call in session.next_turn.await_args_list]
    assert actual_prompts == [
        "Search for technical debt in /project/src/main.py, /project/src/service.py",
        "Format all findings according to the provided schema.",
    ]


def test_search_tech_debt_awaits_all_prompts_in_order_for_each_search_scope(subtests):
    files = {
        _PROJECT / "src/billing.py": 2_000,
        _PROJECT / "src/orders.py": 2_000,
        _PROJECT / "src/reports.py": 2_000,
    }
    search_sessions = [_session([]) for _ in files]
    create_session = AsyncMock(side_effect=search_sessions)

    asyncio.run(
        _run_search(
            create_session,
            files,
            language="ru",
        )
    )

    for index, (session, file) in enumerate(zip(search_sessions, files, strict=True)):
        with subtests.test(session=index):
            actual_prompts = [
                call.args[0] for call in session.next_turn.await_args_list
            ]
            assert actual_prompts == [
                get_search_step_prompt([file], "ru"),
                get_format_step_prompt("ru"),
            ]
            schemas = [
                call.args[1].json_schema() for call in session.next_turn.await_args_list
            ]
            assert schemas == [
                MinimalFindings.model_json_schema(),
                FormattedFindings.model_json_schema(),
            ]


def test_search_tech_debt_groups_errors_from_a_single_session():
    session = _session([])
    session.next_turn.side_effect = RuntimeError("Search session failed")
    files = {_PROJECT / "src/main.py": 12}

    with pytest.RaisesGroup(
        pytest.RaisesExc(RuntimeError, match="Search session failed")
    ):
        asyncio.run(_run_search(AsyncMock(return_value=session), files))


def test_search_tech_debt_aborts_before_starting_sessions_if_distribution_fails():
    files = {_PROJECT / "src/only.py": 42}
    create_session = AsyncMock()
    with (
        patch(
            _DISTRIBUTE_FILES, side_effect=ValueError("distribution failed")
        ) as distribute,
        pytest.raises(ValueError, match="distribution failed"),
    ):
        asyncio.run(_run_search(create_session, files))

    distribute.assert_called_once_with(files, 1)
    create_session.assert_not_called()


def test_search_tech_debt_skips_sessions_when_there_are_no_files():
    create_session = AsyncMock()
    logger = Mock(spec_set=Logger)

    assert asyncio.run(_run_search(create_session, {}, logger=logger)) == []
    create_session.assert_not_called()
    logger.log_info.assert_called_once_with(
        "Selected 0 search agent(s) for 0 file(s) with 0 line(s)."
    )


def _defect(description):
    return Defect.model_validate(
        {
            "description": description,
            "location": "src/orders.py",
            "type": "Duplicated Code (Fowler, Refactoring, 2nd ed.)",
            "characteristic": "Maintainability",
            "subcharacteristic": "Modifiability",
            "risks": {
                "most_likely": {
                    "event": "A maintainer changes duplicated code",
                    "consequence": "Changes require repeated edits and reviews",
                    "likelihood": "High",
                    "severity": "Minor",
                },
                "worst_credible": None,
            },
        }
    )


def _session(defects):
    minimal_findings = MinimalFindings.model_validate(
        {
            "findings": [
                defect.model_dump(include={"description", "location"})
                for defect in defects
            ]
        }
    )
    return Mock(
        spec_set=AgentSession,
        next_turn=AsyncMock(
            side_effect=[minimal_findings, FormattedFindings(result=defects)]
        ),
    )


def test_search_tech_debt_returns_formatted_findings_including_very_low_risks():
    very_low = _defect("Finding with an unrealistic risk")
    very_low.risks.most_likely.likelihood = "Very low"
    confirmed = _defect("Confirmed defect")
    session = _session([very_low, confirmed])

    files = {_PROJECT / "src/main.py": 42, _PROJECT / "tests/test_main.py": 12}

    result = asyncio.run(_run_search(AsyncMock(return_value=session), files))

    assert result == [very_low, confirmed]
    calls = session.next_turn.await_args_list
    assert len(calls) == 2
    assert calls[0].args[0] == (
        "Search for technical debt in /project/src/main.py, /project/tests/test_main.py"
    )
    assert isinstance(calls[0].args[1], TypeAdapter)
    assert calls[0].args[1].json_schema() == MinimalFindings.model_json_schema()
    assert isinstance(calls[1].args[1], TypeAdapter)
    assert calls[1].args[1].json_schema() == FormattedFindings.model_json_schema()


def test_search_tech_debt_returns_all_findings_in_scope_order():
    orders = _defect("Orders defect")
    shared = _defect("Finding reported by both scopes")
    billing = _defect("Billing defect")
    findings = [[orders, shared], [shared, billing]]
    search_sessions = [_session(result) for result in findings]
    create_session = AsyncMock(side_effect=search_sessions)

    files = {_PROJECT / "src/orders.py": 2_000, _PROJECT / "src/service.py": 2_000}

    result = asyncio.run(_run_search(create_session, files))

    assert create_session.await_count == 2
    assert result == [orders, shared, shared, billing]
