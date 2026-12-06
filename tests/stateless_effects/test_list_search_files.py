from tech_debt._stateless_computations.distribute_files import distribute_files
from tech_debt._stateless_effects.list_search_files import list_search_files


def test_search_file_distribution_uses_line_counts(tmp_path):
    root = tmp_path.resolve()
    long_line = root / "long_line.txt"
    long_line.write_bytes(b"x" * 100)

    directory = root / "src"
    directory.mkdir()
    many_lines = directory / "many_lines.py"
    many_lines.write_bytes(b"a\r\n\r\nb\r\n")
    two_lines = directory / "two_lines.py"
    two_lines.write_bytes(b"a\n\xff")
    empty = directory / "empty.py"
    empty.touch()

    files = list_search_files([long_line, directory])

    assert files == {long_line: 1, many_lines: 3, two_lines: 2, empty: 0}
    assert distribute_files(files, 2) == [[many_lines, empty], [two_lines, long_line]]
