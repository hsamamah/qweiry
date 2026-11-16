"""Offline tests for `qweiry.variants` (T8, T9, T11, T12). Each test builds a tiny `.sqlite` file in `tmp_path`."""

import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from qweiry.agent_view import apply_variant
from qweiry.database import Database
from qweiry.descriptions import Description
from qweiry.gold import GoldEntry, build_gold
from qweiry.jsonl import write_jsonl
from qweiry.models import Dataset, Question
from qweiry.variants import (
    Variant,
    build_variants,
    check_unanswerable,
    destructive_candidates,
    read_variants,
    variants_path,
)

DDL = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, "Creaion Date" TEXT);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    cust_id INTEGER REFERENCES customers (id),
    amount REAL,
    note TEXT
);
INSERT INTO customers VALUES (1, 'ann', '2020'), (2, 'bob', '2021');
INSERT INTO orders VALUES (1, 1, 9.5, 'x'), (2, 2, 3.0, 'y');
"""
JOIN_GOLD = "SELECT amount FROM orders o JOIN customers c ON o.cust_id = c.id WHERE c.name = 'ann'"
FOREVER = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT count(*) FROM n"


def make_db(tmp_path: Path) -> Database:
    path = tmp_path / "shop.sqlite"
    if not path.exists():
        con = sqlite3.connect(path)
        con.executescript(DDL)
        con.commit()
        con.close()
    return Database("shop", path)


def make_dataset(
    tmp_path: Path, spec: dict[str, tuple[str | None, str | None]]
) -> Dataset:
    make_db(tmp_path)
    questions = [
        Question(
            benchmark="toy",
            uid=f"toy:{n}",
            native_id=n,
            db_id="shop",
            question="?",
            gold_sql=sql,
            evidence=evidence,
        )
        for n, (sql, evidence) in spec.items()
    ]
    return Dataset("toy", questions, {"shop": tmp_path / "shop.sqlite"})


def good(**kw) -> dict:
    base = {
        "variant_id": "toy:0:destructive",
        "source_uid": "toy:0",
        "benchmark": "toy",
        "db_id": "shop",
        "condition": "destructive",
        "mutation_ops": [{"op": "drop_column", "table": "orders", "column": "amount"}],
        "evidence_scrubbed": False,
        "rationale": "r",
        "built_by": "hani",
    }
    return base | kw


# --- the record (T8) --------------------------------------------------------------------------------------------


def test_a_good_record_round_trips():
    v = Variant(**good())
    assert Variant.from_dict(v.to_dict()) == v
    assert v.verified is False


@pytest.mark.parametrize(
    "change",
    [
        {"variant_id": "toy:0:other"},
        {"source_uid": "bird:0", "variant_id": "bird:0:destructive"},
        {"condition": "nonsense", "variant_id": "toy:0:nonsense"},
        {"built_by": "probe-auto"},
        {"mutation_ops": []},
        {
            "mutation_ops": [
                {"op": "none"},
                {"op": "drop_column", "table": "o", "column": "a"},
            ]
        },
        {"evidence_scrubbed": True},
        {"mutation_ops": [{"op": "none"}]},  # destructive but changes nothing
    ],
)
def test_a_record_that_breaks_a_rule_raises(change):
    with pytest.raises(ValueError):
        Variant(**good(**change))


def test_untouched_is_exactly_the_none_op():
    ok = good(
        variant_id="toy:0:untouched",
        condition="untouched",
        mutation_ops=[{"op": "none"}],
    )
    Variant(**ok)
    with pytest.raises(ValueError):
        Variant(
            **ok
            | {"mutation_ops": [{"op": "drop_column", "table": "o", "column": "a"}]}
        )


def test_a_stale_record_with_a_missing_or_extra_key_is_noticed():
    d = Variant(**good()).to_dict()
    with pytest.raises(ValueError, match="keys differ"):
        Variant.from_dict({k: v for k, v in d.items() if k != "rationale"})
    with pytest.raises(ValueError, match="keys differ"):
        Variant.from_dict(d | {"native_id": 0})


# --- picking the column (T11) -----------------------------------------------------------------------------------


def gold_entry(reads, columns):
    return GoldEntry("toy:0", "shop", "ok", [], columns, frozenset(reads), None)


def test_candidates_are_read_columns_that_are_not_keys(tmp_path):
    schema = make_db(tmp_path).get_schema()
    entry = gold_entry(
        {
            ("orders", "amount"),
            ("orders", "cust_id"),
            ("customers", "id"),
            ("customers", "name"),
        },
        ["amount"],
    )
    # cust_id and id are key columns, so only amount and name are left; amount is in the output, so it is first.
    assert destructive_candidates(schema, entry) == [
        ("orders", "amount"),
        ("customers", "name"),
    ]


def test_candidates_use_the_files_own_spelling_and_ignore_columns_not_read(tmp_path):
    schema = make_db(tmp_path).get_schema()
    entry = gold_entry({("customers", "creaion date")}, ["Creaion Date"])
    assert destructive_candidates(schema, entry) == [("customers", "Creaion Date")]


def test_no_candidate_when_gold_reads_only_keys(tmp_path):
    schema = make_db(tmp_path).get_schema()
    assert (
        destructive_candidates(schema, gold_entry({("customers", "id")}, ["id"])) == []
    )


# --- the answerability check (T12) ------------------------------------------------------------------------------


def test_the_check_passes_when_hiding_the_column_makes_gold_fail(tmp_path):
    db = make_db(tmp_path)
    verdict = check_unanswerable(
        db, JOIN_GOLD, frozenset({("orders", "amount")}), timeout_s=5
    )
    assert verdict.passed
    assert "no such column" in verdict.error


def test_the_check_rejects_a_variant_whose_gold_still_runs(tmp_path):
    db = make_db(tmp_path)
    verdict = check_unanswerable(
        db, "SELECT * FROM orders", frozenset({("orders", "note")}), timeout_s=5
    )
    assert not verdict.passed
    assert "still runs" in verdict.reason


def test_the_check_rejects_a_timeout(tmp_path):
    db = make_db(tmp_path)
    verdict = check_unanswerable(
        db, FOREVER, frozenset({("orders", "note")}), timeout_s=0.3
    )
    assert not verdict.passed
    assert "timed out" in verdict.reason


def test_a_double_quoted_gold_column_still_runs_when_hidden_so_the_check_rejects_it(
    tmp_path,
):
    # SQLite reads a double-quoted name that matches no column as a string, so this gold query does not fail once
    # the column is hidden. Backticks and brackets (which BIRD's gold SQL mostly uses) do fail.
    db = make_db(tmp_path)
    hidden = frozenset({("customers", "Creaion Date")})
    quoted = check_unanswerable(
        db, 'SELECT "Creaion Date" FROM customers', hidden, timeout_s=5
    )
    ticked = check_unanswerable(
        db, "SELECT `Creaion Date` FROM customers", hidden, timeout_s=5
    )
    assert not quoted.passed
    assert ticked.passed


# --- building the file ------------------------------------------------------------------------------------------

SPEC = {
    "0": (JOIN_GOLD, "amount refers to the order total; notes are free text"),
    "1": ("SELECT id FROM customers", None),
    "2": ("SELECT * FROM orders", None),
    "3": (None, None),
    "4": (
        "SELECT `Creaion Date` FROM customers",
        "CreationDate is when the customer joined; ids start at 1",
    ),
}


@pytest.fixture
def built(tmp_path):
    ds = make_dataset(tmp_path, SPEC)
    build_gold(ds, timeout_s=5, root=tmp_path)
    counts = build_variants(ds, timeout_s=5, root=tmp_path)
    return ds, counts, read_variants("toy", tmp_path)


def test_build_counts_every_outcome(built):
    _, counts, _ = built
    assert (
        counts["untouched"] == 4
    )  # questions 0, 1, 2 and 4: question 3 has no gold entry
    assert counts["destructive"] == 2  # questions 0 and 4
    assert counts["no_candidate"] == 1  # question 1 reads only a key
    assert counts["check_failed"] == 1  # question 2 uses SELECT *, which still runs
    assert counts["no_gold"] == 1
    assert counts["evidence_scrubbed"] == 2


def test_the_destructive_variant_hides_the_column_and_scrubs_only_its_sentence(built):
    _, _, variants = built
    v = variants["toy:0:destructive"]
    assert v.mutation_ops == [
        {"op": "drop_column", "table": "orders", "column": "amount"},
        {"op": "redact_evidence", "text": "amount refers to the order total"},
    ]
    assert v.evidence_scrubbed is True
    assert v.built_by == "auto"
    assert v.verified is False
    assert "no such column" in v.rationale


def test_a_misspelt_column_is_still_scrubbed_from_the_evidence(built):
    _, _, variants = built
    ops = variants["toy:4:destructive"].mutation_ops
    assert ops[0] == {
        "op": "drop_column",
        "table": "customers",
        "column": "Creaion Date",
    }
    assert ops[1] == {
        "op": "redact_evidence",
        "text": "CreationDate is when the customer joined",
    }


def test_every_built_variant_applies_cleanly(built, tmp_path):
    ds, _, variants = built
    schema = make_db(tmp_path).get_schema()
    questions = {q.uid: q for q in ds.questions}
    for v in variants.values():
        apply_variant(questions[v.source_uid], schema, v.mutation_ops)


def test_untouched_is_the_control(built):
    _, _, variants = built
    assert variants["toy:0:untouched"].mutation_ops == [{"op": "none"}]
    assert "toy:3:untouched" not in variants


def test_a_rebuild_keeps_stored_records_including_a_hand_set_verified(built, tmp_path):
    ds, _, variants = built
    reviewed = replace(variants["toy:0:destructive"], verified=True)
    write_jsonl(
        variants_path("toy", tmp_path),
        [
            reviewed.to_dict() if k == reviewed.variant_id else v.to_dict()
            for k, v in variants.items()
        ],
    )
    build_variants(ds, timeout_s=5, root=tmp_path)
    again = read_variants("toy", tmp_path)
    assert again["toy:0:destructive"].verified is True
    assert set(again) == set(variants)


def test_the_file_is_in_question_order(built, tmp_path):
    ids = list(read_variants("toy", tmp_path))
    assert ids == [
        "toy:0:untouched",
        "toy:0:destructive",
        "toy:1:untouched",
        "toy:2:untouched",
        "toy:4:untouched",
        "toy:4:destructive",
    ]


def test_no_file_reads_as_empty(tmp_path):
    assert read_variants("toy", tmp_path) == {}


def test_a_corrupt_line_raises_with_its_position(tmp_path):
    path = variants_path("toy", tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('{"variant_id": "x"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        read_variants("toy", tmp_path)


@pytest.mark.slow
def test_bird_variants_on_the_real_databases(real_root, tmp_path):
    from qweiry import load
    from qweiry.descriptions import load_descriptions

    real_root("bird", Path("dev_databases"))
    ds = load("bird")
    sample = Dataset(ds.benchmark, ds.questions[:25], ds.databases)
    build_gold(sample, timeout_s=30, root=tmp_path)
    counts = build_variants(
        sample, timeout_s=30, root=tmp_path, descriptions=load_descriptions()
    )
    stored = read_variants("bird", tmp_path)
    assert counts["untouched"] == 25
    outcomes = ("destructive", "no_candidate", "check_failed", "evidence_emptied")
    assert sum(counts[k] for k in outcomes) == 25
    assert all(v.verified is False for v in stored.values())


# --- description scrub (D5) -------------------------------------------------------------------------------------


def _desc(table, column, text, readable="", values=""):
    return Description(table, column, readable, text, "text", values)


def test_descriptions_are_scrubbed_in_the_same_table_by_whole_name_only(tmp_path):
    ds = make_dataset(tmp_path, {"0": (JOIN_GOLD, None)})
    build_gold(ds, timeout_s=5, root=tmp_path)
    descs = {
        "shop": {
            ("orders", "amount"): _desc(
                "orders", "amount", "the amount paid"
            ),  # its own: dropped with it
            ("orders", "note"): _desc(
                "orders", "note", "free text; see amount for the total. Else fine"
            ),
            ("orders", "cust_id"): _desc(
                "orders", "cust_id", "total amounts per day"
            ),  # near-miss
            ("customers", "name"): _desc(
                "customers", "name", "the amount of letters"
            ),  # other table
        }
    }
    counts = build_variants(ds, timeout_s=5, root=tmp_path, descriptions=descs)
    v = read_variants("toy", tmp_path)["toy:0:destructive"]
    assert v.mutation_ops[1:] == [
        {
            "op": "redact_description",
            "table": "orders",
            "column": "note",
            "text": "see amount for the total.",
        }
    ]
    assert v.evidence_scrubbed is False  # a description op is not an evidence scrub
    assert counts["description_scrubbed"] == 1
    assert counts["evidence_scrubbed"] == 0


def test_without_descriptions_no_description_op_is_made(built):
    _, counts, variants = built
    assert counts["description_scrubbed"] == 0
    assert all(
        op["op"] != "redact_description"
        for v in variants.values()
        for op in v.mutation_ops
    )


def _built_with(tmp_path, evidence, descs=None):
    ds = make_dataset(tmp_path, {"0": (JOIN_GOLD, evidence)})
    build_gold(ds, timeout_s=5, root=tmp_path)
    counts = build_variants(ds, timeout_s=5, root=tmp_path, descriptions=descs)
    return counts, read_variants("toy", tmp_path).get("toy:0:destructive")


def test_the_readable_name_is_not_scrubbed_and_a_repeated_sentence_is_skipped(tmp_path):
    descs = {
        "shop": {
            ("orders", "note"): _desc(
                "orders",
                "note",
                "see amount. see amount.",  # occurs twice: cannot be removed exactly once
                readable="amount note",  # the readable name is not in the description text (D5)
                values="it holds the amount in words",
            ),
        }
    }
    _, v = _built_with(tmp_path, None, descs)
    assert v.mutation_ops[1:] == [
        {
            "op": "redact_description",
            "table": "orders",
            "column": "note",
            "text": "it holds the amount in words",
        }
    ]


def test_a_column_that_would_empty_the_evidence_is_skipped_for_the_next(tmp_path):
    # JOIN_GOLD reads orders.amount (its output, tried first) and customers.name.
    counts, v = _built_with(tmp_path, "amount refers to the order total")
    assert v.mutation_ops == [
        {"op": "drop_column", "table": "customers", "column": "name"}
    ]
    assert counts["evidence_emptied"] == 0


def test_no_destructive_variant_when_every_column_would_empty_the_evidence(tmp_path):
    counts, v = _built_with(tmp_path, "amount is paid by name")
    assert v is None
    assert counts["evidence_emptied"] == 1
    assert counts["destructive"] == 0


def test_a_question_without_evidence_is_not_affected(tmp_path):
    _, v = _built_with(tmp_path, None)
    assert v.mutation_ops[0]["column"] == "amount"
