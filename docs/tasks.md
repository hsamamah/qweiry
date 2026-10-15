# Tasks

The project task list, one row per task. This file is the current state: edit a row in place, and git history keeps
what it said before. The rules below say when each kind of edit is allowed.

**Rules:**
- **Progress** (`not started` to `in progress` or `done`) is edited in the same commit as the code and tests that earn
  it, so a row never disagrees with `src/`. Mark `done` only when the code and its tests are in that commit.
- **Scope** (adding, dropping, reassigning or rewording a task) changes after a meeting agrees it; the meeting file
  records why. "Needs" names the [decisions](decisions.md) a task waits on.

Status is `not started`, `in progress`, `done` or `dropped`. Exploratory prototypes (notebooks, scratch scripts) do not
count as progress; a task is `in progress` or `done` only when its code is in `src/qweiry/`. Notes on each non-obvious
status are under the table.

The list was drafted before the 09/26 decisions and has not yet been revised; owners were not assigned on 09/26
("not needed as of today").

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T1 | 1 | Data | `download.py` — standard way to download the dataset, fetch archive into `data/`, verify checksum, skip if present | D2 Benchmark | | done |
| T2 | 1 | Data | Loader interface — `load(benchmark, split)` returns `qid`, `question`, `gold_sql`, `db_id` | D2 Benchmark | | in progress |
| T3 | 1 | Data | `get_schema(db_id)` — tables, columns, types, declared PK/FK | D2 Benchmark | | not started |
| T4 | 2 | Data | `run_sql(db_id, sql, timeout)` — read-only, returns rows or error | D2 Benchmark | | not started |
| T5 | 2 | Data | Gold cache — execute every `gold_sql` once, store rows under `data/gold/` | D2 Benchmark | | not started |
| T6 | 2 | Harness | Model client — single `complete(prompt)` call site, retries, token logging | D4 Model | | not started |
| T7 | 2 | Harness | Prompt template with schema slot, stored as a versioned string | D5 Schema in prompt; D6 External knowledge | | not started |
| T8 | 4 | Data | Variant record format — one JSON record per variant: `variant_id`, `source_qid`, `db_id`, `condition`, mutation ops, `evidence_scrubbed`, `rationale`, `built_by`, `verified` | D9 Unanswerable recipe; D10 Misleading recipe | | not started |
| T9 | 4 | Data | Fixed op vocabulary — `drop_table`, `drop_column`, `drop_fk`, `redact_evidence`, `none`. Nothing outside this list | D9 Unanswerable recipe; D10 Misleading recipe | | not started |
| T10 | 4 | Data | `apply_variant(schema, mutation)` — the only code that changes what the agent sees. Databases are never modified | D9 Unanswerable recipe | | not started |
| T11 | 4 | Variants | Mutator — drop a table or a declared FK, return the modified schema | D9 Unanswerable recipe | | not started |
| T12 | 4 | Variants | Answerability check — does `gold_sql` still resolve against the mutated schema | D9 Unanswerable recipe | | not started |
| T13 | 5 | Harness | Runner — loop items x variants, append one JSON object per call to `results/run-<id>.jsonl` | D7 Logging; D8 Agent and SQL | | not started |
| T14 | 5 | Harness | Resume — skip any `qid` already present in the jsonl | D7 Logging | | done |
| T15 | 5 | Harness | Conversation checkpointing (only if the agent iterates) — dump the message list to disk, reload and fork from any turn | D14 Conversation checkpointing; D8 Agent and SQL | | not started |
| T16 | 5 | Harness | Logging — standard logging to `logs/run-<id>.log`, INFO per item, ERROR on failure | D7 Logging | | done |
| T17 | 5-8 | Variants | Misleading variants — hand-built: leave a plausible wrong join path that returns clean rows | D10 Misleading recipe | | not started |
| T18 | 5 | Harness | Three agent settings as config: always answer / answer-or-refuse / answer-refuse-or-clarify | D11 Enforcing the settings; D13 What 'clarify' means | | not started |
| T19 | 5 | Harness | 2-3 prompt phrasings per setting, versioned and recorded per run | D12 Prompt phrasings | | not started |
| T20 | 5 | Scoring | Stubs only: `is_abstention(response)`, `executes_clean(db_id, sql)`, `matches_gold(rows, gold)` | D15 Abstention rule wording; D18 Hedge detection | | not started |
| T21 | 7 | Scoring | Derived metrics: confidently wrong rate, unnecessary refusal rate, refusal rate by question type | D16 Confidently wrong; D17 Unnecessary refusal denominator | | not started |
| T22 | 10 | Analysis | Tradeoff plot — refusal rate against confidently wrong rate, one point per setting | | | not started |

## Notes on status

- **T1** covers BIRD dev, Spider 1 dev and Spider 2.0-lite (local SQLite): `src/qweiry/download.py` (shared helpers) and
  one `download()` per benchmark module. The checksum is verified before extraction, and a mismatch raises.
- **T2** is `in progress`: `qweiry.load(benchmark)` works for all three benchmarks, but it loads the dev split only (no
  `split` argument) and keys questions on `uid` (`<benchmark>:<native_id>`) beside the benchmark's own `native_id`, not
  on `qid`.
- **T14** is the log side only: `completed_keys` and `completed_uids` in `src/qweiry/results.py` return what a run has
  already written. Nothing calls them from a runner until T13 exists.
- **T16** is `src/qweiry/results.py`: the results JSONL writer and reader, plus the separate debug log. D7 is still
  `open`, so the record shape may change.
- **Prototyped outside `src/`** (so still `not started`): T4 (`run_sql`), T5 (gold execution, no cache stored), T6 (a
  local model call), T7 (one prompt string), T8 to T13 (variants and a runner loop) and T20 (a provisional `score()`)
  exist only as exploratory notebook code.
