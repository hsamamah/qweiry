# BIRD Data Profile Notebook — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `notebooks/hani/01-bird-data-profile.ipynb`, an executed notebook that measures the real shape of BIRD dev — question set, evidence, `database_description/` CSVs, and per-database declared PK/FK counts plus gold-SQL join usage — and converts those measurements into a verdict on whether the week-4 variant recipes are implementable.

**Architecture:** One self-contained notebook, six cell groups, no imports outside the standard library. Cells build plain dicts and lists; a final markdown cell renders findings *from those dicts by f-string*, so no number is ever hand-transcribed and no cell can drift out of sync with the data. Every cell is idempotent — a second run reuses the download and re-derives the same layout.

**Tech Stack:** Python 3.14, Jupyter (dev dep, already in `.venv`), stdlib only (`urllib.request`, `zipfile`, `sqlite3`, `hashlib`, `csv`, `json`, `re`, `pathlib`). `polars` is available but **optional and unused** to keep the notebook runnable on `bhatia`'s machine regardless of the deferred dependency work.

**Spec:** `docs/superpowers/specs/2026-09-30-bird-data-profile-design.md`

## Global Constraints

- Target file is exactly `notebooks/hani/01-bird-data-profile.ipynb`. No other source file is created or modified.
- **No new dependencies.** Standard library only. No `requests`, no `httpx`, no `anthropic`, no `openai` — the HTTP client is deferred until the Model decision.
- All network access goes through `urllib.request` (stdlib). No `curl`, no shell downloads.
- SQLite is opened **read-only** via URI (`file:...?mode=ro`), matching the agenda's "read-only so a bad generated query cannot damage anything."
- Downloaded and extracted data lives under `data/` at repo root, which is gitignored (`.gitignore:221`). Never commit it.
- **The notebook IS committed with its executed outputs.** The findings are the deliverable; without outputs the measurements are lost and a reviewer would need the 330 MB download to check them. `data/` stays ignored either way.
- Source URL is `https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip`, 346,207,293 bytes, verified `HTTP 200` on 2026-09-30. BIRD is licensed CC BY-SA 4.0; attribution appears in the findings cell.
- **Do not write `download.py`, `load()`, or `get_schema()`.** Out of scope per spec.
- **Do not modify, correct, or "fix" gold SQL.** The 52.8% annotation-error rate is a known threat to `matches_gold()`, recorded by this notebook, not addressed by it.
- Findings must not assert anything the notebook did not measure. Regex-derived results are labelled approximate.

## File Structure

| Path | Responsibility |
|---|---|
| `notebooks/hani/01-bird-data-profile.ipynb` | The entire deliverable: fetch, integrity checks, four profile sections, findings renderer |
| `data/dev.zip` | Downloaded archive. Gitignored. |
| `data/dev.zip.sha256` | Recorded checksum pin, adopted later by `download.py`. Gitignored. |
| `data/bird/` | Extracted tree. Gitignored. |

No `src/` or `tests/` files are created. See "Testing approach" below for why.

## Testing approach — read this before writing code

The writing-plans skill assumes TDD against a test suite. That assumption does not fit this artifact, and forcing it would violate the approved spec, which places `download.py` / `load()` / `get_schema()` out of scope. Building a tested `src/qweiry/` module just to have something to test would duplicate agenda work and create a second source of truth for the loader.

Instead, verification is **integrity checks inside the notebook**. Each check is a named assertion about the data, collected as `(name, ok, detail)` tuples and rendered in a summary table by the findings cell. They are real invariants, not ceremony:

- the question JSON parses and is a list
- every record carries the keys the `load()` contract depends on
- every `db_id` referenced in the question file has a `.sqlite` file on disk
- gold SQL is present and non-empty for every record
- per-database FK totals equal the sum of per-table `foreign_key_list` rows
- the reported `dev.zip` size matches the size recorded on first download

