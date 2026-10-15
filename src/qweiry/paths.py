import os
import tomllib
from pathlib import Path

PROJECT_NAME = "qweiry"


def _is_repo_root(directory: Path) -> bool:
    """A pyproject.toml that declares this project, not just any pyproject.toml.

    The package can be run from another project's directory; its data/ must not be
    mistaken for ours.
    """
    try:
        with (directory / "pyproject.toml").open("rb") as fh:
            return tomllib.load(fh).get("project", {}).get("name") == PROJECT_NAME
    except OSError, tomllib.TOMLDecodeError:
        return False


def find_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if _is_repo_root(candidate):
            return candidate
    raise RuntimeError(
        f"no qweiry pyproject.toml above {start}; run from inside the repo "
        "or set QWEIRY_DATA_DIR"
    )


def data_dir() -> Path:
    """$QWEIRY_DATA_DIR if set, else <repo root>/data.

    data/ is gitignored and exists only in the main checkout, so a git worktree
    must point QWEIRY_DATA_DIR at it. The repo root is found by walking up from
    the current directory, not from this file. The override is expanded and made
    absolute, so a relative value does not change meaning with the cwd.
    """
    override = os.environ.get("QWEIRY_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    return find_repo_root(Path.cwd().resolve()) / "data"
