import asyncio
from pathlib import PurePosixPath
from unittest.mock import AsyncMock, Mock, patch

import pytest
from pydantic import TypeAdapter

from tech_debt._entities.defect import Defect
from tech_debt._entities.formatted_findings import FormattedFindings
from tech_debt._entities.minimal_findings import MinimalFindings
from tech_debt._entities.search_tech_debt_prompt import (
    FORMAT_FINDINGS_PROMPT,
    SEARCH_TECH_DEBT_PROMPT,
)
from tech_debt._stateless_computations.distribute_files import distribute_files
from tech_debt._stateless_workflows.search_tech_debt import (
    AgentSession,
    search_tech_debt,
)

_SEARCH_PROMPTS = (
    SEARCH_TECH_DEBT_PROMPT,
    FORMAT_FINDINGS_PROMPT,
)
_PROJECT = PurePosixPath("/project")
_DISTRIBUTE_FILES = "tech_debt._stateless_workflows.search_tech_debt.distribute_files"


async def _run_search(create_session, files, parallelism, *, log_info=None):
    return await search_tech_debt(
        create_session,
        files,
        parallelism,
        log_info=Mock() if log_info is None else log_info,
    )


def test_search_tech_debt_creates_one_session_per_scope(subtests):
    cases = {
        "multiple_search_sessions_boundary": 2,
        "multiple_search_sessions": 5,
    }
    for name, parallelism in cases.items():
        with subtests.test(msg=name, parallelism=parallelism):
            search_sessions = [_session([]) for _ in range(parallelism)]
            create_session = AsyncMock(side_effect=search_sessions)

            files = {
                _PROJECT / "src" / f"part_{index}.py": 1 for index in range(parallelism)
            }

            asyncio.run(_run_search(create_session, files, parallelism))

            assert create_session.await_count == parallelism


def test_search_tech_debt_uses_distribution_for_single_search_session():
    session = _session([])
    create_session = AsyncMock(side_effect=[session])

    files = {_PROJECT / "src/main.py": 12, _PROJECT / "src/service.py": 42}
    with patch(_DISTRIBUTE_FILES, wraps=distribute_files) as distribute:
        asyncio.run(_run_search(create_session, files, parallelism=1))

    distribute.assert_called_once_with(files, 1)
    create_session.assert_awaited_once_with()
    assert session.next_turn.await_count == len(_SEARCH_PROMPTS)
    actual_prompts = [call.args[0] for call in session.next_turn.await_args_list]
    paths = ", ".join(map(str, files))
    expected_prompts = [prompt.format(paths=paths) for prompt in _SEARCH_PROMPTS]
    assert actual_prompts == expected_prompts


def test_search_tech_debt_awaits_all_prompts_in_order_for_each_search_scope(subtests):
    files = {
        _PROJECT / "src/billing.py": 1,
        _PROJECT / "src/orders.py": 1,
        _PROJECT / "src/reports.py": 1,
    }
    search_sessions = [_session([]) for _ in files]
    create_session = AsyncMock(side_effect=search_sessions)

    asyncio.run(
        _run_search(
            create_session,
            files,
            len(search_sessions),
        )
    )

    for index, (session, file) in enumerate(zip(search_sessions, files, strict=True)):
        with subtests.test(session=index):
            assert session.next_turn.await_count == len(_SEARCH_PROMPTS)
            expected_prompts = [
                prompt.format(paths=str(file)) for prompt in _SEARCH_PROMPTS
            ]
            actual_prompts = [
                call.args[0] for call in session.next_turn.await_args_list
            ]
            assert actual_prompts == expected_prompts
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
        asyncio.run(_run_search(AsyncMock(return_value=session), files, parallelism=1))


def test_search_tech_debt_aborts_before_starting_sessions_if_distribution_fails():
    files = {_PROJECT / "src/only.py": 42}
    create_session = AsyncMock()
    with (
        patch(
            _DISTRIBUTE_FILES, side_effect=ValueError("distribution failed")
        ) as distribute,
        pytest.raises(ValueError, match="distribution failed"),
    ):
        asyncio.run(_run_search(create_session, files, parallelism=2))

    distribute.assert_called_once_with(files, 2)
    create_session.assert_not_called()


def test_search_tech_debt_logs_and_uses_reduced_parallelism(subtests):
    files = {_PROJECT / "src/first.py": 20, _PROJECT / "src/second.py": 20}
    for scope_count in range(3):
        with subtests.test(scope_count=scope_count):
            selected = dict(list(files.items())[:scope_count])
            sessions = [_session([]) for _ in selected]
            create_session = AsyncMock(side_effect=sessions)
            log_info = Mock()

            result = asyncio.run(
                _run_search(create_session, selected, parallelism=3, log_info=log_info)
            )

            assert result == []
            log_info.assert_called_once_with(
                f"Reduced parallelism from 3 to {scope_count}."
            )
            assert create_session.await_count == scope_count
            for session, file in zip(sessions, selected, strict=True):
                assert session.next_turn.await_args_list[0].args[0] == (
                    SEARCH_TECH_DEBT_PROMPT.format(paths=str(file))
                )


def test_search_tech_debt_skips_single_session_when_there_are_no_files():
    create_session = AsyncMock()
    log_info = Mock()

    assert asyncio.run(_run_search(create_session, {}, 1, log_info=log_info)) == []
    create_session.assert_not_called()
    log_info.assert_called_once_with("Reduced parallelism from 1 to 0.")


def test_search_tech_debt_rejects_nonpositive_parallelism(subtests):
    cases = {"zero": 0, "negative": -1}
    for name, parallelism in cases.items():
        with subtests.test(msg=name, parallelism=parallelism):
            create_session = AsyncMock()

            with pytest.raises(ValueError, match="parallelism"):
                asyncio.run(
                    _run_search(
                        create_session, {_PROJECT / "src/main.py": 1}, parallelism
                    )
                )

            create_session.assert_not_called()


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


def test_search_tech_debt_returns_formatted_findings_including_not_applicable_risks():
    not_applicable = _defect("Finding with an unrealistic risk")
    not_applicable.risks.most_likely.likelihood = "Not applicable"
    confirmed = _defect("Confirmed defect")
    session = _session([not_applicable, confirmed])

    files = {_PROJECT / "src/main.py": 42, _PROJECT / "tests/test_main.py": 12}

    result = asyncio.run(
        _run_search(AsyncMock(return_value=session), files, parallelism=1)
    )

    assert result == [not_applicable, confirmed]
    calls = session.next_turn.await_args_list
    assert len(calls) == 2
    assert calls[0].args[0] == _SEARCH_PROMPTS[0].format(
        paths=", ".join(map(str, files))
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

    files = {_PROJECT / "src/orders.py": 42, _PROJECT / "src/service.py": 42}

    result = asyncio.run(_run_search(create_session, files, parallelism=2))

    assert create_session.await_count == 2
    assert result == [orders, shared, shared, billing]