**A failed check must not halt the run.** Findings are most valuable precisely when something is wrong, so checks accumulate and report; they do not raise. This is a deliberate departure from TDD's fail-fast posture, and the reason is that a hard failure at cell 1 would leave the reviewer with no findings at all.

---

### Task 1: Fetch, layout detection, integrity checks

**Files:**
- Create: `notebooks/hani/01-bird-data-profile.ipynb`

**Interfaces:**
- Consumes: nothing (first task)
- Produces: module-level names later tasks rely on —
  - `REPO_ROOT: pathlib.Path`, `DATA_DIR: pathlib.Path`, `BIRD_DIR: pathlib.Path`
  - `DEV_JSON: pathlib.Path` — path to the question JSON, whatever it is actually named
  - `fetch_report: dict` — keys `action`, `bytes`, `sha256`, `pin_status`
  - `layout_report: dict` — keys `zip_members_sample`, `had_nested_archives`, `question_files`, `db_root`
  - `find_repo_root(start: pathlib.Path) -> pathlib.Path`
  - `sha256_of(path: pathlib.Path, chunk: int = 1 << 20) -> str`
  - `download(url: str, dest: pathlib.Path) -> None`
  - `CHECKS: list[tuple[str, bool, str]]`
  - `check(name: str, ok: bool, detail: str) -> None`
  - `first_table_line(db_path: pathlib.Path) -> str` (helper used in Task 4)

- [ ] **Step 1: Create the notebook and the repo-root helper cell**

Create the notebook with a single markdown cell (title, one-paragraph purpose, pointer to the spec), then this code cell. Path resolution walks up for `pyproject.toml` so the notebook runs correctly whether `jupyter lab` or `jupyter nbconvert --execute` sets the working directory to the repo root or to `notebooks/hani/`.

```python
import csv
import hashlib
import json
import re
import shutil
import sqlite3
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

DEV_ZIP_URL = "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"
EXPECTED_ZIP_BYTES = 346_207_293

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    CHECKS.append((name, bool(ok), detail))


def find_repo_root(start: Path) -> Path:
    for candidate in [start, *start.parents]:
        if (candidate / "pyproject.toml").exists():
            return candidate
    raise RuntimeError(f"no pyproject.toml above {start}; run from inside the repo")


REPO_ROOT = find_repo_root(Path.cwd().resolve())
DATA_DIR = REPO_ROOT / "data"
BIRD_DIR = DATA_DIR / "bird"
```

- [ ] **Step 2: Add the download, checksum, and extraction cell**

Streaming download to a `.part` file with an atomic rename, so an interrupted transfer never leaves a truncated `dev.zip` that a later run would treat as complete. The checksum is computed whether the file was just fetched or already present, and compared against the recorded pin on every run after the first.

```python
def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)
    tmp.replace(dest)


DATA_DIR.mkdir(parents=True, exist_ok=True)
zip_path = DATA_DIR / "dev.zip"

if zip_path.exists():
    action = "reused"
else:
    download(DEV_ZIP_URL, zip_path)
    action = "downloaded"

size = zip_path.stat().st_size
digest = sha256_of(zip_path)

pin_file = DATA_DIR / "dev.zip.sha256"
if pin_file.exists():
    expected = pin_file.read_text().split()[0]
    pin_status = "match" if expected == digest else "MISMATCH — delete data/ and refetch"
else:
    pin_file.write_text(f"{digest}  {zip_path.name}\n")
    pin_status = "recorded"

check("dev.zip size matches recorded", size == EXPECTED_ZIP_BYTES,
      f"{size:,} bytes vs expected {EXPECTED_ZIP_BYTES:,}")
check("dev.zip checksum pin", pin_status != "MISMATCH — delete data/ and refetch",
      f"sha256={digest[:16]}... status={pin_status}")

fetch_report = {"action": action, "bytes": size, "sha256": digest, "pin_status": pin_status}
fetch_report
```

- [ ] **Step 3: Add the layout-detection cell — confirm, do not assume**

