"""Do two query results match? BIRD's rule, written once for the gold cache, the runner and the scorer (D32).

BIRD's evaluation script (`bird/llm/src/evaluation.py`, DAMO-ConvAI commit dec31ae, read 2026-11-08) scores a
prediction 1 when ``set(predicted_rows) == set(gold_rows)``: row order and duplicate rows are ignored. `rows_match` is
that comparison. `rows_digest` is a short fingerprint with the same meaning, so a run record can carry it instead of
every row (D26: one gold result has 278,230 rows): two results match exactly when their digests are equal.

The digest follows Python's equality, not the text of the values. In a Python set ``1``, ``1.0`` and ``True`` are one
value, and so are ``0.0`` and ``-0.0``, so a whole-number float is turned into an int before hashing. Strings and bytes
are never equal to each other or to numbers, so each value is tagged with its kind. SQLite never returns NaN (it stores
NULL instead), so the one place Python sets are odd (a NaN is unequal to itself) cannot arise.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from typing import Any

__all__ = ["rows_digest", "rows_match"]


def rows_match(a: Iterable[Sequence[Any]], b: Iterable[Sequence[Any]]) -> bool:
    """BIRD's comparison: the same set of rows, whatever the order and however many duplicates."""
    return {tuple(r) for r in a} == {tuple(r) for r in b}


def rows_digest(rows: Iterable[Sequence[Any]]) -> str:
    """A sha256 hex digest of the set of rows. Equal digests mean `rows_match` is true, and the reverse."""
    canonical = sorted(
        {json.dumps([_value(v) for v in r], ensure_ascii=False) for r in rows}
    )
    h = hashlib.sha256()
    for line in canonical:
        h.update(line.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _value(v: Any) -> list[Any]:
    """A JSON-safe form of one SQLite value that is equal for two values exactly when Python says they are equal."""
    if v is None:
        return ["n"]
    # Ints are kept as text, because JSON readers may round big ones.
    if isinstance(v, bool | int):
        return ["i", str(int(v))]
    if isinstance(v, float):
        # Exact: Python compares an int and a float without rounding, and so does int(v).
        if math.isfinite(v) and v.is_integer():
            return ["i", str(int(v))]
        # repr round-trips, so two other floats are equal exactly when their reprs are.
        return ["f", repr(v)]
    if isinstance(v, str):
        return ["s", v]
    if isinstance(v, bytes | bytearray | memoryview):
        return ["b", bytes(v).hex()]
    raise TypeError(f"not a SQLite value: {v!r} ({type(v).__name__})")
