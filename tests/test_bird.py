import hashlib
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from qweiry import bird
from qweiry import download as dl

RECORDS = [
    {
        "question_id": 0,
        "db_id": "alpha",
        "question": "q0",
        "evidence": "",
        "SQL": "SELECT 1",
        "difficulty": "simple",
    },
    {
        "question_id": 1,
        "db_id": "beta",
        "question": "q1",
        "evidence": "e1",
        "SQL": "SELECT 2",
        "difficulty": "moderate",
    },
]


def _sqlite_bytes(tmp: Path) -> bytes:
    p = tmp / "x.sqlite"
    con = sqlite3.connect(p)
    con.execute("create table t(a)")
    con.commit()
    con.close()
    return p.read_bytes()


@pytest.fixture
def fixture_zip(tmp_path, monkeypatch):
    """A tiny dev.zip shaped like BIRD's: nested dev_databases.zip, macOS cruft."""
    build = tmp_path / "build"
    build.mkdir()
    db = _sqlite_bytes(build)
    nested = build / "dev_databases.zip"
    with zipfile.ZipFile(nested, "w") as zf:
        for name in ("alpha", "beta"):
            zf.writestr(f"dev_databases/{name}/{name}.sqlite", db)
            zf.writestr(f"dev_databases/{name}/database_description/t.csv", "a\n")
            zf.writestr(f"dev_databases/{name}/database_description/._t.csv", "\x00")
        zf.writestr("dev_databases/.DS_Store", "\x00")
        zf.writestr("__MACOSX/dev_databases/._x", "\x00")
    archives = tmp_path / "data"
    archives.mkdir()
    zip_path = archives / "dev.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("dev_20240627/dev.json", json.dumps(RECORDS))
        zf.writestr("dev_20240627/dev_tables.json", "[]")
        zf.write(nested, "dev_20240627/dev_databases.zip")
        zf.writestr("__MACOSX/dev_20240627/._dev.json", "\x00")
    monkeypatch.setattr(
        bird, "DEV_ZIP_SHA256", hashlib.sha256(zip_path.read_bytes()).hexdigest()
    )

    def no_network(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(dl, "download", no_network)
    return archives


def test_download_extracts_filters_and_loads(fixture_zip):
    root = bird.download(fixture_zip / "bird")
    assert root == fixture_zip / "bird"
    assert not [
        p for p in root.rglob("*") if dl.is_macos_cruft(str(p.relative_to(root)))
    ]
    ds = bird.load(root)
    assert ds.benchmark == "bird"
    assert sorted(ds.databases) == ["alpha", "beta"]
    assert all(p.is_file() for p in ds.databases.values())
    q0, q1 = ds.questions
    assert q0.native_id == 0 and q0.native_id is not None
    assert (q0.uid, q1.uid) == ("bird:0", "bird:1")
    assert q0.gold_sql == "SELECT 1"
    assert (q0.evidence, q1.evidence) == ("", "e1")
    assert (q0.difficulty, q0.db_id, q0.question) == ("simple", "alpha", "q0")


def test_download_is_idempotent(fixture_zip):
    root = bird.download(fixture_zip / "bird")
    marker = root / "dev_databases" / "alpha" / "keep.txt"
    marker.write_text("x")
    assert bird.download(fixture_zip / "bird") == root
    assert marker.exists()


def test_download_rejects_bad_checksum_before_extracting(fixture_zip, monkeypatch):
    monkeypatch.setattr(bird, "DEV_ZIP_SHA256", "0" * 64)
    with pytest.raises(dl.ChecksumMismatch, match="mismatch"):
        bird.download(fixture_zip / "bird")
    assert not (fixture_zip / "bird").exists()


def test_load_raises_on_duplicate_uid(fixture_zip):
    root = bird.download(fixture_zip / "bird")
    path = root / bird.QUESTIONS_REL
    dup = [dict(RECORDS[0]), dict(RECORDS[0])]
    path.write_text(json.dumps(dup))
    with pytest.raises(ValueError, match="duplicate uid"):
        bird.load(root)


def test_load_raises_on_missing_database(fixture_zip):
    root = bird.download(fixture_zip / "bird")
    (root / "dev_databases" / "beta" / "beta.sqlite").unlink()
    with pytest.raises(dl.MissingDatabase, match="beta"):
        bird.load(root)


def test_download_repairs_a_tree_that_lost_a_database(fixture_zip):
    # A killed extraction leaves dev.json and some databases. "Some database exists" must not
    # count as extracted, or load() would fail later with no hint to re-extract.
    root = bird.download(fixture_zip / "bird")
    (root / "dev_databases" / "beta" / "beta.sqlite").unlink()
    assert bird.download(fixture_zip / "bird") == root
    assert sorted(bird.load(root).databases) == ["alpha", "beta"]
    assert not (root / ".dev_databases.partial").exists()


def test_load_ignores_a_cruft_named_parent_directory(fixture_zip, tmp_path):
    # Cruft is judged on the path inside the benchmark root, not on where the root lives.
    moved = tmp_path / "__MACOSX" / "keep"
    moved.parent.mkdir()
    bird.download(fixture_zip / "bird")
    (fixture_zip / "bird").rename(moved)
    assert sorted(bird.load(moved).databases) == ["alpha", "beta"]


# Counts below were measured on the real BIRD dev download.
@pytest.mark.slow
def test_real_bird_dev(real_root):
    root = real_root("bird", bird.QUESTIONS_REL)
    ds = bird.load(root)
    assert len(ds.questions) == 1534
    assert len(ds.databases) == 11
    assert [q.native_id for q in ds.questions] == list(range(1534))
    assert [q.uid for q in ds.questions] == [f"bird:{i}" for i in range(1534)]
    assert len({q.uid for q in ds.questions}) == 1534
    assert all(q.gold_sql and q.difficulty for q in ds.questions)
    assert {q.difficulty for q in ds.questions} == {"simple", "moderate", "challenging"}
    zip_path = root.parent / "dev.zip"
    if zip_path.exists():
        assert zip_path.stat().st_size == bird.DEV_ZIP_BYTES
