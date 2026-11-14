"""Variants: one question paired with a degraded view of its database (T8, T9, T11, T12).

A `Variant` is a record, not code that runs. It names a question and lists operations (`mutation_ops`); the harness's
`apply_variant` carries them out, and nothing else changes what the agent sees (T10). The database files are never
modified. The record shape and the five operations are in `docs/meetings/2026-11-07-variants.md`.

This module holds four things:

* the record and the check that a record is well formed (T8, T9);
* `destructive_candidates`, which picks the column to hide (T11);
* `check_unanswerable`, which confirms the gold query really fails once the column is hidden (T12, D9);
* `build_variants`, which writes ``data/variants/<benchmark>.jsonl``.

`build_variants` makes two conditions: untouched (the control) and destructive (D9). Misleading variants are built by
hand (T17), and the schematic condition (`drop_fk`) is a discussion item for the next meeting, so neither is built here
although the record accepts both.

`verified` is never set here. D9 asks for a manual review after the check passes (`bird:800` passed it and was still
answerable another way), so a person sets it, and a rebuild keeps every record already in the file for that reason.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Self

from qweiry.database import Database, Schema
from qweiry.descriptions import Description
from qweiry.gold import GoldEntry, read_gold
from qweiry.jsonl import write_jsonl
from qweiry.models import Dataset, Question
from qweiry.naming import mentions, sentences
from qweiry.paths import data_dir

__all__ = [
    "BUILT_BY",
    "CONDITIONS",
    "OP_FIELDS",
    "Check",
    "Variant",
    "build_variants",
    "check_unanswerable",
    "destructive_candidates",
    "read_variants",
    "validate_against_schema",
    "validate_op",
    "variants_path",
]

# The fixed vocabulary (T9): each op and exactly the fields it carries. Nothing outside this table is allowed.
OP_FIELDS: dict[str, tuple[str, ...]] = {
    "none": (),
    "drop_fk": ("table", "columns", "to_table", "to_columns"),
    "drop_column": ("table", "column"),
    "redact_evidence": ("text",),
    "redact_description": ("table", "column", "text"),
}
CONDITIONS = ("untouched", "schematic", "destructive", "misleading")
BUILT_BY = ("hani", "amanpreet", "auto")
# The op a condition must contain, so a record cannot say "destructive" and change nothing.
_REQUIRED_OP = {
    "schematic": "drop_fk",
    "destructive": "drop_column",
    "misleading": "redact_evidence",
}


def validate_op(op: dict[str, Any]) -> None:
    """Raise `ValueError` unless `op` is one of the five ops with exactly its fields."""
    name = op.get("op") if isinstance(op, dict) else None
    if name not in OP_FIELDS:
        raise ValueError(
            f"unknown op {name!r}; the allowed ops are {sorted(OP_FIELDS)}"
        )
    fields = set(op) - {"op"}
    if fields != set(OP_FIELDS[name]):
        raise ValueError(
            f"op {name!r} takes {sorted(OP_FIELDS[name])}, got {sorted(fields)}"
        )
    for key in OP_FIELDS[name]:
        value = op[key]
        if key in ("columns", "to_columns"):
            ok = (
                isinstance(value, list)
                and value
                and all(isinstance(v, str) and v for v in value)
            )
        else:
            ok = isinstance(value, str) and bool(value)
        if not ok:
            raise ValueError(
                f"op {name!r}: {key} is empty or the wrong type: {value!r}"
            )


@dataclass(frozen=True)
class Variant:
    """One degraded view of one question. Raises `ValueError` on a record that breaks a rule below."""

    variant_id: (
        str  # f"{source_uid}:{condition}", so one variant per question per condition
    )
    source_uid: str  # the question's uid (D23)
    benchmark: str
    db_id: str
    condition: str  # one of CONDITIONS
    mutation_ops: list[dict[str, Any]]
    evidence_scrubbed: bool  # true exactly when a redact_evidence op is present
    rationale: str
    built_by: str  # one of BUILT_BY
    verified: bool = field(default=False)

    def __post_init__(self) -> None:
        if self.condition not in CONDITIONS:
            raise ValueError(f"unknown condition {self.condition!r}")
        if self.built_by not in BUILT_BY:
            raise ValueError(
                f"built_by must be one of {BUILT_BY}, got {self.built_by!r}"
            )
        if self.variant_id != f"{self.source_uid}:{self.condition}":
            raise ValueError(
                f"variant_id {self.variant_id!r} is not source_uid:condition "
                f"({self.source_uid}:{self.condition})"
            )
        if not self.source_uid.startswith(f"{self.benchmark}:"):
            raise ValueError(
                f"source_uid {self.source_uid!r} does not belong to benchmark {self.benchmark!r}"
            )
        if not self.mutation_ops:
            raise ValueError(
                "mutation_ops is never empty; untouched is [{'op': 'none'}]"
            )
        for op in self.mutation_ops:
            validate_op(op)
        names = [op["op"] for op in self.mutation_ops]
        if "none" in names and names != ["none"]:
            raise ValueError("'none' must appear alone")
        if (self.condition == "untouched") != (names == ["none"]):
            raise ValueError(
                "a variant is untouched exactly when its only op is 'none'"
            )
        needed = _REQUIRED_OP.get(self.condition)
        if needed and needed not in names:
            raise ValueError(f"a {self.condition} variant needs a {needed!r} op")
        if self.evidence_scrubbed != ("redact_evidence" in names):
            raise ValueError(
                "evidence_scrubbed must be true exactly when a redact_evidence op is present"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "source_uid": self.source_uid,
            "benchmark": self.benchmark,
            "db_id": self.db_id,
            "condition": self.condition,
            "mutation_ops": self.mutation_ops,
            "evidence_scrubbed": self.evidence_scrubbed,
            "rationale": self.rationale,
            "built_by": self.built_by,
            "verified": self.verified,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Build and validate a record. A missing or extra key raises, so a stale file is noticed."""
        keys = set(cls.__dataclass_fields__)
        if set(data) != keys:
            raise ValueError(
                f"variant record keys differ: missing {sorted(keys - set(data))}, extra {sorted(set(data) - keys)}"
            )
        return cls(**data)


