# BIRD data profile — design spec

- **Date:** 2026-09-30
- **Author:** Hani Samamah
- **Artifact:** `notebooks/hani/01-bird-data-profile.ipynb`
- **Status:** awaiting review

## Purpose

Answer, from real data rather than assumption, the questions that block the
week-1 and week-2 rows of the setup agenda, and de-risk the week-4 variant
recipes before they are built on an untested premise.

The notebook is a **profile**, not a loader. It produces measurements and a
findings write-up. Production code (`download.py`, `load()`, `get_schema()`)
remains separate agenda tasks; this notebook is the exploratory step that
tells us what that code has to handle.

## Why BIRD, and why this is urgent

The Benchmark decision in the agenda is still open and is due 2026-10-01.
Two findings from primary sources constrain it:

1. **Spider 2.0 does not release gold SQL for most examples.** The
   [Spider2 repo](https://github.com/xlang-ai/Spider2) states gold is released
   for only "about partial examples"; the CIDR 2026 paper counts **121 of 547**
   with public gold for Spider 2.0-Snow. This project's scoring design
   (`matches_gold()`, and a gold cache built by executing every `gold_sql`) is
   not satisfiable at corpus scale without it. Access is also human-gated — a
   Google Form, then emailed credentials — and the last available repo notice
   (2026-08-12) reports the Snowflake evaluation account suspended with no
   resolution posted. Spider 2.0-Lite requires **both** BigQuery and Snowflake
   for full access; only 135/547 are locally-runnable SQLite.

2. **BIRD's gold SQL has a known, measured error rate.** Jin, Choi, Zhu and
   Kang (UIUC), *Text-to-SQL Benchmarks are Broken*, CIDR 2026
   ([pdf](https://www.vldb.org/cidrdb/papers/2026/p5-jin.pdf)) report
   annotation errors in **52.8% of BIRD Mini-Dev** problems (vs. 36.1%
   previously reported) and **66.1% of Spider 2.0-Snow**'s 121 public-gold
   problems, across four patterns: gold SQL not matching question intent (E1),
   annotator misunderstanding of data or schema (E2), wrong or misannotated
   domain knowledge (E3), and ambiguous questions (E4). Re-scoring five
   BIRD-leaderboard agents on corrected data shifted results −2% to +19%
   absolute and moved rankings by up to three places.

BIRD is therefore the only option that can also hit the **2026-10-01
checkpoint** ("dataset downloads and loads clean on both machines"), because
it is a direct download with zero lead time.

**This notebook does not settle the Benchmark decision.** It profiles BIRD
under the assumption that BIRD is chosen, because BIRD is the only candidate
that is currently actionable. If the decision goes otherwise, the notebook's
findings still hold as a description of BIRD.

## Inputs

| | |
|---|---|
| Source | `https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip` |
| Size | 346,207,293 bytes (330 MB), verified `HTTP 200` on 2026-09-30 |
| Dest | `data/` (already gitignored) |
| Disk | 639 GB free on `/` at time of writing |

`dev.zip` is reported by community sources to contain both the question JSONs
and a nested `dev_databases.zip`. **The notebook must confirm this rather than
assume it** and handle either layout.

BIRD is licensed CC BY-SA 4.0. Attribution belongs in the notebook's findings
cell.

## Verified vs. to-be-confirmed

Stated here so the notebook treats these correctly:

| Claim | Status |
|---|---|
| `dev.zip` is 330 MB and downloadable | **verified** 2026-09-30 |
| It contains a nested `dev_databases.zip` | reported, unconfirmed |
| BIRD dev has 1534 problems | from CIDR 2026 text; unconfirmed against `dev.json` |
| Record fields are `db_id`, `question`, `evidence`, `SQL` | from `mini_dev` docs describing the same JSON shape; unconfirmed |
| `database_description/` holds per-column CSVs with types, descriptions and sample values | from `mini_dev` docs; unconfirmed |
| BIRD's own public to-do still lists "Release cleaner dev.json" | verified, `mini_dev` README |
| BIRD SQLite databases declare foreign keys | **unknown — this is the point of §5** |

## Structure

Six cell groups. Stdlib (`zipfile`, `sqlite3`, `json`, `urllib`, `hashlib`,
`csv`) is sufficient for all of it; `polars` may be used for tabular
summaries but is **optional** — nothing in the notebook depends on it.
**No new dependencies** — in particular no HTTP client, consistent with
deferring that until the Model decision.

### 1. Fetch

Download `dev.zip` into `data/` only if absent. Compute and print size and
**SHA-256** in both cases — newly downloaded *and* already present — so a
corrupt or truncated prior download is caught rather than silently reused.
Extract. The checksum is recorded deliberately: it becomes the pin
`download.py` needs for its "verify checksum, skip if present" requirement, so
that task does not re-derive it.

Cells must be idempotent — a second run must not re-download, and must not
fail on an already-extracted tree.

### 2. Question set

Load the dev question JSON. Report record count, exact key list, `difficulty`
distribution, `db_id` distribution, and how many rows have non-empty
`evidence`.

This confirms or corrects the `load()` contract the agenda specifies:
`qid`, `question`, `gold_sql`, `db_id`. If the real file has no stable `qid`,
that is a finding — it means the loader must synthesise one, and the notebook
should say how.

### 3. Evidence

Length distribution of the `evidence` field, plus a few real samples.

This **measures** the week-2 "External knowledge" decision rather than
guessing it, and establishes what `redact_evidence` will have to scrub. Empty
or near-universal evidence changes the mutator's design.

### 4. `database_description/`

Per column: what the CSVs actually contain — name, type, description, sample
values. Report coverage (how many columns have a description vs. not) and a
representative row.

This is the week-2 "Schema in prompt" decision (names and types only / plus
sample values / plus descriptions). Report the token cost of each option so
the choice is made on numbers.

### 5. Schema surface — the primary deliverable

For every database: table count, column count, and **declared primary key and
foreign key counts**, read via `PRAGMA foreign_key_list` and
`PRAGMA table_info`.

This exists because the week-4 recipes depend on foreign keys twice:

- *Unanswerable:* "drop a declared FK"
- *Misleading:* "remove a declared FK so a plausible alternate join survives"

Many text-to-SQL SQLite dumps ship tables and columns **without** FK
constraints. If BIRD's are among them, both recipes are unimplementable as
written, and `drop_column` plus the same-named-non-key-column pattern must
become the primary levers. That is a week-4 plan rewrite, and it is far
cheaper to learn now.

The claim is currently unknown. The notebook's job is to settle it either way
and state the consequence plainly.

### 6. Findings

Markdown. Each measurement mapped to the agenda decision it settles, with the
number attached. Explicitly records which of the week-4 recipes survive. Any
assumption from the table above that the run disproved gets corrected here.

## Success criteria

1. `data/` holds an extracted BIRD dev tree; checksum printed and recorded.
2. The `load()` contract is confirmed or corrected against the real file.
3. Week-2 decisions (schema-in-prompt, external knowledge) carry measured
   numbers.
4. PK/FK declaration counts are known per database, and the viability of the
   week-4 recipes is stated.
5. Runs top to bottom on a fresh clone with one command, no manual steps.
6. No new dependencies; notebook and any `data/` output are correctly
   gitignored (`.ipynb_checkpoints` at `.gitignore:79`, `data/` at `:221`).

## Out of scope

- Deciding the Benchmark row (separate deliverable).
- Writing `download.py`, `load()`, or `get_schema()`.
- Executing gold SQL or building the gold cache — that is week-2
  `run_sql()` plus a timeout policy, and doing it here would prejudge it.
- Any model call, or any HTTP client.
- Annotating or correcting gold SQL. The 52.8% figure is a known threat to
  `matches_gold()`; **this notebook measures the corpus, it does not fix it.**
  Mitigation strategy is a separate decision.
