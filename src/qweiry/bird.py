"""BIRD dev: download and load. See docs/loaders.md for how it fits the `Benchmark` contract."""

import json
import shutil
import zipfile
from pathlib import Path

from qweiry import download as dl
from qweiry.benchmark import Benchmark

BENCHMARK = "bird"
DEV_ZIP_URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"
DEV_ZIP_BYTES = 346_207_293
# sha256 of dev.zip as fetched on 2026-09-30. BIRD publishes no
# checksum, so this pins the copy this project profiled, computed from the real
# file; a fresh machine verifies its download against it.
DEV_ZIP_SHA256 = "cdd6d19faeb45a23970b98d3ef6c40a87987c95459c2cf12076897a60cf5a630"

# dev.zip holds dev_20240627/{dev.json,...} beside a nested dev_databases.zip
# that unpacks to dev_databases/<db_id>/<db_id>.sqlite.
QUESTIONS_REL = Path("dev_20240627") / "dev.json"
DATABASES_REL = Path("dev_databases")


def _is_extracted(root: Path) -> bool:
    """True when dev.json parses and every db_id it names has its .sqlite file.

    Checking only that some database exists would accept a tree left behind by an
    extraction that was killed half way.
    """
    questions = root / QUESTIONS_REL
    if not questions.is_file():
        return False
    try:
        records = json.loads(questions.read_text(encoding="utf-8"))
        db_ids = {r["db_id"] for r in records}
    except OSError, ValueError, KeyError, TypeError:
        return False
    return all((root / DATABASES_REL / d / f"{d}.sqlite").is_file() for d in db_ids)


class Bird(Benchmark):
    name = BENCHMARK

    def download(self, dest: Path | None = None) -> Path:
        """Fetch, verify and extract BIRD dev. Idempotent; returns the benchmark root.

        The root is `dest` (default `<data_dir>/bird`). The archives are kept beside
        it, in the root's parent, as dev.zip and dev_databases.zip. The sha256 is
        checked before anything is extracted, and a mismatch raises. An existing
        extracted tree is reused as is and never deleted: a database file in it may
        be open elsewhere.
        """
        root = self.root(dest)
        if _is_extracted(root):
            return root

        archives = root.parent
        archives.mkdir(parents=True, exist_ok=True)
        zip_path = archives / "dev.zip"
        if not zip_path.exists():
            dl.fetch(DEV_ZIP_URL, zip_path)
        dl.verify_sha256(zip_path, DEV_ZIP_SHA256)

        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            nested = sorted(n for n in names if n.lower().endswith(".zip"))
            # The plain members sit beside the nested archive, so both are extracted.
            plain = [n for n in names if n not in nested and not dl.is_macos_cruft(n)]
            root.mkdir(parents=True, exist_ok=True)
            zf.extractall(root, members=plain)
            for name in nested:
                nested_path = archives / Path(name).name
                with zf.open(name) as src, nested_path.open("wb") as out:
                    shutil.copyfileobj(src, out, length=1 << 20)
                # Extract beside the target and rename, so a killed run never leaves a
                # half-written dev_databases/ that looks like a finished one.
                partial = root / ".dev_databases.partial"
                shutil.rmtree(partial, ignore_errors=True)
                dl.extract_all(nested_path, partial)
                dl.swap_in(partial / DATABASES_REL, root / DATABASES_REL)
                shutil.rmtree(partial, ignore_errors=True)
        return root

    def _records(self, root: Path):
        """BIRD's integer `question_id`; 0 is valid, so test it with `is None`.

        The ids equal the row index of dev.json, so they cannot detect a reordered file.
        """
        for record in json.loads((root / QUESTIONS_REL).read_text(encoding="utf-8")):
            native_id = record.get("question_id")
            if native_id is None:
                raise ValueError(f"BIRD record without question_id: {record!r}")
            yield native_id, record

    def _fields(self, native_id, raw, root):
        """The key `SQL` becomes `gold_sql` and is never modified. `evidence` is kept as
        shipped, so an empty string stays an empty string."""
        return {
            "db_id": raw["db_id"],
            "question": raw["question"],
            "gold_sql": raw.get("SQL"),
            "evidence": raw.get("evidence"),
            "difficulty": raw.get("difficulty"),
        }

    def _databases(self, root, questions):
        return {
            p.stem: p
            for p in sorted((root / DATABASES_REL).glob("*/*.sqlite"))
            if not dl.is_macos_cruft(str(p.relative_to(root)))
        }


_bird = Bird()
download = _bird.download
load = _bird.load