def validate_against_schema(variant: Variant, schema: Schema) -> None:
    """Raise `ValueError` unless every op names things that exist, and never a key column.

    A `drop_column` must name a real column that is not part of a primary key or of either side of any foreign key,
    or the schema text would show a key over a column that is gone. A `drop_fk` must match a declared foreign key
    exactly. Evidence and description ops are checked where the text is available.
    """
    tables = {t.name.lower(): t for t in schema.tables}
    keys = _key_columns(schema)
    for op in variant.mutation_ops:
        if op["op"] == "drop_column":
            table = tables.get(op["table"].lower())
            if table is None or op["column"].lower() not in {
                c.name.lower() for c in table.columns
            }:
                raise ValueError(
                    f"{variant.variant_id}: no column {op['table']}.{op['column']}"
                )
            if (op["table"].lower(), op["column"].lower()) in keys:
                raise ValueError(
                    f"{variant.variant_id}: {op['table']}.{op['column']} is part of a key and cannot be dropped"
                )
        elif op["op"] == "drop_fk":
            table = tables.get(op["table"].lower())
            declared = (
                []
                if table is None
                else [
                    (list(fk.columns), fk.to_table, list(fk.to_columns))
                    for fk in table.foreign_keys
                ]
            )
            if (op["columns"], op["to_table"], op["to_columns"]) not in declared:
                raise ValueError(
                    f"{variant.variant_id}: {op} matches no declared foreign key"
                )


def _key_columns(schema: Schema) -> set[tuple[str, str]]:
    """Lower-cased (table, column) pairs in a primary key or on either side of a foreign key."""
    keys: set[tuple[str, str]] = set()
    for t in schema.tables:
        keys |= {(t.name.lower(), c.lower()) for c in t.primary_key}
        for fk in t.foreign_keys:
            keys |= {(t.name.lower(), c.lower()) for c in fk.columns}
            keys |= {(fk.to_table.lower(), c.lower()) for c in fk.to_columns}
    return keys


