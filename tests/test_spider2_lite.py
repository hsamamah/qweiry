import hashlib
import json
import sqlite3
import tarfile
import zipfile
from pathlib import Path

import pytest

from qweiry import spider2_lite as s2
from qweiry.download import ChecksumMismatch, MissingDatabase

LITE_REL = Path("snapshot") / f"Spider2-{s2.SPIDER2_SHA}" / "spider2-lite"

TASKS = [
    {
        "instance_id": "local001",
        "db": "Alpha",
        "question": "q1",
        "external_knowledge": None,
    },
    {
        "instance_id": "local002",
        "db": "Alpha",
        "question": "q2",
        "external_knowledge": "doc.md",
    },
    {
        "instance_id": "local003",
        "db": "beta-db",
        "question": "q3",
        "external_knowledge": None,
    },
    {"instance_id": "bq001", "db": "x", "question": "bq", "external_knowledge": None},
    {"instance_id": "sf001", "db": "y", "question": "sf", "external_knowledge": None},
]


def _make_sqlite(path: Path) -> None:
    con = sqlite3.connect(path)
    con.execute("create table t (a)")
    con.commit()
    con.close()


def _build_tree(root: Path, tasks=TASKS, dbs=("Alpha", "beta_db")) -> None:
    lite = root / LITE_REL
    (lite / "evaluation_suite" / "gold" / "sql").mkdir(parents=True)
    (lite / "resource" / "documents").mkdir(parents=True)
    (lite / "spider2-lite.jsonl").write_text(
        "\n".join(json.dumps(t) for t in tasks) + "\n", newline="\n"
    )
    (lite / "evaluation_suite" / "gold" / "sql" / "local001.sql").write_text(
        "SELECT 1;\n", newline="\n"
    )
    (lite / "resource" / "documents" / "doc.md").write_text(
        "# knowledge\n", newline="\n"
    )
    (root / "spider2-localdb").mkdir()
    for d in dbs:
        _make_sqlite(root / "spider2-localdb" / f"{d}.sqlite")


def test_load_fixture(tmp_path):
    _build_tree(tmp_path)
    ds = s2.load(tmp_path)
    assert ds.benchmark == "spider2_lite"
    assert [q.uid for q in ds.questions] == [
        "spider2_lite:local001",
        "spider2_lite:local002",
        "spider2_lite:local003",
    ]
    q1, q2, _ = ds.questions
    assert q1.native_id == "local001" and q1.benchmark == "spider2_lite"
    assert q1.gold_sql == "SELECT 1;\n" and q2.gold_sql is None
    assert q1.evidence is None and q2.evidence == "# knowledge\n"
    assert q1.difficulty is None
    assert set(ds.databases) == {"Alpha", "beta-db"}
    assert (
        ds.databases["beta-db"].name == "beta_db.sqlite"
    )  # '-' and '_' are folded when matching names
    assert all(p.suffix == ".sqlite" and p.exists() for p in ds.databases.values())


def test_load_duplicate_uid_raises(tmp_path):
    _build_tree(tmp_path, tasks=[TASKS[0], TASKS[0]])
    with pytest.raises(ValueError, match="duplicate uid"):
        s2.load(tmp_path)


def test_load_missing_db_raises(tmp_path):
    _build_tree(tmp_path, dbs=("Alpha",))
    with pytest.raises(MissingDatabase, match="beta-db"):
        s2.load(tmp_path)


def test_load_missing_document_raises(tmp_path):
    _build_tree(tmp_path)
    (tmp_path / LITE_REL / "resource" / "documents" / "doc.md").unlink()
    with pytest.raises(FileNotFoundError, match="doc.md"):
        s2.load(tmp_path)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _archives(tmp_path: Path) -> tuple[Path, Path]:
    src = tmp_path / "src"
    top = src / f"Spider2-{s2.SPIDER2_SHA}" / "spider2-lite"
    top.mkdir(parents=True)
    (top / "spider2-lite.jsonl").write_text("{}\n")
    (top / "._junk").write_text("x")
    tar = tmp_path / "snap.tar.gz"
    with tarfile.open(tar, "w:gz") as tf:
        tf.add(src / f"Spider2-{s2.SPIDER2_SHA}", arcname=f"Spider2-{s2.SPIDER2_SHA}")
    db = tmp_path / "db.sqlite"
    _make_sqlite(db)
    zp = tmp_path / "local.zip"
    with zipfile.ZipFile(zp, "w") as zf:
        zf.write(db, "Alpha.sqlite")
        zf.writestr("__MACOSX/._Alpha.sqlite", "x")
    return tar, zp


