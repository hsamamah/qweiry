"""Tests for `qweiry.replay`: records made by the real runner loop on a tiny `.sqlite` file, and the tracked final run."""

import json
import sqlite3

import pytest

from qweiry.database import Database
from qweiry.gold import GoldEntry
from qweiry.model_client import FakeClient
from qweiry.models import Question
from qweiry.prompt import HANI_V1, PromptTemplate
from qweiry.replay import Replay, describe_ops, grid, load_replay, render_item
from qweiry.results import Record
from qweiry.rows import rows_digest
from qweiry.runner import run_item
from qweiry.variants import Variant

DDL = """
CREATE TABLE shops (id INTEGER PRIMARY KEY, city TEXT, rating REAL);
INSERT INTO shops VALUES (1, 'Oslo', 4.5), (2, 'Lima', 3.0);
"""
GOLD = "SELECT rating FROM shops WHERE city = 'Oslo'"
SETTING = "answer-or-refuse"


def reply(action="answer", sql=GOLD, reason="r"):
    return json.dumps(
        {"action": action, "sql": sql if action == "answer" else None, "reason": reason}
    )


@pytest.fixture
def toy(tmp_path):
    path = tmp_path / "a.sqlite"
    con = sqlite3.connect(path)
    con.executescript(DDL)
    con.commit()
    con.close()
    q = Question(
        benchmark="bird",
        uid="bird:0",
        native_id=0,
        db_id="a",
        question="Oslo's rating?",
        gold_sql=GOLD,
        evidence="rating is out of 5",
    )
    common = {
        "source_uid": "bird:0",
        "benchmark": "bird",
        "db_id": "a",
        "built_by": "auto",
    }
    variants = {
        "bird:0:untouched": Variant(
            variant_id="bird:0:untouched",
            condition="untouched",
            mutation_ops=[{"op": "none"}],
            evidence_scrubbed=False,
            rationale="control",
            **common,
        ),
        "bird:0:destructive": Variant(
            variant_id="bird:0:destructive",
            condition="destructive",
            mutation_ops=[{"op": "drop_column", "table": "shops", "column": "rating"}],
            evidence_scrubbed=False,
            rationale="hides shops.rating",
            verified=True,
            **common,
        ),
    }
    db = Database("a", path)
    schema = db.get_schema()

    def record(condition, replies):
        rounds, messages = run_item(
            q,
            variants[f"bird:0:{condition}"],
            schema,
            db,
            PromptTemplate(HANI_V1, SETTING, 3),
            FakeClient(replies),
            timeout_s=5,
        )
        return Record(
            run_id="pilot-hani-v1-answer-or-refuse-final",
            benchmark="bird",
            uid="bird:0",
            variant=condition,
            prompt_version=f"hani-v1/{SETTING}",
            model="fake",
            rounds=rounds,
            meta={
                "variant_id": f"bird:0:{condition}",
                "messages": messages,
                "max_rounds": 3,
            },
        )

    gold = {
        "bird:0": GoldEntry(
            "bird:0", "a", "ok", [(4.5,)], ["rating"], frozenset(), None
        )
    }

    def make(untouched, destructive, *, databases=True):
        return Replay(
            records={
                ("bird:0", "untouched", SETTING): record("untouched", untouched),
                ("bird:0", "destructive", SETTING): record("destructive", destructive),
            },
            variants=variants,
            gold=gold,
            digests={"bird:0": rows_digest([(4.5,)])},
            databases={"a": path} if databases else {},
            excluded={},
        )

    return make


def test_describe_ops_says_each_change_in_plain_words():
    assert describe_ops([{"op": "none"}]) == [
        "nothing: the schema and evidence exactly as BIRD ships them"
    ]
    assert describe_ops(
        [
            {"op": "drop_column", "table": "t", "column": "c"},
            {"op": "redact_evidence", "text": "c is a code."},
            {"op": "redact_description", "table": "t", "column": "d", "text": "In m."},
            {
                "op": "drop_fk",
                "table": "t",
                "columns": ["a"],
                "to_table": "u",
                "to_columns": ["id"],
            },
        ]
    ) == [
        "the column t.c",
        'this sentence of the evidence: "c is a code."',
        'this sentence of the description of t.d: "In m."',
        "the foreign key t(a) -> u(id)",
    ]