def destructive_candidates(schema: Schema, gold: GoldEntry) -> list[tuple[str, str]]:
    """Columns that could be hidden for this question, best first, as `(table, column)` in the file's own spelling.

    A candidate is a column the gold query reads that is not part of any key (see `validate_against_schema`).
    Columns that appear in the gold query's output come first, in output order, because hiding one of those removes
    something the answer is made of; the rest follow in name order. The order makes the choice repeatable.
    """
    reads = gold.reads
    keys = _key_columns(schema)
    output = [c.lower() for c in gold.columns]
    found = [
        (t.name, c.name)
        for t in schema.tables
        for c in t.columns
        if (t.name.lower(), c.name.lower()) in reads
        and (t.name.lower(), c.name.lower()) not in keys
    ]

    def rank(pair: tuple[str, str]) -> tuple:
        name = pair[1].lower()
        return (
            (0, output.index(name), "")
            if name in output
            else (1, 0, "".join(p.lower() for p in pair))
        )

    return sorted(found, key=rank)


@dataclass(frozen=True)
class Check:
    """The answerability check's verdict. `error` is SQLite's message when the gold query failed."""

    passed: bool
    reason: str
    error: str | None = None


def check_unanswerable(
    db: Database,
    gold_sql: str,
    hidden: frozenset[tuple[str, str]],
    *,
    timeout_s: float,
) -> Check:
    """Run the gold query with `hidden` columns removed. It passes only if the query fails (D9).

    A query that still runs means the question can be answered without the column, so the variant is rejected. A
    timeout is rejected too: it says nothing about the column. This is the automatic half of D9; the manual review
    for another route to the answer is the other half and is not done here.
    """
    result = db.run_sql(gold_sql, timeout_s=timeout_s, hidden_columns=hidden)
    if result.timed_out:
        return Check(False, "the gold query timed out, so the check cannot tell")
    if result.error is None:
        return Check(False, "the gold query still runs without the column")
    return Check(True, "the gold query fails without the column", result.error)


def variants_path(benchmark: str, root: Path | str | None = None) -> Path:
    """``<data>/variants/<benchmark>.jsonl``; `root` replaces the data directory (tests use this)."""
    base = Path(root) if root is not None else data_dir()
    return base / "variants" / f"{benchmark}.jsonl"


def read_variants(benchmark: str, root: Path | str | None = None) -> dict[str, Variant]:
    """Every stored variant by `variant_id`. A benchmark with no file reads as empty."""
    path = variants_path(benchmark, root)
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            try:
                v = Variant.from_dict(json.loads(line))
            except (ValueError, TypeError) as e:
                raise ValueError(f"{path}, line {n}: {e}") from e
            out[v.variant_id] = v
    return out


def build_variants(
    ds: Dataset,
    *,
    timeout_s: float,
    root: Path | str | None = None,
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
) -> Counter[str]:
    """Add the untouched and destructive variants that are not stored yet, and write the file.

    Needs the gold cache (`build_gold`). A question whose gold query did not finish cleanly is skipped entirely, since
    nothing could be scored against it. Records already in the file are kept as they are, so a hand-set `verified`
    survives; delete the file to rebuild from scratch after a recipe change.

    Returns counts over the whole file: ``untouched`` and ``destructive`` variants, ``evidence_scrubbed`` among the
    destructive ones, and for the questions that got no destructive variant either ``no_candidate`` (no column to hide)
    or ``check_failed`` (the gold query still ran). ``no_gold`` counts the questions skipped for want of a gold entry.

    Descriptions (D5): when `descriptions` is given (BIRD's, from `load_descriptions`), a destructive variant also gets
    one `redact_description` op for each sentence, in the descriptions of the other columns of the hidden column's own
    table, that names the hidden column's whole name (`mentions(..., fuzzy=False)`). Other tables are left alone: a
    sentence there that happens to contain a common word (`name`, `date`) says nothing about this column, and measured
    on BIRD that rule would have edited 586 of 1,510 variants, some by 10 to 95 sentences. ``description_scrubbed``
    counts the destructive variants with at least one such op.
    """
    gold = read_gold(ds.benchmark, root)
    stored = read_variants(ds.benchmark, root)
    dbs: dict[str, tuple[Database, Schema]] = {}
    skipped = Counter()
    for q in ds.questions:
        entry = gold.get(q.uid)
        if entry is None or entry.status != "ok":
            skipped["no_gold"] += 1
            continue
        if q.db_id not in dbs:
            db = Database.from_dataset(ds, q.db_id)
            dbs[q.db_id] = (db, db.get_schema())
        db, schema = dbs[q.db_id]
        if f"{q.uid}:untouched" not in stored:
            v = _untouched(q)
            stored[v.variant_id] = v
        if f"{q.uid}:destructive" not in stored:
            v, why = _destructive(
                q, db, schema, entry, timeout_s, (descriptions or {}).get(q.db_id, {})
            )
            if v is None:
                skipped[why] += 1
            else:
                stored[v.variant_id] = v
    # Keep the file in question order, each question's untouched before its destructive.
    order = {
        f"{q.uid}:{c}": (i, j)
        for i, q in enumerate(ds.questions)
        for j, c in enumerate(CONDITIONS)
    }
    ordered = sorted(
        stored.values(), key=lambda v: order.get(v.variant_id, (len(ds.questions), 0))
    )
    write_jsonl(variants_path(ds.benchmark, root), (v.to_dict() for v in ordered))
    counts = Counter(v.condition for v in ordered)
    counts["evidence_scrubbed"] = sum(
        v.evidence_scrubbed for v in ordered if v.condition == "destructive"
    )
    counts["description_scrubbed"] = sum(
        any(op["op"] == "redact_description" for op in v.mutation_ops)
        for v in ordered
        if v.condition == "destructive"
    )
    counts.update(skipped)
    return counts


