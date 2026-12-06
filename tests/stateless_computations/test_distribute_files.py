from collections import Counter
from pathlib import PurePath, PurePosixPath

from tech_debt._stateless_computations.distribute_files import distribute_files


def _assert_valid_distribution(files, parallelism, distribution):
    assert len(distribution) == min(parallelism, len(files))
    assert all(distribution)
    assert Counter(path for scope in distribution for path in scope) == Counter(
        files.keys()
    )


def test_distribute_files_balances_files_in_nested_folders():
    root = PurePosixPath("/project")
    api = root / "orders/api"
    domain = root / "orders/domain"
    billing = root / "billing"
    reports = root / "reports"
    files: dict[PurePath, int] = {
        api / "endpoint.py": 8,
        domain / "order.py": 4,
        billing / "adapter.py": 6,
        reports / "report.py": 2,
    }

    distribution = distribute_files(files, 2)

    _assert_valid_distribution(files, 2, distribution)
    assert distribution == [
        [api / "endpoint.py", reports / "report.py"],
        [billing / "adapter.py", domain / "order.py"],
    ]


def test_distribute_files_keeps_long_file_in_one_scope():
    root = PurePosixPath("/project")
    orders = root / "orders"
    billing = root / "billing"
    reports = root / "reports"
    files: dict[PurePath, int] = {
        orders / "order.py": 12,
        billing / "adapter.py": 6,
        reports / "report.py": 2,
    }

    distribution = distribute_files(files, 2)

    _assert_valid_distribution(files, 2, distribution)
    assert distribution == [
        [orders / "order.py"],
        [billing / "adapter.py", reports / "report.py"],
    ]


def test_distribute_files_assigns_flat_files_to_the_current_lightest_scope():
    root = PurePosixPath("/project")
    eight, seven, six, five, four = (
        root / f"{line_count}_lines.py" for line_count in (8, 7, 6, 5, 4)
    )
    files: dict[PurePath, int] = {eight: 8, seven: 7, six: 6, five: 5, four: 4}

    distribution = distribute_files(files, 2)

    _assert_valid_distribution(files, 2, distribution)
    # Both scopes reach 13 lines with two files each. The first gets the last file.
    assert distribution == [[eight, five, four], [seven, six]]


def test_distribute_files_uses_all_scopes_for_empty_files():
    root = PurePosixPath("/project")
    singleton = root / "a/nested/only.py"
    pair = root / "b" / "nested"
    first, second = pair / "first.py", pair / "second.py"
    files: dict[PurePath, int] = {
        singleton: 0,
        second: 0,
        first: 0,
    }

    distribution = distribute_files(files, 3)

    _assert_valid_distribution(files, 3, distribution)
    assert distribution == [[singleton], [first], [second]]


def test_distribute_files_orders_equal_line_counts_by_path():
    root = PurePosixPath("/project/src")
    module = root / "module" / "main.py"
    readme = root.parent / "README"
    files: dict[PurePath, int] = {readme: 3, module: 3}
    expected = [[readme], [module]]

    distribution = distribute_files(files, 2)

    _assert_valid_distribution(files, 2, distribution)
    assert distribution == expected
    assert distribute_files(dict(reversed(files.items())), 2) == expected


def test_distribute_files_caps_scopes_at_the_number_of_files(subtests):
    root = PurePosixPath("/project")
    first, second = root / "first.py", root / "second.py"
    cases: list[tuple[dict[PurePath, int], list[list[PurePath]]]] = [
        ({}, []),
        ({first: 42}, [[first]]),
        ({first: 42, second: 10}, [[first], [second]]),
    ]
    for files, expected in cases:
        with subtests.test(file_count=len(files)):
            distribution = distribute_files(files, 3)

            _assert_valid_distribution(files, 3, distribution)
            assert distribution == expected
