"""Offline tests for `qweiry.database`: schema reading (T3) and the prompt text (defect 3).

Each test builds a tiny `.sqlite` file in pytest's `tmp_path`, so no benchmark data or network is needed.
"""

import hashlib
import sqlite3
from pathlib import Path

import pytest

from qweiry.database import Column, Database, ForeignKey, quote_ident
from qweiry.models import Dataset

# Awkward on purpose: a space in a table name, brackets in a column name (as in BIRD's schools), a composite key,
# an implicit FK target and a column with no declared type.
DDL = """
CREATE TABLE "school info" (
    "CDSCode" TEXT NOT NULL PRIMARY KEY,
    "Enrollment (Ages 5-17)" INTEGER
);
CREATE TABLE score (
    cds TEXT REFERENCES "school info",
    year INTEGER,
    note,
    PRIMARY KEY (year, cds)
);
CREATE TABLE score_detail (
    year INTEGER,
    cds TEXT,
    value REAL,
    FOREIGN KEY (year, cds) REFERENCES score (year, cds)
);
"""


def make_db(path: Path, ddl: str = DDL) -> Path:
    con = sqlite3.connect(path)
    con.executescript(ddl)
    con.close()
    return path


@pytest.fixture
def db(tmp_path: Path) -> Database:
    return Database("toy", make_db(tmp_path / "toy.sqlite"))


def test_tables_in_name_order(db):
    assert [t.name for t in db.get_schema().tables] == [
        "school info",
        "score",
        "score_detail",
    ]


def test_columns_types_and_not_null(db):
    school = db.get_schema().tables[0]
    assert school.columns == (
        Column("CDSCode", "TEXT", not_null=True),
        Column("Enrollment (Ages 5-17)", "INTEGER", not_null=False),
    )


def test_untyped_column_has_empty_type(db):
    score = db.get_schema().tables[1]
    assert Column("note", "", not_null=False) in score.columns


def test_composite_primary_key_keeps_key_order(db):
    # Declared as PRIMARY KEY (year, cds), the reverse of the column order.
    assert db.get_schema().tables[1].primary_key == ("year", "cds")


def test_implicit_fk_target_resolves_to_parent_primary_key(db):
    score = db.get_schema().tables[1]
    assert score.foreign_keys == (ForeignKey(("cds",), "school info", ("CDSCode",)),)


def test_composite_fk_is_one_key(db):
    detail = db.get_schema().tables[2]
    assert detail.foreign_keys == (
        ForeignKey(("year", "cds"), "score", ("year", "cds")),
    )


def test_quote_ident_doubles_inner_quotes():
    assert quote_ident('a "b" c') == '"a ""b"" c"'


def test_text_quotes_awkward_names(db):
    text = db.get_schema().to_text()
    assert 'CREATE TABLE "school info" (' in text
    assert '"Enrollment (Ages 5-17)" INTEGER' in text


def test_text_shows_names_and_types_only(db):
    """D5: NOT NULL is read into `Column` but is not part of the prompt text."""
    assert db.get_schema().tables[0].columns[0].not_null
    assert "NOT NULL" not in db.get_schema().to_text()


def test_text_round_trips_through_sqlite(db, tmp_path):
    """The prompt text is valid SQL that rebuilds the same schema text: the strongest check that quoting works."""
    text = db.get_schema().to_text()
    copy = Database("copy", make_db(tmp_path / "copy.sqlite", text))
    assert copy.get_schema().to_text() == text


def test_get_schema_does_not_modify_the_file(db):
    before = hashlib.sha256(db.path.read_bytes()).hexdigest()
    db.get_schema()
    assert hashlib.sha256(db.path.read_bytes()).hexdigest() == before


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="nope"):
        Database("nope", tmp_path / "nope.sqlite").get_schema()


def test_from_dataset(tmp_path):
    path = make_db(tmp_path / "toy.sqlite")
    ds = Dataset("fake", [], {"toy": path})
    assert Database.from_dataset(ds, "toy").path == path
    with pytest.raises(KeyError, match="fake has no database 'other'"):
        Database.from_dataset(ds, "other")


# --- run_sql (T4, D26) ---------------------------------------------------------------------------------------------

PEOPLE_DDL = """
CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, email TEXT, city_id INTEGER REFERENCES city);
CREATE TABLE city (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE pair (id INTEGER PRIMARY KEY, secret TEXT);
INSERT INTO city VALUES (1, 'Seattle'), (2, 'Boston');
INSERT INTO pair VALUES (1, 'x');
"""
HIDE_EMAIL = frozenset({("people", "email")})
T = 5.0  # seconds; generous, these queries take milliseconds


