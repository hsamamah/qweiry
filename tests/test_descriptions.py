"""Tests for `qweiry.descriptions`: BIRD's per-table description CSVs (D5)."""

import sqlite3

import pytest

from qweiry.descriptions import (
    load_descriptions,
    read_descriptions,
    schema_descriptions,
)

HEADER = "original_column_name,column_name,column_description,data_format,value_description\n"


def _db(tmp_path, files: dict[str, bytes]):
    folder = tmp_path / "db1" / "database_description"
    folder.mkdir(parents=True)
    for name, raw in files.items():
        (folder / name).write_bytes(raw)
    return tmp_path / "db1"


def test_reads_a_row_and_keeps_empty_fields_empty(tmp_path):
    raw = (
        HEADER
        + 'CDSCode,CDSCode,CDSCode,text,\nName,school name,"the name, in full",text,\n'
    ).encode()
    d = read_descriptions(_db(tmp_path, {"schools.csv": raw}))
    assert set(d) == {("schools", "CDSCode"), ("schools", "Name")}
    assert d["schools", "Name"].description == "the name, in full"
    assert d["schools", "CDSCode"].value_description == ""


def test_a_utf8_bom_is_dropped_from_the_first_column_name(tmp_path):
    raw = b"\xef\xbb\xbf" + (HEADER + "A,a,desc,text,\n").encode()
    assert ("t", "A") in read_descriptions(_db(tmp_path, {"t.csv": raw}))


def test_a_cp1252_file_decodes(tmp_path):
    raw = (HEADER + "A,a,café ’s,text,\n").encode("cp1252")
    d = read_descriptions(_db(tmp_path, {"t.csv": raw}))
    assert d["t", "A"].description == "café ’s"


def test_a_duplicate_column_raises(tmp_path):
    raw = (HEADER + "A,a,x,text,\nA,a,y,text,\n").encode()
    with pytest.raises(ValueError, match="duplicate"):
        read_descriptions(_db(tmp_path, {"t.csv": raw}))


def test_a_database_without_the_folder_is_empty(tmp_path):
    assert read_descriptions(tmp_path) == {}


def test_text_is_the_description_then_the_value_notes_without_the_readable_name(
    tmp_path,
):
    raw = (HEADER + "A,Readable,desc,text,big\nB,Readable,,text,\n").encode()
    d = read_descriptions(_db(tmp_path, {"t.csv": raw}))
    assert d["t", "A"].text() == "desc\nbig"
    assert d["t", "B"].text() == ""


def test_schema_descriptions_leaves_out_empty_texts(tmp_path):
    raw = (HEADER + "A,a,desc,text,\nB,b,,text,\n").encode()
    assert schema_descriptions(read_descriptions(_db(tmp_path, {"t.csv": raw}))) == {
        "t": {"A": "desc"}
    }


@pytest.mark.slow
def test_real_bird_descriptions_cover_every_column(real_root):
    root = real_root("bird", "dev_databases")
    everything = load_descriptions(root)
    assert len(everything) == 11
    for db_id, descs in everything.items():
        con = sqlite3.connect(root / "dev_databases" / db_id / f"{db_id}.sqlite")
        names = [
            t
            for (t,) in con.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        ]
        cols = {
            (t, r[1]) for t in names for r in con.execute(f'pragma table_info("{t}")')
        }
        assert set(descs) == cols
