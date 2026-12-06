from collections.abc import Sequence
from pathlib import Path, PurePath


def list_search_files(paths: Sequence[PurePath]) -> dict[PurePath, int]:
    """Collect canonical paths and line counts without following directory symlinks."""
    try:
        roots = [Path(path).expanduser().resolve(strict=True) for path in paths]
    except OSError as error:
        raise ValueError(f"Cannot resolve search paths: {error}") from error

    files: dict[PurePath, int] = {}
    for root in roots:
        if root.is_file():
            if root not in files:
                files[root] = _count_lines(root)
            continue
        for directory, _, names in root.walk(on_error=_raise_walk_error):
            for name in names:
                file = directory / name
                if file.is_file():
                    resolved = file.resolve(strict=True)
                    if resolved not in files and any(
                        resolved.is_relative_to(source) for source in roots
                    ):
                        files[resolved] = _count_lines(resolved)
    return files


def _count_lines(path: Path) -> int:
    with path.open("rb") as file:
        return sum(1 for _ in file)


def _raise_walk_error(error: OSError) -> None:
    raise error
