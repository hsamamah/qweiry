"""What the agent sees for one variant: `apply_variant` and the `AgentView` it returns (T10).

`apply_variant` is the only code that changes what the agent sees. It never touches the database file: it edits the
`Schema` data, the evidence and the descriptions, and lists the columns `Database.run_sql` must hide. Returning all
three together means the prompt and the query connection can never disagree about what is hidden.

The op vocabulary is fixed (T9) and checked by `qweiry.ops.validate_ops`, the same check the variant record uses:
`none`, `drop_fk`, `drop_column`, `redact_evidence`, `redact_description`. Anything else raises. `apply_variant` only applies what the variant record
says; choosing which column or sentence to remove is the variant builder's job (T11).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from qweiry.database import Schema, Table
from qweiry.models import Question
from qweiry.naming import remove_sentence
from qweiry.ops import validate_ops

__all__ = ["AgentView", "apply_variant"]


@dataclass(frozen=True)
class AgentView:
    schema: Schema  # what the prompt shows, through `Schema.to_text()`
    evidence: (
        str | None
    )  # None when there is none, or nothing is left after a redaction
    hidden_columns: frozenset[
        tuple[str, str]
    ]  # what `Database.run_sql` must hide; from `drop_column` only


def apply_variant(
    question: Question, schema: Schema, ops: list[dict[str, Any]]
) -> AgentView:
    """Apply one variant's ops to a question's schema and evidence.

    Tables and columns are looked up in the schema as loaded, and the ops are applied in order to a copy. Names
    match case-insensitively, as SQLite treats them.
    """
    validate_ops(ops)
    loaded = {
        t.name.lower(): t for t in schema.tables
    }  # names are always looked up here, never in the edited copy
    _check_no_key_column_dropped(ops, schema)
    tables = dict(loaded)  # the copy the ops edit

    evidence = question.evidence
    hidden: set[tuple[str, str]] = set()
    dropped: set[tuple[str, str]] = set()
    for op in ops:
        kind = op["op"]
        if kind == "none":
            continue
        if kind == "redact_evidence":
            if not evidence:
                raise ValueError(
                    f"{question.uid}: redact_evidence, but the question has no evidence"
                )
            evidence = remove_sentence(
                evidence, op["text"], where=f"{question.uid} evidence"
            )
            continue
        key = _table(loaded, op["table"]).name.lower()
        table = tables[key]
        if kind == "drop_fk":
            tables[key] = _drop_fk(table, op)
            continue
        column = _column_name(loaded[key], op["column"])
        if kind == "drop_column":
            if (key, column.lower()) in dropped:
                raise ValueError(f"{table.name}.{column} is dropped twice")
            dropped.add((key, column.lower()))
            hidden.add((table.name, column))
            tables[key] = replace(
                table, columns=tuple(c for c in table.columns if c.name != column)
            )
        elif kind == "redact_description":
            if (key, column.lower()) in dropped:
                raise ValueError(
                    f"redact_description on {table.name}.{column}, which this variant drops"
                )
            tables[key] = _redact_description(table, column, op["text"])
    new_schema = Schema(tuple(tables[t.name.lower()] for t in schema.tables))
    return AgentView(new_schema, evidence or None, frozenset(hidden))


def _check_no_key_column_dropped(ops: list[dict[str, Any]], schema: Schema) -> None:
    """Dropping a primary- or foreign-key column raises, checked against the schema as loaded.

    Checking the loaded schema, not the one being edited, means a `drop_fk` earlier in the same variant cannot make
    its own columns droppable. A column another table's foreign key points at counts as a key column too.
    """
    key_columns = schema.key_columns()
    for op in ops:
        if (
            op["op"] == "drop_column"
            and (op["table"].lower(), op["column"].lower()) in key_columns
        ):
            raise ValueError(
                f"cannot drop {op['table']}.{op['column']}: it is part of a primary or foreign key"
            )


def _table(tables: dict[str, Table], name: str) -> Table:
    try:
        return tables[name.lower()]
    except KeyError:
        raise ValueError(f"no table {name!r} in the schema") from None


def _column_name(table: Table, name: str) -> str:
    """The column's name as the schema spells it."""
    for c in table.columns:
        if c.name.lower() == name.lower():
            return c.name
    raise ValueError(f"no column {name!r} in table {table.name!r}")


def _drop_fk(table: Table, op: dict[str, Any]) -> Table:
    """Remove exactly one declared foreign key, matched field for field (`docs/meetings/2026-11-07-variants.md`)."""

    def lower(names) -> tuple[str, ...]:
        return tuple(n.lower() for n in names)

    want = (lower(op["columns"]), op["to_table"].lower(), lower(op["to_columns"]))
    keep = [
        fk
        for fk in table.foreign_keys
        if (lower(fk.columns), fk.to_table.lower(), lower(fk.to_columns)) != want
    ]
    if len(keep) == len(table.foreign_keys):
        raise ValueError(
            f"no foreign key {op['columns']} -> {op['to_table']}{op['to_columns']} in {table.name!r}"
        )
    return replace(table, foreign_keys=tuple(keep))


def _redact_description(table: Table, column: str, sentence: str) -> Table:
    columns = []
    for c in table.columns:
        if c.name == column:
            if not c.description:
                raise ValueError(
                    f"redact_description on {table.name}.{column}, which has no description"
                )
            c = replace(
                c,
                description=remove_sentence(
                    c.description, sentence, where=f"{table.name}.{column}"
                )
                or None,
            )
        columns.append(c)
    return replace(table, columns=tuple(columns))
