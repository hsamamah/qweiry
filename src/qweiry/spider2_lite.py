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
from pathlib import Path

from qweiry.benchmark import Benchmark
from qweiry.download import (
    ChecksumMismatch,
    drive_url,
    extract_all,
    sha256_of,
    stream,
    swap_in,
)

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


def _fetch_snapshot(dest: Path) -> None:
    stream(SNAPSHOT_URL, dest)


def _fetch_local_sqlite(dest: Path) -> None:
    """Public Google Drive file via urllib. `confirm=t` skips the virus-scan interstitial.

    If Drive serves an HTML page instead, the zip magic is missing and this raises rather than
    leaving an HTML file named .zip. Fallback: download by hand into the benchmark root under
    the same name; the pinned sha256 still applies.
    """
    stream(drive_url(LOCAL_SQLITE_DRIVE_ID), dest)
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
    # Extract beside `dest` and swap in, so a killed run never leaves a half-written tree
    # and an existing tree is replaced only once its successor is complete.
    partial = dest.with_name(dest.name + ".partial")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    extract_all(archive, partial)
    (partial / marker.name).write_text(f"{archive.name} {digest}\n")
    swap_in(partial, dest)


def _db_key(name: str) -> str:
    """Case-insensitive, with '-' and '_' folded (the matching rule the earlier profile used)."""
    return re.sub(r"[-_]", "", name.lower())


def _lite(root: Path) -> Path:
    return root / "snapshot" / f"Spider2-{SPIDER2_SHA}" / "spider2-lite"


class Spider2Lite(Benchmark):
    name = BENCHMARK
    # One directory for the whole Spider 2 family: the DBT variant's data sits beside the lite
    # databases, so the root is `spider2`, not `spider2_lite`.
    dirname = "spider2"

    def download(self, dest: Path | None = None) -> Path:
        """Fetch, verify and extract the Spider2 snapshot and local_sqlite.zip. Returns the root.

        `dest` is the benchmark root (default `<data_dir>/spider2`). Idempotent. Checksums are
        verified before extraction; a mismatch raises and nothing is extracted from that file.
        """
        root = self.root(dest)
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

    def _records(self, root: Path):
        """The 135 local tasks, keyed by `instance_id`; BigQuery and Snowflake rows are skipped."""
        with (_lite(root) / "spider2-lite.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                rec = json.loads(line)
                iid = str(rec["instance_id"])
                if _LOCAL_ID.fullmatch(iid):
                    yield iid, rec

    def _fields(self, native_id, raw, root):
        """Gold SQL and evidence come from files, read as bytes: text mode turns CRLF into LF
        and neither is ever edited. A task with no gold file gets `gold_sql=None`; a missing
        external-knowledge document raises."""
        lite = _lite(root)
        gold_path = lite / "evaluation_suite" / "gold" / "sql" / f"{native_id}.sql"
        gold = gold_path.read_bytes().decode("utf-8") if gold_path.is_file() else None

        ek = raw.get("external_knowledge")
        evidence = None
        if ek:
            doc_dir = lite / "resource" / "documents"
            doc = doc_dir / ek
            if not doc.is_file():
                raise FileNotFoundError(
                    f"{native_id}: external knowledge {ek} not in {doc_dir}"
                )
            evidence = doc.read_bytes().decode("utf-8")
        return {
            "db_id": raw["db"],
            "question": raw["question"],
            "gold_sql": gold,
            "evidence": evidence,
        }

    def _databases(self, root, questions):
        files = {p.stem: p for p in sorted((root / "spider2-localdb").glob("*.sqlite"))}
        folded = {_db_key(k): v for k, v in files.items()}
        found = {}
        for db in sorted({q.db_id for q in questions}):
            path = files.get(db) or folded.get(_db_key(db))
            if path is not None:
                found[db] = path
        return found


_spider2_lite = Spider2Lite()
download = _spider2_lite.download
load = _spider2_lite.load