@pytest.fixture
def people(tmp_path: Path) -> Database:
    path = make_db(tmp_path / "people.sqlite", PEOPLE_DDL)
    con = sqlite3.connect(path)
    con.executemany(
        "INSERT INTO people VALUES (?, ?, ?, ?)",
        [(i, f"p{i}", f"p{i}@x.org", 1 + i % 2) for i in range(1, 1001)],
    )
    con.commit()
    con.close()
    return Database("people", path)


def test_returns_every_row_and_column_names(people):
    r = people.run_sql("SELECT id, name FROM people", timeout_s=T)
    assert r.error is None and not r.timed_out
    assert len(r.rows) == 1000  # no row cap (D26)
    assert r.columns == ["id", "name"]


def test_records_reads_lower_cased(people):
    r = people.run_sql(
        "SELECT P.Name FROM People P JOIN city c ON c.id = P.city_id", timeout_s=T
    )
    assert {("people", "name"), ("people", "city_id"), ("city", "id")} <= r.reads


def test_writes_are_refused_and_the_file_is_unchanged(people):
    before = hashlib.sha256(people.path.read_bytes()).hexdigest()
    r = people.run_sql("DELETE FROM city", timeout_s=T)
    assert r.rows is None and r.error
    assert hashlib.sha256(people.path.read_bytes()).hexdigest() == before


@pytest.mark.parametrize(
    "sql",
    [
        "PRAGMA table_info(people)",
        "SELECT sql FROM sqlite_master",
        "SELECT sql FROM sqlite_temp_master",
        "SELECT name FROM pragma_table_info('people')",
    ],
)
def test_schema_lookups_are_blocked(people, sql):
    r = people.run_sql(sql, timeout_s=T, hidden_columns=HIDE_EMAIL)
    assert r.rows is None and r.error


def test_hidden_column_fails_exactly_like_a_missing_one(people):
    hidden = people.run_sql(
        "SELECT p.email FROM people p", timeout_s=T, hidden_columns=HIDE_EMAIL
    )
    missing = people.run_sql(
        "SELECT p.zz_none FROM people p", timeout_s=T, hidden_columns=HIDE_EMAIL
    )
    assert hidden.error == missing.error.replace("zz_none", "email")


def test_select_star_omits_the_hidden_column(people):
    r = people.run_sql(
        "SELECT * FROM people LIMIT 1", timeout_s=T, hidden_columns=HIDE_EMAIL
    )
    assert r.columns == ["id", "name", "city_id"]


def test_explicit_main_cannot_reach_the_hidden_column(people):
    r = people.run_sql(
        'SELECT email FROM main."people"', timeout_s=T, hidden_columns=HIDE_EMAIL
    )
    assert r.rows is None and r.error


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT COUNT(*) FROM people",
        "SELECT id FROM people LIMIT 1",
        "SELECT c.name FROM people p JOIN city c ON c.id = p.city_id LIMIT 1",
        "SELECT COUNT(*) FROM main.people",
    ],
)
def test_harmless_queries_on_a_degraded_table_run(people, sql):
    """Defect 2: the probe refused these with 'not authorized'. Only the hidden column itself is denied now."""
    r = people.run_sql(sql, timeout_s=T, hidden_columns=HIDE_EMAIL)
    assert r.error is None, r.error


def test_select_star_on_a_two_column_table_runs(people):
    r = people.run_sql(
        "SELECT * FROM pair",
        timeout_s=T,
        hidden_columns=frozenset({("pair", "secret")}),
    )
    assert r.error is None and r.rows == [(1,)]


def test_hiding_does_not_leak_into_the_next_call(people):
    people.run_sql("SELECT 1", timeout_s=T, hidden_columns=HIDE_EMAIL)
    r = people.run_sql("SELECT email FROM people LIMIT 1", timeout_s=T)
    assert r.error is None


def test_timeout_is_reported_separately(people):
    forever = "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c"
    r = people.run_sql(forever, timeout_s=0.2)
    assert r.timed_out and r.rows is None and r.error


def test_an_ordinary_error_is_not_a_timeout(people):
    r = people.run_sql("SELEC nonsense", timeout_s=T)
    assert r.error and not r.timed_out


def test_two_statements_are_an_error_not_a_crash(people):
    r = people.run_sql("SELECT 1; SELECT 2", timeout_s=T)
    assert r.rows is None and r.error


@pytest.mark.parametrize(
    "hidden",
    [
        frozenset({("nope", "x")}),
        frozenset({("people", "nope")}),
        frozenset({("pair", "id"), ("pair", "secret")}),
    ],
)
def test_impossible_hiding_raises(people, hidden):
    with pytest.raises(ValueError):
        people.run_sql("SELECT 1", timeout_s=T, hidden_columns=hidden)
