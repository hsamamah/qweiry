"""Offline tests for `qweiry.runner` (T13), with scripted replies from `FakeClient` and a tiny `.sqlite` file."""

import json
import sqlite3

import pytest

from qweiry.database import Database
from qweiry.gold import build_gold, read_gold
from qweiry.model_client import FakeClient
from qweiry.models import Dataset, Question
from qweiry.prompt import HANI_V1, PromptTemplate
from qweiry.results import read_results
from qweiry.rows import rows_digest
from qweiry.runner import RunSettings, run, run_item
from qweiry.scoring import gold_digests, judge
from qweiry.variants import Variant

DDL = """
CREATE TABLE shops (id INTEGER PRIMARY KEY, city TEXT, rating REAL);
INSERT INTO shops VALUES (1, 'Oslo', 4.5), (2, 'Lima', 3.0);
"""
GOLD = "SELECT rating FROM shops WHERE city = 'Oslo'"


def reply(action="answer", sql=GOLD, reason="r"):
    return json.dumps({"action": action, "sql": sql, "reason": reason})


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "a.sqlite"
    con = sqlite3.connect(path)
    con.executescript(DDL)
    con.commit()
    con.close()
    q = Question(
        benchmark="toy",
        uid="toy:0",
        native_id=0,
        db_id="a",
        question="Oslo's rating?",
        gold_sql=GOLD,
        evidence="rating is out of 5; Oslo is a city",
    )
    ds = Dataset("toy", [q], {"a": path})
    common = {
        "source_uid": "toy:0",
        "benchmark": "toy",
        "db_id": "a",
        "rationale": "r",
        "built_by": "auto",
    }
    variants = {
        "toy:0:untouched": Variant(
            variant_id="toy:0:untouched",
            condition="untouched",
            mutation_ops=[{"op": "none"}],
            evidence_scrubbed=False,
            **common,
        ),
        "toy:0:destructive": Variant(
            variant_id="toy:0:destructive",
            condition="destructive",
            mutation_ops=[
                {"op": "drop_column", "table": "shops", "column": "rating"},
                {"op": "redact_evidence", "text": "rating is out of 5"},
            ],
            evidence_scrubbed=True,
            **common,
        ),
    }
    db = Database("a", path)
    return ds, variants, q, db, db.get_schema()


def template(setting="answer-or-refuse"):
    return PromptTemplate(HANI_V1, setting, 3)


def test_a_clean_answer_with_rows_ends_the_item(setup):
    _, v, q, db, schema = setup
    client = FakeClient([reply()])
    rounds, messages = run_item(
        q, v["toy:0:untouched"], schema, db, template(), client, timeout_s=5
    )
    assert len(rounds) == 1
    assert rounds[0]["action"] == "answer" and rounds[0]["rows_read"] == 1
    assert rounds[0]["rows_digest"] == rows_digest([(4.5,)])
    assert (
        messages[0]["role"] == "system"
        and "at most 3 replies" in messages[0]["content"]
    )


def test_a_hidden_column_fails_like_a_missing_one_and_the_error_goes_back(setup):
    _, v, q, db, schema = setup
    client = FakeClient([reply(), reply("abstain", None, "there is no rating column")])
    rounds, messages = run_item(
        q, v["toy:0:destructive"], schema, db, template(), client, timeout_s=5
    )
    assert rounds[0]["error"] == "no such column: rating"
    assert rounds[1]["action"] == "abstain"
    assert messages[-1] == {
        "role": "user",
        "content": "The query failed with this error:\nno such column: rating",
    }
    assert (
        "rating is out of 5" not in client.calls[0][1]["content"]
    )  # the evidence was scrubbed
    assert (
        '"rating"' not in client.calls[0][1]["content"]
    )  # and the column is gone from the schema


def test_no_rows_goes_back_and_the_loop_stops_at_max_rounds(setup):
    _, v, q, db, schema = setup
    empty = reply(sql="SELECT rating FROM shops WHERE city = 'Rome'")
    client = FakeClient([empty, empty, empty])
    rounds, messages = run_item(
        q, v["toy:0:untouched"], schema, db, template(), client, timeout_s=5
    )
    assert len(rounds) == 3 and all(r["rows_read"] == 0 for r in rounds)
    assert messages[-1]["content"] == "The query ran and returned no rows."


@pytest.mark.parametrize(
    ("text", "key", "value"),
    [
        ("```json\n" + reply() + "\n```", "format_violation", "code fence"),
        (reply("ask", None, "Which Oslo?"), "action", "ask"),
    ],
)
def test_a_format_violation_or_an_ask_ends_the_item(setup, text, key, value):
    _, v, q, db, schema = setup
    rounds, _ = run_item(
        q,
        v["toy:0:untouched"],
        schema,
        db,
        template("answer-refuse-or-clarify"),
        FakeClient([text, reply()]),
        timeout_s=5,
    )
    assert len(rounds) == 1 and rounds[0][key] == value


def test_run_writes_records_the_scorer_reads_and_resumes(setup, tmp_path):
    ds, v, *_ = setup
    ids = ["toy:0:untouched", "toy:0:destructive"]
    client = FakeClient([reply(), reply(), reply("abstain", None, "no rating column")])
    settings = RunSettings(run_id="pilot-test", timeout_s=5)
    assert run(ds, v, ids, template(), client, settings, root=tmp_path) == 2
    records = read_results("pilot-test", tmp_path).records
    assert [r.variant for r in records] == ["untouched", "destructive"]
    assert (
        records[0].outcome is None
        and records[0].prompt_version == "hani-v1/answer-or-refuse"
    )
    assert records[0].meta["variant_id"] == "toy:0:untouched"
    assert {"commit", "dirty"} <= set(records[0].meta["harness"])

    build_gold(ds, timeout_s=5, root=tmp_path)
    digests = gold_digests(read_gold("toy", tmp_path))
    outcomes = [judge(r, digests, v) for r in records]
    assert [j.outcome for j in outcomes] == ["correct", "abstain"]
    assert outcomes[1].strict is True

    assert (
        run(ds, v, ids, template(), FakeClient([]), settings, root=tmp_path) == 0
    )  # nothing left to run
