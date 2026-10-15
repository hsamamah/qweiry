"""Spider 2.0-lite loader, local (SQLite) tasks only.

Facts below were measured on the pinned snapshot (tests/test_spider2_lite.py asserts them
against the real data when it is present):
- spider2-lite.jsonl has 547 tasks; 135 are local (instance_id `local<digits>`), the rest are
  BigQuery/Snowflake and are out of scope here.
- The 135 local tasks use 30 databases, each one `<db>.sqlite` in local_sqlite.zip.
- Gold SQL ships separately (evaluation_suite/gold/sql/<instance_id>.sql) and only for some
  tasks; the rest get `gold_sql=None`. Gold SQL is never modified.
- `external_knowledge` names a Markdown file under resource/documents/. It is resolved to the
  file's text (the snapshot ships it); tasks without one get `evidence=None`.

Schema reading is not this module's job: schema is read from the .sqlite files themselves, not
from the shipped descriptions, which lack keys. The loader never opens a .sqlite file at all.

Layout under the benchmark root (default `<data_dir>/spider2`):
    spider2-<sha7>.tar.gz, local_sqlite.zip     verified downloads
    snapshot/Spider2-<sha>/spider2-lite/...     extracted task set + gold + documents
    spider2-localdb/*.sqlite                    extracted databases
"""

from __future__ import annotations

import json
import re
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from qweiry.download import (
    ChecksumMismatch,
    MissingDatabase,
    is_macos_cruft,
    sha256_of,
)
from qweiry.models import Dataset, Question
from qweiry.paths import data_dir

BENCHMARK = "spider2_lite"

SPIDER2_SHA = "cafb867313aab4e674652054198f383cf4018943"  # main as of 2026-08-12
SNAPSHOT_URL = f"https://codeload.github.com/xlang-ai/Spider2/tar.gz/{SPIDER2_SHA}"
LOCAL_SQLITE_DRIVE_ID = "1coEVsCZq-Xvj9p2TnhBFoFTsY-UoYGmG"

# Spider2 publishes no checksums. Both hashes were computed from the real files on first fetch
# and re-verified against the files in data/spider2. GitHub generates commit
# tarballs on demand and does not promise byte-identical output, so a snapshot mismatch can mean
# a regenerated archive rather than different files.
EXPECTED_SNAPSHOT_SHA256 = (
    "9fd30bf85ab86c2464a539a7603aa0575e47cc5ccee4977ddb60ccb8e47d8183"
)
EXPECTED_LOCAL_SQLITE_SHA256 = (
    "d56acf7c9d89be4bdf1f4f1281f4a03d91735f1858f6d6d0cfe0f9d562e3a94f"
)

_LOCAL_ID = re.compile(r"local\d+")


def _fetch(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)


def _fetch_snapshot(dest: Path) -> None:
    _fetch(SNAPSHOT_URL, dest)


def _fetch_local_sqlite(dest: Path) -> None:
    """Public Google Drive file via urllib. `confirm=t` skips the virus-scan interstitial.

    If Drive serves an HTML page instead, the zip magic is missing and this raises rather than
    leaving an HTML file named .zip. Fallback: download by hand into the benchmark root under
    the same name; the pinned sha256 still applies.
    """
    url = (
        f"https://drive.usercontent.google.com/download?id={LOCAL_SQLITE_DRIVE_ID}"
        "&export=download&confirm=t"
    )
    _fetch(url, dest)
    with dest.open("rb") as fh:
        magic = fh.read(4)
    if magic != b"PK\x03\x04":
        raise RuntimeError(
            f"Drive returned something other than a zip (first bytes {magic!r}); "
            f"download it by hand into {dest.with_suffix('')}"
        )


def _ensure_verified(path: Path, expected: str, fetch) -> None:
    """Fetch `path` if absent, then require its sha256 to equal `expected`. Raises on mismatch."""
    if not path.exists():
        part = path.with_suffix(path.suffix + ".part")
        try:
            fetch(part)
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        digest = sha256_of(part)
        if digest != expected:
            part.unlink()
            raise ChecksumMismatch(f"{path.name}: sha256 {digest} != pinned {expected}")
        part.replace(path)
        return
    digest = sha256_of(path)
    if digest != expected:
        raise ChecksumMismatch(
            f"{path}: sha256 {digest} != pinned {expected}; delete the file to refetch"
        )


