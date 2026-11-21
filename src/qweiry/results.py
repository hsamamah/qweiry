"""Results log: one JSONL record per agent call (decision D7, still proposed).

Two outputs, never mixed:

* ``results/<run_id>.jsonl``: one record per agent call. Scoring, the runner and
  resume read only this, and key on ``uid`` (a plain string such as ``"bird:0"``).
* ``logs/run-<run_id>.log``: standard ``logging``, INFO per item and ERROR on
  failure. Nothing in this module reads it back.

Both locations are relative to a ``root`` argument (default: the current directory).

Append-only: one ``write()`` plus ``flush()`` per record, each record a single line.
A kill can therefore leave at most one torn final line. The reader skips it and
reports it. The writer, when it next opens the file, removes a torn tail before
appending, so a resumed run never glues a new record onto a fragment. That removal
is the only time the writer discards bytes, and it only discards an incomplete
record that was never counted as written.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

from qweiry.paths import find_repo_root

__all__ = [
    "ReadResult",
    "Record",
    "ResultsWriter",
    "close_run_logger",
    "completed_keys",
    "completed_uids",
    "get_run_logger",
    "log_path",
    "read_results",
    "results_path",
]


def _check_run_id(run_id: str) -> str:
    if not isinstance(run_id, str) or not run_id or "/" in run_id or "\\" in run_id:
        raise ValueError(
            f"run_id must be a non-empty string without path separators: {run_id!r}"
        )
    if run_id in {".", ".."}:
        raise ValueError(f"invalid run_id: {run_id!r}")
    return run_id


def _root(root: Path | str | None) -> Path:
    """`root`, or the repo root, so a notebook's cwd does not decide where results land."""
    return Path(root) if root is not None else find_repo_root(Path.cwd().resolve())


def results_path(run_id: str, root: Path | str | None = None) -> Path:
    return _root(root) / "results" / f"{_check_run_id(run_id)}.jsonl"