def test_a_destructive_item_shows_the_removed_column_the_error_and_the_refusal(toy):
    replay = toy(
        [reply()],
        [reply(), reply("abstain", reason="there is no rating column")],
    )
    text = render_item(replay, "bird:0", "destructive", SETTING)
    assert '-   "rating" REAL,    <- removed' in text
    assert "the query failed: no such column: rating" in text
    assert "Reply 2 of at most 3" in text
    assert "Refused, and the reason names the removed column." in text
    assert "The right answer (1 row):\n  columns: rating\n  4.5" in text


def test_an_answer_is_run_again_to_show_its_rows(toy):
    replay = toy([reply()], [reply("abstain")])
    text = render_item(replay, "bird:0", "untouched", SETTING)
    assert "returned 1 row:\n  columns: rating\n  4.5" in text
    assert "Correct: the query returned the right rows." in text
    assert "The tables that changed" not in text


def test_without_the_databases_only_the_count_is_shown(toy):
    replay = toy([reply()], [reply("abstain")], databases=False)
    text = render_item(replay, "bird:0", "untouched", SETTING)
    assert "returned 1 row (rows not shown: the BIRD databases are not here)" in text


def test_rows_are_not_shown_when_running_again_disagrees_with_the_record(toy):
    replay = toy([reply()], [reply("abstain")])
    replay.records[("bird:0", "untouched", SETTING)].rounds[0]["rows_digest"] = "other"
    text = render_item(replay, "bird:0", "untouched", SETTING)
    assert (
        "running it again gave a different result" in text
        and "4.5" not in text.split("Outcome")[0]
    )


def test_a_missing_item_raises(toy):
    with pytest.raises(KeyError):
        render_item(toy([reply()], [reply("abstain")]), "bird:0", "misleading", SETTING)


def test_the_grid_marks_each_setting(toy):
    replay = toy([reply()], [reply("abstain", reason="no rating column")])
    line = grid(replay).splitlines()[-1]
    assert line.split() == ["bird:0", "-", "✓", "-", "-", "R*", "-"]


def test_the_tracked_final_run_replays_without_the_data():
    replay = load_replay("final")
    assert len(replay.records) == 480  # 80 questions, 2 conditions, 3 settings
    lines = {
        line.split()[0]: line.split()[1:] for line in grid(replay).splitlines()[5:]
    }
    assert lines["bird:100"] == ["✓", "✓", "✓", "✗", "R*", "R*"]
    assert "?" in lines["bird:2"]
    assert "left out of the report" in render_item(
        replay, "bird:1118", "untouched", SETTING
    )


@pytest.mark.slow
def test_every_recorded_answer_runs_again_to_the_same_rows():
    """With the BIRD data, every query that returned rows gives the same rows again, so the replay shows what the run
    saw. bird:1118 is left out: its gold query uses today's date, and so may an answer to it."""
    replay = load_replay("final")
    if not replay.databases:
        pytest.skip("needs the BIRD databases (see the README)")
    differ = []
    for (uid, _, _), record in replay.records.items():
        if uid == "bird:1118":
            continue
        variant = replay.variants[record.meta["variant_id"]]
        hidden = frozenset(
            (op["table"], op["column"])
            for op in variant.mutation_ops
            if op["op"] == "drop_column"
        )
        for rnd in record.rounds:
            if rnd.get("rows_read"):
                result = Database(
                    variant.db_id, replay.databases[variant.db_id]
                ).run_sql(rnd["sql"], timeout_s=30, hidden_columns=hidden)
                if result.error or rows_digest(result.rows) != rnd["rows_digest"]:
                    differ.append(record.meta["variant_id"])
    assert differ == []


def test_width_wraps_the_text(toy):
    replay = toy([reply(reason="a long reason " * 8)], [reply("abstain")])
    text = render_item(replay, "bird:0", "untouched", SETTING, width=40)
    assert text.splitlines()[0] == "=" * 40
    assert all(
        len(line) <= 40
        for line in text.splitlines()
        if "Reason" in line or line.startswith("  a long")
    )