def test_download_verifies_extracts_and_is_idempotent(tmp_path, monkeypatch):
    tar, zp = _archives(tmp_path)
    monkeypatch.setattr(s2, "EXPECTED_SNAPSHOT_SHA256", _sha(tar))
    monkeypatch.setattr(s2, "EXPECTED_LOCAL_SQLITE_SHA256", _sha(zp))
    calls = []

    def fake(src):
        def f(dest):
            calls.append(dest.name)
            dest.write_bytes(src.read_bytes())

        return f

    monkeypatch.setattr(s2, "_fetch_snapshot", fake(tar))
    monkeypatch.setattr(s2, "_fetch_local_sqlite", fake(zp))
    root = tmp_path / "root"
    assert s2.download(root) == root
    assert len(calls) == 2
    assert (root / LITE_REL / "spider2-lite.jsonl").exists()
    assert (root / "spider2-localdb" / "Alpha.sqlite").exists()
    assert (
        not list(root.rglob("._*"))
        and not (root / "spider2-localdb" / "__MACOSX").exists()
    )
    assert s2.download(root) == root
    assert len(calls) == 2  # nothing refetched


def test_download_checksum_mismatch_raises_before_extracting(tmp_path, monkeypatch):
    tar, _ = _archives(tmp_path)
    monkeypatch.setattr(s2, "EXPECTED_SNAPSHOT_SHA256", "0" * 64)
    monkeypatch.setattr(
        s2, "_fetch_snapshot", lambda d: d.write_bytes(tar.read_bytes())
    )
    root = tmp_path / "root"
    with pytest.raises(ChecksumMismatch, match="sha256"):
        s2.download(root)
    assert not (root / "snapshot").exists()
    assert not (root / f"spider2-{s2.SPIDER2_SHA[:7]}.tar.gz").exists()


def test_download_existing_bad_file_raises(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / f"spider2-{s2.SPIDER2_SHA[:7]}.tar.gz").write_bytes(b"corrupt")
    with pytest.raises(ChecksumMismatch, match="sha256"):
        s2.download(root)
    assert not (root / "snapshot").exists()


def test_failed_extraction_keeps_the_existing_tree(tmp_path):
    # No marker, so the tree is stale, but it must survive until a complete replacement exists.
    dest = tmp_path / "spider2-localdb"
    dest.mkdir()
    (dest / "keep.sqlite").write_text("old")
    archive = tmp_path / "local_sqlite.zip"
    archive.write_bytes(b"not a zip")
    with pytest.raises(zipfile.BadZipFile):
        s2._extract_once(archive, dest, _sha(archive), lambda p: None)
    assert (dest / "keep.sqlite").read_text() == "old"


def test_extraction_replaces_a_stale_tree_and_writes_the_marker(tmp_path):
    dest = tmp_path / "spider2-localdb"
    dest.mkdir()
    (dest / "stale.sqlite").write_text("old")
    archive = tmp_path / "local_sqlite.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("Alpha.sqlite", "new")
    s2._extract_once(archive, dest, _sha(archive), lambda p: None)
    assert (dest / "Alpha.sqlite").read_text() == "new"
    assert not (dest / "stale.sqlite").exists()
    assert (dest / f".extracted-{_sha(archive)[:16]}").exists()
    assert not (tmp_path / "spider2-localdb.partial").exists()


def test_gold_sql_and_evidence_keep_their_line_endings(tmp_path):
    # Gold SQL is never edited. Text mode would turn CRLF into LF.
    _build_tree(tmp_path)
    lite = tmp_path / LITE_REL
    (lite / "evaluation_suite" / "gold" / "sql" / "local001.sql").write_bytes(
        b"SELECT 1\r\nFROM t;\r\n"
    )
    (lite / "resource" / "documents" / "doc.md").write_bytes(b"# a\r\n# b\r\n")
    q1, q2, _ = s2.load(tmp_path).questions
    assert q1.gold_sql == "SELECT 1\r\nFROM t;\r\n"
    assert q2.evidence == "# a\r\n# b\r\n"


def test_only_whole_local_ids_are_loaded(tmp_path):
    tasks = TASKS + [
        {
            "instance_id": "local1abc",
            "db": "Alpha",
            "question": "x",
            "external_knowledge": None,
        }
    ]
    _build_tree(tmp_path, tasks=tasks)
    assert len(s2.load(tmp_path).questions) == 3


@pytest.mark.slow
def test_real_data(real_root):
    ds = s2.load(real_root("spider2", LITE_REL / "spider2-lite.jsonl"))
    # 135 local tasks over 30 local databases (measured on the pinned snapshot)
    assert len(ds.questions) == 135
    assert len({q.db_id for q in ds.questions}) == 30
    assert len(ds.databases) == 30
    assert len({q.uid for q in ds.questions}) == 135
    assert all(p.exists() for p in ds.databases.values())
    # gold coverage: only 24 of the 135 local tasks ship gold SQL
    assert sum(q.gold_sql is None for q in ds.questions) == 111
    assert sum(q.evidence is not None for q in ds.questions) == 13
