"""Offline tests for `qweiry.prescreen`: each leak pattern on a tiny database."""

import sqlite3

from qweiry.prescreen import leak_hints

DDL = """
CREATE TABLE schools (code TEXT, county TEXT, district TEXT, url TEXT, name TEXT);
CREATE TABLE rates (n INTEGER, enrolled INTEGER, pct REAL, other REAL);
"""


def make_db(tmp_path):
    path = tmp_path / "db.sqlite"
    con = sqlite3.connect(path)
    con.executescript(DDL)
    counties = ["Alameda", "Butte", "Colusa"]
    for i in range(30):
        county = counties[i % 3]
        name = f"School{i:02d}"
        con.execute(
            "INSERT INTO schools VALUES (?, ?, ?, ?, ?)",
            (
                f"{i % 3 + 1:02d}{i:05d}",
                county,
                f"D{i % 6}",
                f"https://x.org/{name}_High",
                name,
            ),
        )
        con.execute(
            "INSERT INTO rates VALUES (?, ?, ?, ?)",
            (i + 1, 2 * i + 10, (i + 1) / (2 * i + 10), i % 4),
        )
    con.commit()
    con.close()
    return path


def test_a_code_prefix_and_a_grouping_column_are_found(tmp_path):
    hints = leak_hints(make_db(tmp_path), "schools", "county")
    assert any("first 2 characters of `code`" in h for h in hints)
    assert any("determined by `district`" in h for h in hints)


def test_a_name_inside_a_url_is_found(tmp_path):
    hints = leak_hints(make_db(tmp_path), "schools", "name")
    assert any("contained in `url`" in h for h in hints)


def test_a_stored_rate_is_rebuilt_from_two_columns(tmp_path):
    db = make_db(tmp_path)
    assert any("equals `n` / `enrolled`" in h for h in leak_hints(db, "rates", "pct"))
    assert any("equals `n` / `pct`" in h for h in leak_hints(db, "rates", "enrolled"))


def test_nothing_is_reported_for_an_independent_column(tmp_path):
    assert leak_hints(make_db(tmp_path), "rates", "other") == []
