"""Offline tests for `qweiry.ops`: the fixed op vocabulary (T9), shared by the record and `apply_variant`."""

import pytest

from qweiry.ops import validate_op, validate_ops

# --- validate_op -----------------------------------------------------------------------------------------------


def test_every_op_in_the_vocabulary_validates():
    for op in (
        {"op": "none"},
        {
            "op": "drop_fk",
            "table": "o",
            "columns": ["a"],
            "to_table": "c",
            "to_columns": ["id"],
        },
        {"op": "drop_column", "table": "o", "column": "a"},
        {"op": "redact_evidence", "text": "s"},
        {"op": "redact_description", "table": "o", "column": "a", "text": "s"},
    ):
        validate_op(op)


@pytest.mark.parametrize(
    "op",
    [
        {"op": "drop_table", "table": "o"},  # D9 leaves it out
        {"op": "drop_column", "table": "o"},  # missing a field
        {
            "op": "drop_column",
            "table": "o",
            "column": "a",
            "cue": "x",
        },  # an extra field
        {
            "op": "drop_fk",
            "table": "o",
            "columns": [],
            "to_table": "c",
            "to_columns": ["id"],
        },
        {"op": "redact_evidence", "text": ""},
        {"table": "o"},
        "drop_column",
    ],
)
def test_anything_outside_the_vocabulary_raises(op):
    with pytest.raises(ValueError):
        validate_op(op)


@pytest.mark.parametrize(
    "ops",
    [
        [],  # never empty: untouched is [{"op": "none"}]
        [{"op": "none"}, {"op": "redact_evidence", "text": "s"}],  # none must be alone
        [{"op": "redact_evidence", "text": "s"}, {"op": "drop_table", "table": "o"}],
    ],
)
def test_a_bad_list_of_ops_raises(ops):
    with pytest.raises(ValueError):
        validate_ops(ops)


def test_a_good_list_of_ops_passes():
    validate_ops([{"op": "none"}])
    validate_ops(
        [
            {"op": "drop_column", "table": "o", "column": "a"},
            {"op": "redact_evidence", "text": "s"},
        ]
    )