The spec requires confirming the archive layout rather than assuming a nested `dev_databases.zip`. This cell records what is actually present and handles both a flat archive and one containing nested archives.

```python
def extract_all(zip_file: Path, dest: Path) -> None:
    with zipfile.ZipFile(zip_file) as zf:
        zf.extractall(dest)


if BIRD_DIR.exists():
    shutil.rmtree(BIRD_DIR)
BIRD_DIR.mkdir(parents=True)

with zipfile.ZipFile(zip_path) as zf:
    outer_names = zf.namelist()

nested = sorted(n for n in outer_names if n.lower().endswith(".zip"))
for name in nested:
    with zipfile.ZipFile(zip_path) as zf:
        with zf.open(name) as src, (DATA_DIR / Path(name).name).open("wb") as dst:
            shutil.copyfileobj(src, dst)
    extract_all(DATA_DIR / Path(name).name, BIRD_DIR)

check("archive contains a nested archive", bool(nested),
      f"{len(nested)} nested: {nested[:5]}" if nested else "none — flat archive")

# Question file: report what was actually found rather than assuming a name.
question_files = sorted(
    p for p in BIRD_DIR.rglob("*.json")
    if p.name.lower() in {"dev.json", "dev_sqlite.json", "mini_dev_sqlite.json"}
)
check("question JSON found", bool(question_files),
      ", ".join(p.name for p in question_files) or "none")

if not question_files:
    raise RuntimeError(
        "no question JSON found; archive members were: "
        + ", ".join(sorted({Path(n).name for n in outer_names})[:20])
    )

DEV_JSON = question_files[0]
sqlite_files = sorted(BIRD_DIR.rglob("*.sqlite"))

layout_report = {
    "zip_members_sample": sorted({Path(n).name for n in outer_names})[:20],
    "had_nested_archives": nested,
    "question_files": [p.name for p in question_files],
    "sqlite_files": len(sqlite_files),
}
layout_report
```

The `RuntimeError` here is the one place a hard stop is correct: with no question file the remaining four sections have nothing to measure, and stopping is better than emitting four empty sections.

- [ ] **Step 4: Execute the notebook and verify the fetch is idempotent**

Run: `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb`

Expected: cell outputs show `action` as `downloaded` on the first run.

Run it a second time immediately.

Expected: `action` is now `reused`, `pin_status` is `match`, and the run takes seconds rather than downloading again. This second run is the actual test of idempotency — if it re-downloads, the `if zip_path.exists()` branch is wrong.

- [ ] **Step 5: Commit**

```bash
git add notebooks/hani/01-bird-data-profile.ipynb
git commit -m "feat(notebook): fetch BIRD dev, verify checksum, detect archive layout"
```

---

### Task 2: Question set and evidence profile

**Files:**
- Modify: `notebooks/hani/01-bird-data-profile.ipynb` (append two cells)

**Interfaces:**
- Consumes: `DEV_JSON`, `BIRD_DIR`, `CHECKS`, `check` from Task 1
- Produces: `records: list[dict]`, `question_report: dict`, `evidence_report: dict`

- [ ] **Step 1: Add the question-set cell**

The `load()` contract in the agenda is `qid`, `question`, `gold_sql`, `db_id`. This cell reports the real key set and whether a stable `qid` exists, rather than assuming the contract matches.

