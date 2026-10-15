"""Spider 1 dev loader tests. Counts in the slow test were measured 2026-10-14 from the real
spider_data.zip (sha256 pinned in qweiry.spider1)."""

import hashlib
import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from qweiry import spider1
from qweiry.download import ChecksumMismatch, MissingDatabase

ROWS = [
    {"db_id": "d1", "query": "SELECT count(*) FROM t", "question": "How many?"},
    {"db_id": "d1", "query": "SELECT count(*) FROM t", "question": "How many?"},
    {"db_id": "d2", "query": "SELECT x FROM u", "question": "List x"},
]


def _sqlite_bytes(tmp: Path, table: str) -> bytes:
    p = tmp / f"{table}.db"
    c = sqlite3.connect(p)
    c.execute(f"CREATE TABLE {table} (x INTEGER)")
    c.execute(f"INSERT INTO {table} VALUES (1)")
    c.commit()
    c.close()
    return p.read_bytes()


@pytest.fixture
def fixture_zip(tmp_path: Path, monkeypatch) -> Path:
    z = tmp_path / "src.zip"
    r = spider1.ARCHIVE_ROOT
    with zipfile.ZipFile(z, "w") as f:
        f.writestr(f"{r}/dev.json", json.dumps(ROWS))
        f.writestr(f"{r}/dev_gold.sql", "x")
        f.writestr(f"{r}/.DS_Store", "junk")
        f.writestr(f"__MACOSX/{r}/._dev.json", "junk")
        f.writestr(f"{r}/train_spider.json", "[]")
        f.writestr(f"{r}/database/d1/d1.sqlite", _sqlite_bytes(tmp_path, "t"))
        f.writestr(f"{r}/database/d1/._d1.sqlite", "junk")
        f.writestr(f"{r}/database/d1/schema.sql", "x")
        f.writestr(f"{r}/database/d2/d2.sqlite", _sqlite_bytes(tmp_path, "u"))
        f.writestr(f"{r}/database/train_only/train_only.sqlite", "not dev")
    sha = hashlib.sha256(z.read_bytes()).hexdigest()
    monkeypatch.setattr(spider1, "SHA256", sha)
    monkeypatch.setattr(spider1, "SIZE", z.stat().st_size)
    return z


def _no_network(*a, **k):
    raise AssertionError("network used")


def test_download_load_fixture(tmp_path, fixture_zip, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / spider1.ZIP_NAME).write_bytes(fixture_zip.read_bytes())
    monkeypatch.setattr(spider1.urllib.request, "urlopen", _no_network)
    assert spider1.download(root) == root
    ds = spider1.load(root)
    assert ds.benchmark == "spider1"
    assert [q.uid for q in ds.questions] == ["spider1:0", "spider1:1", "spider1:2"]
    assert [q.native_id for q in ds.questions] == [0, 1, 2]
    q = ds.questions[2]
    assert (q.db_id, q.question, q.gold_sql) == ("d2", "List x", "SELECT x FROM u")
    assert q.evidence is None and q.difficulty is None
    assert set(ds.databases) == {"d1", "d2"}
    assert all(p.is_file() for p in ds.databases.values())
    tree = root / spider1.ARCHIVE_ROOT
    assert not (tree / ".DS_Store").exists()
    assert not list(tree.rglob("._*"))
    assert not (tree / "train_spider.json").exists()
    assert not (tree / "database" / "train_only").exists()
    assert (tree / "database" / "d1" / "schema.sql").exists()
    assert not (root / "__MACOSX").exists()


def test_download_idempotent(tmp_path, fixture_zip, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / spider1.ZIP_NAME).write_bytes(fixture_zip.read_bytes())
    spider1.download(root)
    db = spider1.load(root).databases["d1"]
    mtime = db.stat().st_mtime_ns
    monkeypatch.setattr(spider1.urllib.request, "urlopen", _no_network)
    spider1.download(root)
    assert db.stat().st_mtime_ns == mtime


def test_checksum_mismatch_never_extracts(tmp_path, fixture_zip, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / spider1.ZIP_NAME).write_bytes(fixture_zip.read_bytes())
    monkeypatch.setattr(spider1, "SHA256", "0" * 64)

    class Resp:
        def __init__(self):
            self.b = b"<html>virus scan warning</html>"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            b, self.b = self.b, b""
            return b

    monkeypatch.setattr(spider1.urllib.request, "urlopen", lambda *a, **k: Resp())
    with pytest.raises(ChecksumMismatch, match="manually"):
        spider1.download(root)
    assert not (root / spider1.ARCHIVE_ROOT).exists()
    assert not (root / (spider1.ZIP_NAME + ".part")).exists()


def test_missing_sqlite_raises(tmp_path):
    tree = tmp_path / spider1.ARCHIVE_ROOT
    tree.mkdir()
    (tree / "dev.json").write_text(json.dumps(ROWS))
    with pytest.raises(MissingDatabase):
        spider1.load(tmp_path)


def _real_root(real_root) -> Path:
    return real_root("spider1", Path("spider_data") / "dev.json")


@pytest.mark.slow
def test_real_dev(real_root):
    ds = spider1.load(_real_root(real_root))
    assert len(ds.questions) == 1034
    assert len(ds.databases) == 20
    assert len({q.uid for q in ds.questions}) == 1034
    assert ds.questions[0].uid == "spider1:0"
    assert ds.questions[0].gold_sql == "SELECT count(*) FROM singer"
    assert all(q.gold_sql and q.question for q in ds.questions)
    assert {q.db_id for q in ds.questions} == set(ds.databases)
    failures = []
    for q in ds.questions:
        c = sqlite3.connect(f"file:{ds.databases[q.db_id]}?mode=ro", uri=True)
        try:
            c.execute(q.gold_sql).fetchall()
        except sqlite3.Error:
            failures.append(q.uid)
        finally:
            c.close()
    # Measured: 2 gold queries (dev rows 455, 456) hit invalid UTF-8 in data; reported, not repaired.
    assert failures == ["spider1:455", "spider1:456"]