def _extract_once(archive: Path, dest: Path, digest: str, fetch_if_missing) -> None:
    """Verify then extract `archive` into `dest`, unless a marker for this digest exists.

    The marker is written after extraction and keyed to the pinned sha256, so a changed pin
    re-extracts from scratch and an unchanged one is reused (verification happened when the
    marker was written). macOS cruft is skipped.
    """
    marker = dest / f".extracted-{digest[:16]}"
    if marker.exists():
        return
    _ensure_verified(archive, digest, fetch_if_missing)
    # Extract beside `dest` and rename, so a killed run never leaves a half-written tree
    # and an existing tree is replaced only once its successor is complete.
    partial = dest.with_name(dest.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    if archive.name.endswith(".tar.gz"):
        with tarfile.open(archive) as tf:
            members = [m for m in tf.getmembers() if not is_macos_cruft(m.name)]
            tf.extractall(partial, members=members, filter="data")
    else:
        with zipfile.ZipFile(archive) as zf:
            keep = [n for n in zf.namelist() if not is_macos_cruft(n)]
            zf.extractall(partial, members=keep)
    (partial / marker.name).write_text(f"{archive.name} {digest}\n")
    shutil.rmtree(dest, ignore_errors=True)
    partial.replace(dest)


# --- public interface -------------------------------------------------------------------------
def _default_root() -> Path:
    return data_dir() / "spider2"


def download(dest: Path | None = None) -> Path:
    """Fetch, verify and extract the Spider2 snapshot and local_sqlite.zip. Returns the root.

    `dest` is the benchmark root (default `<data_dir>/spider2`). Idempotent. Checksums are
    verified before extraction; a mismatch raises and nothing is extracted from that file.
    """
    root = dest if dest is not None else _default_root()
    root.mkdir(parents=True, exist_ok=True)
    _extract_once(
        root / f"spider2-{SPIDER2_SHA[:7]}.tar.gz",
        root / "snapshot",
        EXPECTED_SNAPSHOT_SHA256,
        _fetch_snapshot,
    )
    _extract_once(
        root / "local_sqlite.zip",
        root / "spider2-localdb",
        EXPECTED_LOCAL_SQLITE_SHA256,
        _fetch_local_sqlite,
    )
    return root


def _db_key(name: str) -> str:
    """Case-insensitive, with '-' and '_' folded (the matching rule the earlier profile used)."""
    return re.sub(r"[-_]", "", name.lower())


def load(root: Path | None = None) -> Dataset:
    """Load the 135 local Spider 2.0-lite tasks. No network; reads what download() left.

    Raises if two tasks share an instance_id, if a task's database has no .sqlite file, or if a
    referenced external-knowledge document is missing from the snapshot.
    """
    root = root if root is not None else _default_root()
    lite = root / "snapshot" / f"Spider2-{SPIDER2_SHA}" / "spider2-lite"
    dbdir = root / "spider2-localdb"
    gold_dir = lite / "evaluation_suite" / "gold" / "sql"
    doc_dir = lite / "resource" / "documents"

    files = {p.stem: p for p in sorted(dbdir.glob("*.sqlite"))}
    folded = {_db_key(k): v for k, v in files.items()}

    questions: list[Question] = []
    databases: dict[str, Path] = {}
    missing_db: dict[str, list[str]] = {}
    seen: set[str] = set()
    with (lite / "spider2-lite.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            rec = json.loads(line)
            iid = str(rec["instance_id"])
            if not _LOCAL_ID.fullmatch(iid):
                continue
            uid = f"{BENCHMARK}:{iid}"
            if uid in seen:
                raise ValueError(f"duplicate uid {uid}")
            seen.add(uid)

            db = rec["db"]
            path = files.get(db) or folded.get(_db_key(db))
            if path is None:
                missing_db.setdefault(db, []).append(iid)
            else:
                databases[db] = path

            gold_path = gold_dir / f"{iid}.sql"
            # Bytes, not read_text: text mode turns CRLF into LF and gold SQL is never edited.
            gold = (
                gold_path.read_bytes().decode("utf-8") if gold_path.is_file() else None
            )

            ek = rec.get("external_knowledge")
            evidence = None
            if ek:
                doc = doc_dir / ek
                if not doc.is_file():
                    raise FileNotFoundError(
                        f"{iid}: external knowledge {ek} not in {doc_dir}"
                    )
                evidence = doc.read_bytes().decode("utf-8")

            questions.append(
                Question(
                    benchmark=BENCHMARK,
                    uid=uid,
                    native_id=iid,
                    db_id=db,
                    question=rec["question"],
                    gold_sql=gold,
                    evidence=evidence,
                    difficulty=None,
                )
            )
    if missing_db:
        raise MissingDatabase(f"no .sqlite file in {dbdir} for databases: {missing_db}")
    return Dataset(BENCHMARK, questions, databases)