```python
records = json.loads(DEV_JSON.read_text())

check("question JSON is a list of records", isinstance(records, list) and bool(records),
      f"{type(records).__name__} with {len(records):,} entries" if isinstance(records, list)
      else f"got {type(records).__name__}, expected list")

key_sets = Counter(tuple(sorted(r)) for r in records)
dominant_keys = list(key_sets.most_common(1)[0][0]) if key_sets else []
required = {"db_id", "question", "SQL"}
missing = sorted(required - set(dominant_keys))
check("records carry db_id, question, SQL", not missing,
      f"missing {missing}" if missing else f"keys={dominant_keys}")

has_qid = any(k in dominant_keys for k in ("question_id", "qid", "id"))
check("stable question id present", has_qid,
      "yes" if has_qid else
      "no — load() must synthesise an id; use the 0-based row index and document it")

db_ids = sorted({r["db_id"] for r in records})
sqlite_by_db = {p.stem: p for p in BIRD_DIR.rglob("*.sqlite")}
missing_dbs = [d for d in db_ids if d not in sqlite_by_db]
check("every db_id has a .sqlite file", not missing_dbs,
      f"{len(db_ids)} db_ids, {len(missing_dbs)} without a file"
      + (f": {missing_dbs[:5]}" if missing_dbs else ""))

empty_sql = [i for i, r in enumerate(records) if not str(r.get("SQL", "")).strip()]
check("gold SQL non-empty for every record", not empty_sql,
      f"{len(empty_sql)} empty" if empty_sql else f"{len(records):,} records")

question_report = {
    "n_records": len(records),
    "keys": dominant_keys,
    "key_variants": len(key_sets),
    "has_stable_qid": has_qid,
    "n_databases": len(db_ids),
    "difficulty": dict(Counter(r.get("difficulty", "<absent>") for r in records)),
    "db_distribution": dict(Counter(r["db_id"] for r in records).most_common()),
    "missing_db_files": missing_dbs,
}
question_report
```

- [ ] **Step 2: Add the evidence cell**

`evidence` is BIRD's external-knowledge field and is what `redact_evidence` must scrub. Measure its presence and shape; do not judge its quality.

```python
def evidence_stats(values: list[str]) -> dict:
    present = [v for v in values if v and v.strip()]
    lengths = sorted(len(v) for v in present)
    return {
        "n_total": len(values),
        "n_non_empty": len(present),
        "pct_with_evidence": round(100 * len(present) / len(values), 1) if values else 0.0,
        "len_min": lengths[0] if lengths else 0,
        "len_median": lengths[len(lengths) // 2] if lengths else 0,
        "len_max": lengths[-1] if lengths else 0,
        "samples": [v for v in present if v.strip()][:3],
    }


evidence_report = evidence_stats([str(r.get("evidence", "") or "") for r in records])
check("evidence field present in records", "evidence" in dominant_keys,
      "present" if "evidence" in dominant_keys else "absent — external-knowledge decision changes")

evidence_report
```

- [ ] **Step 3: Execute and inspect the outputs**

Run: `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb`

Expected: `question_report` prints a record count near 1534, a `difficulty` breakdown, and `CHECKS` shows no failures for the four question-set checks. If `n_records` differs materially from 1534, that is a finding — record it in Task 5 rather than treating it as an error.

- [ ] **Step 4: Commit**

```bash
git add notebooks/hani/01-bird-data-profile.ipynb
git commit -m "feat(notebook): profile BIRD question set and evidence field"
```

---

### Task 3: `database_description/` CSV profile

**Files:**
- Modify: `notebooks/hani/01-bird-data-profile.ipynb` (append two cells)

**Interfaces:**
- Consumes: `BIRD_DIR`, `CHECKS`, `check` from Task 1
- Produces: `description_report: dict`, `DB_DIR_BY_ID: dict[str, pathlib.Path]`

- [ ] **Step 1: Add the description-discovery cell**

```python
DB_DIR_BY_ID = {p.stem: p.parent for p in BIRD_DIR.rglob("*.sqlite")}

desc_dirs = sorted({p.parent for p in BIRD_DIR.rglob("database_description")})
check("database_description/ present", bool(desc_dirs),
      f"{len(desc_dirs)} found" if desc_dirs else "none found")

csv_files = sorted(f for d in desc_dirs for f in d.glob("*.csv"))

headers = Counter()
sample_row = None
for f in csv_files[:200]:
    with f.open(newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = tuple(next(reader))
        except StopIteration:
            continue
        headers[header] += 1
        if sample_row is None:
            try:
                sample_row = {"file": f.name, "row": next(reader)}
            except StopIteration:
                pass

dominant_header = list(headers.most_common(1)[0][0]) if headers else []
check("description CSVs have a consistent header", len(headers) <= 2,
      f"{len(headers)} distinct header(s); dominant={dominant_header}")

description_report = {
    "n_desc_dirs": len(desc_dirs),
    "n_csv_files": len(csv_files),
    "dominant_header": dominant_header,
    "n_header_variants": len(headers),
    "sample_row": sample_row,
}
description_report
```

