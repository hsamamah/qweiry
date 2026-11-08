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
