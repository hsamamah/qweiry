"""Spider 1 (Yale Spider text-to-SQL benchmark), DEV split and its databases only.

Source: https://yale-lily.github.io/spider links one Google Drive file
(id 1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J, served as ``spider_data.zip``). Measured 2026-10-14:
the plain ``uc?export=download`` URL answers with an HTML "virus scan warning" page for this
196 MiB file; that page's own public "Download anyway" form is a GET with ``confirm=t`` to
drive.usercontent.google.com, which returns the zip. That is the only step scripted here. If Google
changes it, the download fails the checksum and the error tells the user the manual step.

Ids: dev.json ships NO question id. ``native_id`` is therefore the row index in dev.json
(0-based) and cannot detect a reordered file. ``evidence`` and ``difficulty`` are always None:
dev.json carries neither.

``gold_sql`` is ``query`` verbatim; it is never repaired.
"""

from __future__ import annotations

import json
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from qweiry.download import (
    ChecksumMismatch,
    MissingDatabase,
    is_macos_cruft,
    sha256_of,
)
from qweiry.models import Dataset, Question
from qweiry.paths import data_dir

BENCHMARK = "spider1"
DRIVE_ID = "1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J"
PROJECT_PAGE = "https://yale-lily.github.io/spider"
URL = f"https://drive.usercontent.google.com/download?id={DRIVE_ID}&export=download&confirm=t"
ZIP_NAME = "spider_data.zip"
ARCHIVE_ROOT = "spider_data"
# The publisher gives no checksum. These were computed from the real file on 2026-10-14.
SHA256 = "00636695dabed6b5f4b8328a16b13e069a2f16591d5efcce57660669c85b121b"
SIZE = 205_800_266
# Extracted from the archive: the dev files, plus database/<db_id>/ for each db_id in dev.json.
DEV_FILES = ("dev.json", "dev_gold.sql", "tables.json", "README.txt")


def _manual_help(zip_path: Path) -> str:
    return (
        f"Download {PROJECT_PAGE} -> Spider 1.0 Google Drive file manually, save it as {zip_path} "
        f"(expected {SIZE} bytes, sha256 {SHA256}), then re-run."
    )


def _verified(path: Path, sha256: str, size: int | None) -> bool:
    return (
        path.is_file()
        and (size is None or path.stat().st_size == size)
        and sha256_of(path) == sha256
    )


def _fetch(url: str, zip_path: Path, sha256: str, size: int | None) -> None:
    part = zip_path.with_name(zip_path.name + ".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
            shutil.copyfileobj(r, f)
    except (urllib.error.URLError, OSError) as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"Spider 1 download failed ({e}). {_manual_help(zip_path)}"
        ) from e
    if not _verified(part, sha256, size):
        got = sha256_of(part)
        part.unlink()
        raise ChecksumMismatch(
            f"Spider 1 download failed verification (sha256 {got}, expected {sha256}); "
            f"Google Drive may have changed its confirmation step. {_manual_help(zip_path)}"
        )
    part.replace(zip_path)


def _extract_dev(zip_path: Path, out: Path) -> None:
    """Extract dev files and dev databases from a verified archive into the new empty dir `out`."""
    prefix = ARCHIVE_ROOT + "/"
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not is_macos_cruft(n)]
        for n in names:
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts:
                raise RuntimeError(f"unsafe path in archive: {n!r}")
        z.extract(prefix + "dev.json", out)
        dbs = {
            r["db_id"]
            for r in json.loads((out / ARCHIVE_ROOT / "dev.json").read_text("utf-8"))
        }
        wanted = {prefix + f for f in DEV_FILES} | {
            prefix + "database/" + d + "/" for d in dbs
        }
        for n in names:
            if n.endswith("/"):
                continue
            if n in wanted or any(n.startswith(w) for w in wanted if w.endswith("/")):
                z.extract(n, out)


def _extracted_ok(tree: Path) -> bool:
    try:
        return all(p.is_file() for p in load(tree.parent).databases.values())
    except OSError, KeyError, ValueError, RuntimeError:
        return False


# --- public API ---------------------------------------------------------------------------------
def download(dest: Path | None = None) -> Path:
    """Fetch (verified) and extract Spider 1 dev; idempotent. Returns the benchmark root.

    The root holds ``spider_data.zip`` and ``spider_data/`` (dev files + dev databases only).
    """
    root = Path(dest) if dest is not None else data_dir() / BENCHMARK
    root.mkdir(parents=True, exist_ok=True)
    zip_path = root / ZIP_NAME
    tree = root / ARCHIVE_ROOT
    if tree.is_dir() and (tree / "dev.json").is_file() and _extracted_ok(tree):
        return root
    if not _verified(zip_path, SHA256, SIZE):
        _fetch(URL, zip_path, SHA256, SIZE)
    tmp = root / ".extract.partial"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    _extract_dev(zip_path, tmp)
    shutil.rmtree(tree, ignore_errors=True)
    (tmp / ARCHIVE_ROOT).replace(tree)
    shutil.rmtree(tmp, ignore_errors=True)
    return root


def load(root: Path | None = None) -> Dataset:
    """Read dev.json and locate the dev .sqlite files. No network.

    native_id is the 0-based row index in dev.json (no id ships); it cannot detect a reordered
    file. Raises if a uid repeats or a dev database has no .sqlite file.
    """
    root = Path(root) if root is not None else data_dir() / BENCHMARK
    tree = root / ARCHIVE_ROOT
    rows = json.loads((tree / "dev.json").read_text("utf-8"))
    questions: list[Question] = []
    seen: set[str] = set()
    for i, r in enumerate(rows):
        uid = f"{BENCHMARK}:{i}"
        if uid in seen:
            raise ValueError(f"duplicate uid {uid}")
        seen.add(uid)
        questions.append(
            Question(
                benchmark=BENCHMARK,
                uid=uid,
                native_id=i,
                db_id=r["db_id"],
                question=r["question"],
                gold_sql=r["query"],
            )
        )
    databases: dict[str, Path] = {}
    for db_id in sorted({q.db_id for q in questions}):
        p = tree / "database" / db_id / f"{db_id}.sqlite"
        if not p.is_file():
            raise MissingDatabase(f"no sqlite file for dev database {db_id!r}: {p}")
        databases[db_id] = p
    return Dataset(BENCHMARK, questions, databases)