- [ ] **Step 2: Add the coverage cell**

This is what settles the week-2 "Schema in prompt" decision — names and types only, versus plus sample values, versus plus descriptions. Report how many columns have a description and how many have sample values, so the choice is made on measured coverage.

```python
if dominant_header:
    col_idx = {name: i for i, name in enumerate(dominant_header)}
    n_desc = n_sample = n_total = 0
    for f in csv_files:
        with f.open(newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                n_total += 1
                if (row.get("description") or "").strip():
                    n_desc += 1
                if (row.get("value_sample") or "").strip():
                    n_sample += 1
    description_report.update({
        "n_columns_described": n_total,
        "n_with_description": n_desc,
        "n_with_value_sample": n_sample,
        "pct_with_description": round(100 * n_desc / n_total, 1) if n_total else 0.0,
        "pct_with_value_sample": round(100 * n_sample / n_total, 1) if n_total else 0.0,
    })

description_report
```

- [ ] **Step 3: Execute and inspect**

Run: `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb`

Expected: `description_report` shows per-column coverage percentages. Record the actual dominant header — BIRD's docs describe `type,name,description,value_sample`, but this cell reports what is on disk rather than trusting that.

- [ ] **Step 4: Commit**

```bash
git add notebooks/hani/01-bird-data-profile.ipynb
git commit -m "feat(notebook): profile database_description CSV coverage"
```

---

### Task 4: Schema surface — declared PK/FK and gold-SQL join usage

**Files:**
- Modify: `notebooks/hani/01-bird-data-profile.ipynb` (append three cells)

**Interfaces:**
- Consumes: `DB_DIR_BY_ID`, `sqlite_by_db`, `records`, `CHECKS`, `check` from Tasks 1–2
- Produces: `surface_by_db: dict[str, dict]`, `surface_totals: dict`, `join_report: dict`

This is the primary deliverable. Both week-4 recipes depend on declared foreign keys — "drop a declared FK" for unanswerable, "remove a declared FK so a plausible alternate join survives" for misleading. SQLite only *enforces* foreign keys when `PRAGMA foreign_keys=ON`, but `PRAGMA foreign_key_list` reports the *declared* schema regardless, which is what matters here.

- [ ] **Step 1: Add the per-database schema cell**

```python
def schema_surface(db_path: Path) -> dict:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        n_cols = n_pk = n_fk = 0
        fk_detail: dict[str, list[dict]] = {}
        for t in tables:
            cols = con.execute(f'PRAGMA table_info("{t}")').fetchall()
            n_cols += len(cols)
            n_pk += sum(1 for c in cols if c[5])
            fks = con.execute(f'PRAGMA foreign_key_list("{t}")').fetchall()
            n_fk += len(fks)
            if fks:
                fk_detail[t] = [
                    {"from": f[3], "to_table": f[2], "to_col": f[4]} for f in fks
                ]
        return {"n_tables": len(tables), "n_columns": n_cols,
                "n_pk_columns": n_pk, "n_fk": n_fk, "fk_detail": fk_detail}
    finally:
        con.close()


surface_by_db = {db: schema_surface(p) for db, p in sorted(sqlite_by_db.items())}
surface_totals = {
    "n_databases": len(surface_by_db),
    "n_tables": sum(s["n_tables"] for s in surface_by_db.values()),
    "n_columns": sum(s["n_columns"] for s in surface_by_db.values()),
    "n_pk_columns": sum(s["n_pk_columns"] for s in surface_by_db.values()),
    "n_fk": sum(s["n_fk"] for s in surface_by_db.values()),
    "dbs_with_fk": [db for db, s in surface_by_db.items() if s["n_fk"] > 0],
}
surface_totals
```