def log_path(run_id: str, root: Path | str | None = None) -> Path:
    return _root(root) / "logs" / f"run-{_check_run_id(run_id)}.log"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Record:
    """One agent call. ``rounds`` items are dicts shaped like
    ``{"reply": str, "sql": str | None, "error": str | None, "rows_read": int}``
    (the pilot may add keys before the shape is frozen). Everything is JSON-native.
    """

    run_id: str
    benchmark: str
    uid: str
    variant: str  # "untouched" | "schematic" | "destructive"
    prompt_version: str
    model: str
    # Kept for notebooks 02 and 06, which read it when re-rendering. The runner leaves it None: categories are derived at
    # scoring, never at logging (D7, agreed 2026-11-11).
    outcome: str | None = None
    rounds: list[dict[str, Any]] = field(default_factory=list)
    attempt: int = 1
    created_at: str = field(default_factory=_now)
    # Free-form, JSON-native per-benchmark detail (the pilot puts its variant tags,
    # token counts and latency here) so the fixed top-level shape stays small.
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _check_run_id(self.run_id)
        if not isinstance(self.uid, str) or not self.uid:
            raise TypeError(f"uid must be a non-empty str, got {self.uid!r}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build a record; keys this version does not know go to `meta["unrecognised"]`.

        A record written by a newer shape must not make resume raise, and must not lose data.
        """
        if not isinstance(data, dict):
            raise TypeError(
                f"a record must be a JSON object, got {type(data).__name__}"
            )
        known = {f.name for f in fields(cls)}
        extra = {k: v for k, v in data.items() if k not in known}
        kept = {k: v for k, v in data.items() if k in known}
        if extra:
            kept["meta"] = {**kept.get("meta", {}), "unrecognised": extra}
        return cls(**kept)


@dataclass
class ReadResult:
    records: list[Record]
    truncated: bool  # a torn final line was skipped
    truncated_text: str | None = None  # what was skipped (decoded, may be partial)


def _split_tail(data: bytes) -> tuple[bytes, bytes]:
    """(complete lines, tail after the last newline)."""
    cut = data.rfind(b"\n") + 1
    return data[:cut], data[cut:]


def _parses(raw: bytes) -> bool:
    try:
        return isinstance(json.loads(raw.decode("utf-8")), dict)
    except UnicodeDecodeError, json.JSONDecodeError:
        return False


def read_results(run_id: str, root: Path | str | None = None) -> ReadResult:
    """Read every record of a run. A missing file is an empty run.

    A torn final line (no newline and not valid JSON) is skipped and reported via
    ``truncated``. An undecodable line anywhere else is real corruption and raises
    ``ValueError`` naming the line, because skipping it would silently lose a record.
    """
    path = results_path(run_id, root)
    if not path.exists():
        return ReadResult([], False)
    complete, tail = _split_tail(path.read_bytes())
    records: list[Record] = []
    for n, raw in enumerate(complete.split(b"\n")[:-1], start=1):
        if not raw.strip():
            continue
        try:
            records.append(Record.from_dict(json.loads(raw.decode("utf-8"))))
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as e:
            raise ValueError(f"{path}: corrupt record on line {n}: {e}") from e
    truncated, text = False, None
    if tail.strip():
        if _parses(tail):  # complete record whose newline never landed
            try:
                records.append(Record.from_dict(json.loads(tail.decode("utf-8"))))
            except TypeError as e:
                n = complete.count(b"\n") + 1
                raise ValueError(f"{path}: corrupt record on line {n}: {e}") from e
        else:
            truncated, text = True, tail.decode("utf-8", errors="replace")
    return ReadResult(records, truncated, text)


def completed_keys(run_id: str, root: Path | str | None = None) -> set[tuple[str, str]]:
    """``(uid, variant)`` pairs already written. The pilot's paired design needs the variant."""
    return {(r.uid, r.variant) for r in read_results(run_id, root).records}


def completed_uids(
    run_id: str, root: Path | str | None = None, variant: str | None = None
) -> set[str]:
    """uids already written for a run (for resume), optionally for one variant only.

    Duplicates (the log is append-only, so a retried item appears twice) collapse here.
    """
    return {
        r.uid
        for r in read_results(run_id, root).records
        if variant in (None, r.variant)
    }


class ResultsWriter:
    """Append-only JSONL writer. Use as a context manager or call ``close()``."""

    def __init__(self, run_id: str, root: Path | str | None = None) -> None:
        self.path = results_path(run_id, root)
        self.run_id = run_id
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._repair_tail()
        # newline="\n": one JSON object per line on every platform.
        self._fh = self.path.open("a", encoding="utf-8", newline="\n")

    def _repair_tail(self) -> None:
        if not self.path.exists():
            return
        data = self.path.read_bytes()
        complete, tail = _split_tail(data)
        if not tail:
            return
        with self.path.open("r+b") as fh:
            if _parses(tail):
                fh.seek(0, 2)
                fh.write(b"\n")
            else:
                fh.truncate(len(complete))

    def append(self, record: Record) -> None:
        if record.run_id != self.run_id:
            raise ValueError(
                f"record run_id {record.run_id!r} != writer run_id {self.run_id!r}"
            )
        line = (
            json.dumps(record.to_dict(), ensure_ascii=False, separators=(",", ":"))
            + "\n"
        )
        self._fh.write(line)
        self._fh.flush()

    def extend(self, records: Iterable[Record]) -> None:
        for r in records:
            self.append(r)

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def get_run_logger(run_id: str, root: Path | str | None = None) -> logging.Logger:
    """The run's debug logger, writing to ``logs/run-<run_id>.log``. Idempotent per run_id."""
    path = log_path(run_id, root)
    logger = logging.getLogger(f"qweiry.run.{run_id}")
    if not any(
        getattr(h, "baseFilename", None) == str(path.resolve()) for h in logger.handlers
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


def close_run_logger(run_id: str) -> None:
    logger = logging.getLogger(f"qweiry.run.{run_id}")
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)