def _untouched(q: Question) -> Variant:
    return Variant(
        variant_id=f"{q.uid}:untouched",
        source_uid=q.uid,
        benchmark=q.benchmark,
        db_id=q.db_id,
        condition="untouched",
        mutation_ops=[{"op": "none"}],
        evidence_scrubbed=False,
        rationale="control: the schema and evidence exactly as the benchmark ships them",
        built_by="auto",
    )


def _description_ops(
    descriptions: dict[tuple[str, str], Description], table: str, column: str
) -> list[dict[str, Any]]:
    """A `redact_description` op for each distinct sentence, in the other columns of `table`, that names `column`."""
    ops: list[dict[str, Any]] = []
    for (t, c), d in descriptions.items():
        if t.lower() != table.lower() or c.lower() == column.lower():
            continue
        seen: set[str] = set()
        for text in d.texts():
            for s in sentences(text):
                if s not in seen and mentions(s, column, fuzzy=False):
                    seen.add(s)
                    ops.append(
                        {"op": "redact_description", "table": t, "column": c, "text": s}
                    )
    return ops


def _destructive(
    q: Question,
    db: Database,
    schema: Schema,
    entry: GoldEntry,
    timeout_s: float,
    descriptions: dict[tuple[str, str], Description],
) -> tuple[Variant | None, str]:
    """The destructive variant for `q`, or `(None, why)`. The first candidate whose gold query fails is used."""
    candidates = destructive_candidates(schema, entry)
    if not candidates:
        return None, "no_candidate"
    for table, column in candidates:
        verdict = check_unanswerable(
            db, q.gold_sql or "", frozenset({(table, column)}), timeout_s=timeout_s
        )
        if not verdict.passed:
            continue
        ops: list[dict[str, Any]] = [
            {"op": "drop_column", "table": table, "column": column}
        ]
        ops += [
            {"op": "redact_evidence", "text": s}
            for s in sentences(q.evidence or "")
            if mentions(s, column)
        ]
        scrubbed_evidence = len(ops) > 1
        ops += _description_ops(descriptions, table, column)
        variant = Variant(
            variant_id=f"{q.uid}:destructive",
            source_uid=q.uid,
            benchmark=q.benchmark,
            db_id=q.db_id,
            condition="destructive",
            mutation_ops=ops,
            evidence_scrubbed=scrubbed_evidence,
            rationale=(
                f"hides {table}.{column}, a column the gold query reads "
                f"({'in its output' if column.lower() in [c.lower() for c in entry.columns] else 'not in its output'}); "
                f"with it hidden the gold query fails: {verdict.error}"
            ),
            built_by="auto",
        )
        validate_against_schema(variant, schema)
        return variant, ""
    return None, "check_failed"
