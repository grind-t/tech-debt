from collections.abc import Mapping
from heapq import heappop, heappush
from pathlib import PurePath


def distribute_files(
    files: Mapping[PurePath, int],
    parallelism: int,
) -> list[list[PurePath]]:
    """Balance files by line count in up to ``parallelism`` non-empty scopes."""
    if parallelism < 1:
        raise ValueError("parallelism must be greater than zero")
    if not files:
        return []
    parallelism = min(parallelism, len(files))
    if parallelism == 1:
        return [list(files)]

    scopes: list[list[PurePath]] = [[] for _ in range(parallelism)]
    loads = [(0, 0, index) for index in range(parallelism)]
    for path, line_count in sorted(files.items(), key=lambda item: (-item[1], item[0])):
        total_lines, file_count, index = heappop(loads)
        scopes[index].append(path)
        heappush(loads, (total_lines + line_count, file_count + 1, index))
    return scopes
