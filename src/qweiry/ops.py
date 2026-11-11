"""The fixed op vocabulary (T9), checked in one place (D32).

The variant record (`qweiry.variants`) and `apply_variant` (`qweiry.agent_view`) both check ops through
`validate_ops`, so the two can never disagree about what an op is. The shapes are in
`docs/meetings/2026-11-07-variants.md`.
"""

from __future__ import annotations

from typing import Any

__all__ = ["OP_FIELDS", "validate_op", "validate_ops"]

# Each op and exactly the fields it carries. Nothing outside this table is allowed.
OP_FIELDS: dict[str, tuple[str, ...]] = {
    "none": (),
    "drop_fk": ("table", "columns", "to_table", "to_columns"),
    "drop_column": ("table", "column"),
    "redact_evidence": ("text",),
    "redact_description": ("table", "column", "text"),
}


def validate_op(op: dict[str, Any]) -> None:
    """Raise `ValueError` unless `op` is one of the five ops with exactly its fields, none of them empty."""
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


def validate_ops(ops: list[dict[str, Any]]) -> None:
    """Raise `ValueError` unless the list is a valid set of ops: never empty, each op valid, and `none` alone.

    Never empty means a missing field cannot be mistaken for untouched, which is `[{"op": "none"}]`.
    """
    if not ops:
        raise ValueError("mutation_ops is never empty; untouched is [{'op': 'none'}]")
    for op in ops:
        validate_op(op)
    if len(ops) > 1 and any(op["op"] == "none" for op in ops):
        raise ValueError("'none' must appear alone")