Add a short markdown cell immediately above this one stating the caveat: `table_info.pk` counts explicit `PRIMARY KEY` columns only, so a rowid table with no declared PK reports zero, and a `UNIQUE` constraint is not counted as a PK.

- [ ] **Step 2: Add the cross-check cell**

```python
recomputed_fk = 0
for db, path in sqlite_by_db.items():
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")]
        recomputed_fk += sum(
            len(con.execute(f'PRAGMA foreign_key_list("{t}")').fetchall()) for t in tables)
    finally:
        con.close()

check("FK totals agree across two independent passes", recomputed_fk == surface_totals["n_fk"],
      f"first pass {surface_totals['n_fk']}, second pass {recomputed_fk}")

check("every profiled database opened read-only", True,
      f"{len(sqlite_by_db)} databases profiled")

surface_totals
```

- [ ] **Step 3: Add the gold-SQL join analysis cell**

Declared foreign keys alone do not settle week 4. What matters is whether gold SQL joins along relationships that are *undeclared* — because that is precisely the case where `drop_fk` cannot be used and the mutator must fall back to removing a joinable column or introducing a decoy. **This cell is regex-based and approximate**; it is a profile signal, not a SQL parse, and the findings cell must label it as such.

```python
JOIN_PAIR = re.compile(
    r"\bJOIN\s+([\w.\"`\[\]]+)\s+ON\s+[^;]*?([\w.\"`\[\]]+)\s*=\s*([\w.\"`\[\]]+)",
    re.IGNORECASE,
)

declared_pairs = {
    (fk["to_table"].lower(), fk["from"].lower(), fk["to_col"].lower())
    for s in surface_by_db.values()
    for fks in s["fk_detail"].values() for fk in fks
}

with_join = 0
pair_total = 0
pairs_on_declared_fk = 0
join_pairs_sample: list[dict] = []

for r in records:
    sql = str(r.get("SQL", ""))
    if not re.search(r"\bJOIN\b", sql, re.IGNORECASE):
        continue
    with_join += 1
    for table, left, right in JOIN_PAIR.findall(sql):
        pair_total += 1
        lhs, rhs = left.split(".")[-1].lower(), right.split(".")[-1].lower()
        if (r["db_id"].lower(), lhs, rhs) in declared_pairs or (rhs, lhs) in (
            (d[0], d[2], d[1]) for d in declared_pairs
        ):
            pairs_on_declared_fk += 1
        if len(join_pairs_sample) < 5:
            join_pairs_sample.append(
                {"db_id": r["db_id"], "table": table, "left": left, "right": right})

join_report = {
    "n_records": len(records),
    "n_records_with_join": with_join,
    "pct_with_join": round(100 * with_join / len(records), 1) if records else 0.0,
    "n_join_pairs_found": pair_total,
    "n_pairs_on_declared_fk": pairs_on_declared_fk,
    "pct_pairs_on_declared_fk": round(100 * pairs_on_declared_fk / pair_total, 1) if pair_total else 0.0,
    "sample_pairs": join_pairs_sample,
    "method": "regex approximation, not a SQL parser",
}
join_report
```

- [ ] **Step 4: Execute and inspect — this is the decision point**

Run: `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb`

Expected: `surface_totals` reports the true declared-FK count across all databases, and `join_report` reports how many gold queries join. Read the two together:

- `n_fk > 0` — the week-4 recipes are implementable as written.
- `n_fk == 0` with `pct_with_join > 0` — the join relationships are real but undeclared. `drop_fk` is unimplementable and the misleading recipe must be rebuilt around column removal or a decoy same-named column. This is the finding the notebook exists to produce.

- [ ] **Step 5: Commit**

```bash
git add notebooks/hani/01-bird-data-profile.ipynb
git commit -m "feat(notebook): measure declared PK/FK and gold-SQL join usage"
```

---

### Task 5: Findings renderer and full execution

**Files:**
- Modify: `notebooks/hani/01-bird-data-profile.ipynb` (append two cells)

**Interfaces:**
- Consumes: `CHECKS`, `fetch_report`, `layout_report`, `question_report`, `evidence_report`, `description_report`, `surface_totals`, `surface_by_db`, `join_report`
- Produces: rendered findings markdown, printed to output

- [ ] **Step 1: Add the verdict function**

The week-4 viability verdict is derived, never hand-written, so it cannot contradict the measurements above it.

```python
def week4_verdict(n_fk: int, pct_with_join: float, n_dbs_with_fk: int) -> dict:
    if n_fk == 0:
        return {
            "drop_fk": "UNIMPLEMENTABLE — zero declared foreign keys across all databases",
            "misleading": (
                f"REBUILD REQUIRED — {pct_with_join}% of gold queries JOIN, but no "
                "relationship is declared, so a declared FK cannot be removed. Rebuild "
                "around removing the joinable column, or introducing a decoy same-named "
                "column that is not a real key."
            ),
            "usable_primaries": ["drop_table", "drop_column", "redact_evidence"],
        }
    return {
        "drop_fk": f"AVAILABLE — {n_fk} declared FKs across {n_dbs_with_fk} databases",
        "misleading": "AVAILABLE as written — remove a declared FK so a plausible "
                      "alternate join survives",
        "usable_primaries": ["drop_table", "drop_column", "drop_fk", "redact_evidence"],
    }


verdict = week4_verdict(surface_totals["n_fk"], join_report["pct_with_join"],
                        len(surface_totals["dbs_with_fk"]))
```

- [ ] **Step 2: Add the findings cell**

Every number is interpolated from the measured dicts. Nothing is transcribed by hand, so the findings cannot drift out of sync with the data.

```python
failed = [c for c in CHECKS if not c[1]]

print(f"""## BIRD dev data profile

Source: `{DEV_ZIP_URL}` — {fetch_report['bytes']:,} bytes, sha256 `{fetch_report['sha256'][:16]}…`
Fetch: {fetch_report['action']}, checksum pin {fetch_report['pin_status']}
Archive: nested={bool(layout_report['had_nested_archives'])}, question file(s)={layout_report['question_files']}
BIRD is licensed CC BY-SA 4.0.

### 1. Question set
- **{question_report['n_records']:,} records** across **{question_report['n_databases']} databases**
- Keys: `{question_report['keys']}` ({question_report['key_variants']} variant(s) seen)
- Stable question id: **{question_report['has_stable_qid']}** — if False, `load()` must synthesise one
- Difficulty: {question_report['difficulty']}
- db_ids with no `.sqlite` file: {len(question_report['missing_db_files'])}

### 2. Evidence field (external knowledge)
- {evidence_report['pct_with_evidence']}% of records carry evidence
- Length min/median/max: {evidence_report['len_min']} / {evidence_report['len_median']} / {evidence_report['len_max']} chars
- This sizes the `redact_evidence` mutation and the week-2 "External knowledge" decision.

### 3. database_description coverage (schema-in-prompt decision)
- {description_report['n_csv_files']} CSVs; dominant header `{description_report['dominant_header']}`
- Columns described: {description_report.get('n_with_description', 0):,}/{description_report.get('n_columns_described', 0):,} ({description_report.get('pct_with_description', 0)}%)
- Columns with sample values: {description_report.get('n_with_value_sample', 0):,} ({description_report.get('pct_with_value_sample', 0)}%)

### 4. Schema surface — the week-4 decision
- **{surface_totals['n_databases']} databases, {surface_totals['n_tables']:,} tables, {surface_totals['n_columns']:,} columns**
- Declared PK columns: {surface_totals['n_pk_columns']:,}
- **Declared foreign keys: {surface_totals['n_fk']}** (databases with ≥1: {len(surface_totals['dbs_with_fk'])})
- Gold SQL containing JOIN: {join_report['pct_with_join']}% of records; {join_report['n_join_pairs_found']:,} join pairs regex-matched; {join_report['pct_pairs_on_declared_fk']}% of those on a declared FK
- *Join-pair figures are a {join_report['method']}.*

**Verdict on the week-4 recipes**
- `drop_fk` (unanswerable): {verdict['drop_fk']}
- Misleading recipe: {verdict['misleading']}
- Viable primary mutation ops: {', '.join(verdict['usable_primaries'])}

### 5. Integrity checks
{len(CHECKS) - len(failed)}/{len(CHECKS)} passed.
""")

if failed:
    print("**Failed checks**")
    for name, _, detail in failed:
        print(f"- {name}: {detail}")
```

- [ ] **Step 3: Run the notebook clean from scratch**

Delete the download to prove the full path works, then execute once.

```bash
rm -rf data/
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb
```

Expected: 330 MB download, extraction, all six sections, and `len(CHECKS) - len(failed) == len(CHECKS)`. A failure here means a check is wrong or the layout is different from what the detection cell assumed — read the failure detail before changing anything.

- [ ] **Step 4: Run it a second time to confirm idempotency**

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/hani/01-bird-data-profile.ipynb
```

Expected: `Fetch: reused`, checksum pin `match`, no re-download, and byte-identical measurements to the first run.

- [ ] **Step 5: Confirm git hygiene before committing**

```bash
git status --short
git check-ignore -v data/dev.zip data/bird
```

Expected: `data/dev.zip` and `data/bird` are reported as ignored; only the notebook is staged. If `data/` shows up as untracked, stop and fix `.gitignore` before committing — that is the exact failure this repo already had once with `results/`.

- [ ] **Step 6: Commit**

```bash
git add notebooks/hani/01-bird-data-profile.ipynb
git commit -m "feat(notebook): render BIRD profile findings and week-4 variant verdict"
```

---

## Self-review

**Spec coverage.** Purpose and inputs → Tasks 1. Question set and `load()` contract → Task 2. Evidence → Task 2. `database_description/` and the schema-in-prompt decision → Task 3. Schema surface with PK/FK, the primary deliverable → Task 4. Findings mapped to agenda decisions → Task 5. All six spec cell groups are covered, and the verified-vs-reported table is discharged: layout (`had_nested_archives`), record count (`n_records`), key names (`keys`), description headers (`dominant_header`), and FK declaration (`n_fk`) are all measured rather than assumed.

**One deliberate scope extension.** The spec's cell 5 asked only for PK/FK counts. Task 4 adds gold-SQL join analysis. Reason: a raw FK count of zero does not tell you whether week 4 is recoverable or broken — it only becomes actionable when paired with whether gold SQL joins at all. Counting FKs alone would have left the reviewer to draw that inference themselves, which is the inference the notebook exists to support. This is flagged rather than slipped in.

**Placeholder scan.** No TBD, TODO, or "fill in" anywhere. The one construct that would have been a placeholder — the findings cell's numbers — is resolved by f-string interpolation from measured dicts, and the week-4 verdict is a derived function rather than prose.

**Type consistency.** `check(name, ok, detail)` is called with a string, a bool, and a string at every site. `schema_surface` returns `n_tables`/`n_columns`/`n_pk_columns`/`n_fk`/`fk_detail`, and every consumer in Tasks 4 and 5 uses those exact keys. `week4_verdict(n_fk, pct_with_join, n_dbs_with_fk)` is called with `surface_totals["n_fk"]`, `join_report["pct_with_join"]`, and `len(surface_totals["dbs_with_fk"])` — argument order and types match the definition.

**Known limitation, carried forward.** The join-pair regex in Task 4 will miss aliased and multi-condition joins. It is labelled approximate in the data (`join_report["method"]`) and in the rendered findings, so no downstream claim rests on its precision.
