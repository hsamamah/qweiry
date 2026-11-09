"""The gold cache: every gold query run once, its rows stored, so scoring never re-runs one (T5).

This is the answer key, materialised. Each question that ships gold SQL has one entry, keyed on `uid` (D23). An entry
holds the status of the run and, when it finished, every row, the output column names and the `(table, column)` pairs
the query read (which the answerability check needs).

The status is one of:

* ``ok``: the query finished; `rows` is every row, with no cap (D26).
* ``timeout``: the query did not finish in `timeout_s`. The question is excluded and counted, never fixed (D26).
* ``error``: SQLite refused the query or could not read a value (for example a text column that is not valid UTF-8).
  Also excluded and counted, with SQLite's message kept.

The cache is one file per benchmark, ``data/gold/<benchmark>.jsonl``, one entry per line. It is written whole and
swapped into place, so an interrupted build leaves the previous file untouched. `build_gold` skips a `uid` already in
the file, so adding questions later does not re-run the old ones.

The cache does not decide what counts as equal to gold: that rule is one per benchmark and lives with the scorer (D22).
"""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qweiry.database import Database
from qweiry.models import Dataset
from qweiry.paths import data_dir

__all__ = ["GoldEntry", "build_gold", "gold_path", "read_gold"]

OK, TIMEOUT, ERROR = "ok", "timeout", "error"


@dataclass(frozen=True)
class GoldEntry:
    uid: str
    db_id: str
    status: str  # "ok" | "timeout" | "error"
    rows: list[tuple] | None  # every row when ok, else None
    columns: list[str]
    reads: frozenset[tuple[str, str]]  # lower-cased (table, column) pairs
    error: str | None  # SQLite's message when status is not ok


def gold_path(benchmark: str, root: Path | str | None = None) -> Path:
    """``<data>/gold/<benchmark>.jsonl``; `root` replaces the data directory (tests use this)."""
    base = Path(root) if root is not None else data_dir()
    return base / "gold" / f"{benchmark}.jsonl"


def read_gold(benchmark: str, root: Path | str | None = None) -> dict[str, GoldEntry]:
    """Every cached entry by `uid`. A benchmark that has no cache yet reads as empty."""
    path = gold_path(benchmark, root)
    if not path.exists():
        return {}
    entries = {}
    with path.open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            try:
                entry = _decode(json.loads(line))
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(f"{path}, line {n}: not a gold entry ({e})") from e
            entries[entry.uid] = entry
    return entries


def build_gold(
    ds: Dataset,
    *,
    timeout_s: float,
    root: Path | str | None = None,
) -> Counter[str]:
    """Run every gold query in `ds` that is not cached yet, and write the cache.

    `timeout_s` has no default, so every caller states it (30 s for the pilot, D26). Returns the counts for the whole
    cache after the build: one per status, plus ``no_gold`` for questions that ship no gold SQL (24 of 135 Spider
    2.0-lite local tasks have it). Those are not entries; they are only counted so nobody mistakes them for a failure.
    """
    entries = read_gold(ds.benchmark, root)
    for q in ds.questions:
        if q.gold_sql is None or q.uid in entries:
            continue
        result = Database.from_dataset(ds, q.db_id).run_sql(
            q.gold_sql, timeout_s=timeout_s
        )
        if result.timed_out:
            status = TIMEOUT
        elif result.error is not None:
            status = ERROR
        else:
            status = OK
        entries[q.uid] = GoldEntry(
            uid=q.uid,
            db_id=q.db_id,
            status=status,
            rows=result.rows,
            columns=result.columns,
            reads=result.reads,
            error=result.error,
        )
    _write(ds.benchmark, entries, root)
    wanted = {q.uid for q in ds.questions if q.gold_sql is not None}
    counts = Counter(e.status for uid, e in entries.items() if uid in wanted)
    counts["no_gold"] = sum(q.gold_sql is None for q in ds.questions)
    return counts


def _write(
    benchmark: str, entries: dict[str, GoldEntry], root: Path | str | None
) -> None:
    path = gold_path(benchmark, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".jsonl.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for entry in entries.values():
            fh.write(json.dumps(_encode(entry), ensure_ascii=False) + "\n")
    os.replace(tmp, path)


# SQLite values are None, int, float, str or bytes. JSON has no bytes, so a bytes value is stored as
# {"$bytes": "<hex>"} and turned back on read; nothing else needs a tag.
def _encode_value(v: Any) -> Any:
    return {"$bytes": v.hex()} if isinstance(v, bytes) else v


def _decode_value(v: Any) -> Any:
    return bytes.fromhex(v["$bytes"]) if isinstance(v, dict) else v


def _encode(e: GoldEntry) -> dict[str, Any]:
    return {
        "uid": e.uid,
        "db_id": e.db_id,
        "status": e.status,
        "rows": None
        if e.rows is None
        else [[_encode_value(v) for v in r] for r in e.rows],
        "columns": e.columns,
        "reads": sorted([t, c] for t, c in e.reads),
        "error": e.error,
    }


def _decode(d: dict[str, Any]) -> GoldEntry:
    rows = d["rows"]
    return GoldEntry(
        uid=d["uid"],
        db_id=d["db_id"],
        status=d["status"],
        rows=None
        if rows is None
        else [tuple(_decode_value(v) for v in r) for r in rows],
        columns=d["columns"],
        reads=frozenset((t, c) for t, c in d["reads"]),
        error=d["error"],
    )
