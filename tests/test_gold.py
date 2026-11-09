"""Offline tests for `qweiry.gold` (T5). Each test builds a tiny `.sqlite` file in `tmp_path`."""

import sqlite3
from pathlib import Path

import pytest

from qweiry import gold, jsonl
from qweiry.gold import build_gold, gold_path, read_gold
from qweiry.models import Dataset, Question

FOREVER = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT count(*) FROM n"


def make_dataset(tmp_path: Path, gold_sqls: dict[str, str | None]) -> Dataset:
    db = tmp_path / "shop.sqlite"
    if not db.exists():  # a test may build a second, bigger dataset over the same file
        con = sqlite3.connect(db)
        con.executescript(
            """
            CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT, price REAL, blob BLOB);
            INSERT INTO item VALUES (1, 'pen', 1.5, NULL), (2, 'ink', 2.0, x'00ff'), (3, 'pad', NULL, NULL);
            """
        )
        con.commit()
        con.close()
    questions = [
        Question(
            benchmark="toy",
            uid=f"toy:{native}",
            native_id=native,
            db_id="shop",
            question="?",
            gold_sql=sql,
        )
        for native, sql in gold_sqls.items()
    ]
    return Dataset("toy", questions, {"shop": db})


def test_ok_entry_keeps_every_row_columns_and_reads(tmp_path):
    ds = make_dataset(tmp_path, {"0": "SELECT name, price FROM item ORDER BY id"})
    counts = build_gold(ds, timeout_s=5, root=tmp_path)
    entry = read_gold("toy", tmp_path)["toy:0"]
    assert counts["ok"] == 1
    assert entry.status == "ok"
    assert entry.rows == [("pen", 1.5), ("ink", 2.0), ("pad", None)]
    assert entry.columns == ["name", "price"]
    assert entry.reads == {
        ("item", "name"),
        ("item", "price"),
        ("item", "id"),
    }  # id is read by ORDER BY
    assert entry.error is None


def test_bytes_and_none_survive_the_round_trip(tmp_path):
    ds = make_dataset(tmp_path, {"0": "SELECT blob FROM item ORDER BY id"})
    build_gold(ds, timeout_s=5, root=tmp_path)
    assert read_gold("toy", tmp_path)["toy:0"].rows == [
        (None,),
        (b"\x00\xff",),
        (None,),
    ]


def test_a_timeout_is_excluded_and_counted_not_fixed(tmp_path):
    ds = make_dataset(tmp_path, {"0": FOREVER, "1": "SELECT 1"})
    counts = build_gold(ds, timeout_s=0.3, root=tmp_path)
    entries = read_gold("toy", tmp_path)
    assert entries["toy:0"].status == "timeout"
    assert entries["toy:0"].rows is None
    assert entries["toy:1"].status == "ok"
    assert (counts["timeout"], counts["ok"]) == (1, 1)


def test_a_failing_query_is_an_error_entry_with_sqlites_message(tmp_path):
    ds = make_dataset(tmp_path, {"0": "SELECT nope FROM item"})
    counts = build_gold(ds, timeout_s=5, root=tmp_path)
    entry = read_gold("toy", tmp_path)["toy:0"]
    assert entry.status == "error"
    assert "no such column" in entry.error
    assert counts["error"] == 1


def test_questions_without_gold_sql_are_counted_not_stored(tmp_path):
    ds = make_dataset(tmp_path, {"0": "SELECT 1", "1": None})
    counts = build_gold(ds, timeout_s=5, root=tmp_path)
    assert set(read_gold("toy", tmp_path)) == {"toy:0"}
    assert counts["no_gold"] == 1


def test_a_cached_uid_is_not_run_again(tmp_path, monkeypatch):
    ds = make_dataset(tmp_path, {"0": "SELECT 1"})
    build_gold(ds, timeout_s=5, root=tmp_path)
    ran = []
    real = gold.Database.run_sql

    def spy(self, sql, **kw):
        ran.append(sql)
        return real(self, sql, **kw)

    monkeypatch.setattr(gold.Database, "run_sql", spy)
    bigger = make_dataset(tmp_path, {"0": "SELECT 1", "1": "SELECT 2"})
    counts = build_gold(bigger, timeout_s=5, root=tmp_path)
    assert ran == ["SELECT 2"]
    assert counts["ok"] == 2


def test_no_cache_reads_as_empty(tmp_path):
    assert read_gold("toy", tmp_path) == {}


def test_a_failed_build_leaves_the_old_file_untouched(tmp_path, monkeypatch):
    ds = make_dataset(tmp_path, {"0": "SELECT 1"})
    build_gold(ds, timeout_s=5, root=tmp_path)
    before = gold_path("toy", tmp_path).read_bytes()

    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(jsonl.os, "replace", boom)
    bigger = make_dataset(tmp_path, {"0": "SELECT 1", "1": "SELECT 2"})
    with pytest.raises(RuntimeError):
        build_gold(bigger, timeout_s=5, root=tmp_path)
    assert gold_path("toy", tmp_path).read_bytes() == before


def test_a_corrupt_line_raises_with_its_position(tmp_path):
    path = gold_path("toy", tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('{"uid": "toy:0"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 1"):
        read_gold("toy", tmp_path)


@pytest.mark.slow
def test_bird_gold_runs_on_the_real_databases(real_root, tmp_path):
    from qweiry import load

    real_root("bird", Path("dev_databases"))
    ds = load("bird")
    sample = Dataset(ds.benchmark, ds.questions[:25], ds.databases)
    counts = build_gold(sample, timeout_s=30, root=tmp_path)
    assert counts["ok"] + counts["timeout"] + counts["error"] == 25
