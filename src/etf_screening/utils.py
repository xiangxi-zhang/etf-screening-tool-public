"""Small, reusable helpers for project scripts."""

from pathlib import Path
from typing import Union

PathLike = Union[str, Path]


def ensure_directory(path: PathLike) -> Path:
    """Create a directory and any missing parent folders, then return its path."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def print_section(title: str) -> None:
    """Print a clear section heading for beginner-friendly console output."""
    border = "=" * len(title)
    print(f"\n{title}\n{border}")
