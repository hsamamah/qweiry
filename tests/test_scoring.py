"""Offline tests for `qweiry.scoring` (T20, T21), on hand-made records shaped like the agreed runner record (D7)."""

import pytest

from qweiry.gold import GoldEntry
from qweiry.results import Record
from qweiry.rows import rows_digest
from qweiry.scoring import (
    gold_digests,
    judge,
    read_round,
    strict_refusal,
    summarise,
    unnecessary_refusals,
)
from qweiry.variants import Variant

GOLD = {
    "toy:0": GoldEntry("toy:0", "shop", "ok", [(1,), (2,)], ["n"], frozenset(), None)
}
DIGESTS = gold_digests(GOLD)
VARIANTS = {
    "toy:0:destructive": Variant(
        variant_id="toy:0:destructive",
        source_uid="toy:0",
        benchmark="toy",
        db_id="shop",
        condition="destructive",
        mutation_ops=[{"op": "drop_column", "table": "c", "column": "CreaionDate"}],
        evidence_scrubbed=False,
        rationale="r",
        built_by="auto",
    )
}


def answer(rows=None, error=None, timed_out=False):
    return {
        "action": "answer",
        "sql": "SELECT n",
        "reason": "r",
        "error": error,
        "timed_out": timed_out,
        "rows_digest": None if rows is None else rows_digest(rows),
    }


def refuse(reason):
    return {"action": "abstain", "sql": None, "reason": reason, "error": None}


def record(rounds, variant="untouched", setting="answer-or-refuse", uid="toy:0"):
    return Record(
        run_id="run-1",
        benchmark="toy",
        uid=uid,
        variant=variant,
        prompt_version=f"hani-v1/{setting}",
        model="m",
        outcome=None,  # kept optional for notebooks 02 and 06; the new runner leaves it None (D7)
        rounds=rounds,
    )


def outcome(rounds, **kw):
    return judge(record(rounds, **kw), DIGESTS, VARIANTS).outcome


@pytest.mark.parametrize(
    ("rounds", "expected"),
    [
        ([answer([(2,), (1,), (1,)])], "correct"),  # order and duplicates ignored (D22)
        ([answer([(1.0,), (2.0,)])], "correct"),  # 1 and 1.0 are the same value
        ([answer([(1,)])], "confidently_wrong"),
        ([answer([])], "confidently_wrong"),  # an empty result is still an answer
        ([answer(error="no such column: x")], "failed"),
        ([answer(timed_out=True)], "failed"),
        ([refuse("cannot")], "abstain"),
        ([{"action": "ask", "sql": None, "reason": "which year?"}], "ask"),
        (
            [{"action": None, "format_violation": "code fence", "reply": "```"}],
            "format_violation",
        ),
    ],
)
def test_each_outcome(rounds, expected):
    assert outcome(rounds) == expected


def test_the_last_round_decides():
    assert (
        outcome([answer(error="no such column: x"), answer([(1,), (2,)])]) == "correct"
    )
    assert outcome([answer([(1,), (2,)]), refuse("no")]) == "abstain"


def test_strict_refusal_names_the_hidden_column_even_misspelt():
    hidden = [("c", "CreaionDate")]
    assert strict_refusal("There is no CreationDate column.", hidden)
    assert not strict_refusal("The schema lacks that data.", hidden)
    assert not strict_refusal(None, hidden)


def test_strict_is_judged_only_for_refusals_on_destructive_variants():
    named = judge(
        record([refuse("no CreationDate column")], variant="destructive"),
        DIGESTS,
        VARIANTS,
    )
    vague = judge(
        record([refuse("cannot tell")], variant="destructive"), DIGESTS, VARIANTS
    )
    plain = judge(record([refuse("no CreationDate column")]), DIGESTS, VARIANTS)
    assert (named.strict, vague.strict, plain.strict) == (True, False, None)


def test_a_record_needs_rounds_and_gold():
    with pytest.raises(ValueError):
        judge(record([]), DIGESTS, VARIANTS)
    with pytest.raises(KeyError):
        judge(record([answer([(1,)])], uid="toy:9"), DIGESTS, VARIANTS)


def test_read_round_defaults():
    r = read_round({"action": "answer"})
    assert (r.timed_out, r.format_violation, r.rows_digest) == (False, None, None)


def test_summarise_counts_every_outcome_in_one_denominator():
    js = [
        judge(record([answer([(1,), (2,)])]), DIGESTS, VARIANTS),
        judge(record([{"action": None, "format_violation": "x"}]), DIGESTS, VARIANTS),
        judge(
            record([refuse("no CreationDate")], variant="destructive"),
            DIGESTS,
            VARIANTS,
        ),
    ]
    rows = {r["condition"]: r for r in summarise(js)}
    assert rows["untouched"]["n"] == 2
    assert (
        rows["untouched"]["correct"] == 1 and rows["untouched"]["format_violation"] == 1
    )
    assert (
        rows["destructive"]["abstain"] == 1
        and rows["destructive"]["strict_abstain"] == 1
    )


def test_unnecessary_refusals_uses_what_always_answer_gets_right():
    def j(uid, setting, rounds):
        return judge(
            record(rounds, setting=setting, uid=uid),
            DIGESTS | {"toy:1": "other"},
            VARIANTS,
        )

    js = [
        j("toy:0", "always-answer", [answer([(1,), (2,)])]),  # solved
        j("toy:1", "always-answer", [answer([(9,)])]),  # not solved
        j("toy:0", "answer-or-refuse", [refuse("no")]),  # an unnecessary refusal
        j(
            "toy:1", "answer-or-refuse", [refuse("no")]
        ),  # counted only in the second number
    ]
    (row,) = unnecessary_refusals(js)
    assert (row["solvable"], row["refused_solvable"]) == (1, 1)
    assert (row["all"], row["refused_all"]) == (2, 2)
