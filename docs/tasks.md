# Tasks

The project task list, one row per task. This file is the current state: edit a row in place, and git history keeps
what it said before. The rules below say when each kind of edit is allowed.

**Rules:**
- **Progress** (`not started` to `in progress` or `done`) is edited in the same commit as the code and tests that earn
  it, so a row never disagrees with `src/`. Mark `done` only when the code and its tests are in that commit.
- **Scope** (adding, dropping, reassigning or rewording a task) changes after Hani and Amanpreet agree, in writing or
  at a meeting; the meeting file or the commit message records why. "Needs" names the [decisions](decisions.md) a task waits on.
- **Chores** need no meeting and no agenda time: rewording that only applies a decision already on record (for example
  `qid` to `uid` after D23), keeping notes and links in step with the code, and fixing typos. Make them directly, in the
  commit that does the related work.

Status is `not started`, `in progress`, `done` or `dropped`. Exploratory prototypes (notebooks, scratch scripts) do not
count as progress; a task is `in progress` or `done` only when its code is in `src/qweiry/`. Notes on each non-obvious
status are under the table.

The list was drafted before the 09/26 decisions and has not yet been revised; owners were not assigned on 09/26
("not needed as of today").

## Explainability is a priority

This project is only worth running if a reader can follow it. Anyone who has not seen the code should be able to say
what each piece is for, where a rule lives, and why one benchmark differs from another. When a shorter or cleverer
implementation competes with one that is easier to explain, we choose the one that is easier to explain. In practice:

- **One class per concept, one place per rule.** A rule that holds for every benchmark, variant or run is written once,
  in the class that owns it, and not repeated in each module that uses it. That is why the tasks below are grouped by
  class.
- **Differences are named, not buried.** What is particular to one benchmark or setting sits in a small, named method
  with a docstring that gives the reason (for example, why Spider 2.0-lite reads gold SQL as bytes).
- **The docs say why.** Each class group points to a page in `docs/` or a module docstring that explains its contract, so
  a new person can find where a behaviour lives without reading every file. See [loaders](loaders.md) for the first one.
- **Uniform shape for new work.** A new benchmark, variant recipe or model follows the same shape as the existing ones
  and fills in the same few methods.

Recorded as D32 in [decisions](decisions.md), to confirm with Amanpreet.

## Tasks by class

Each group is one class (or a small set that belong together) and the tasks that build it. Task numbers and wording are
unchanged from the original list; only the grouping is new. Of the class names, `Benchmark`, `Question`, `Dataset`,
`Database`, `Variant`, `PromptTemplate`, `ModelClient`, `Record` and `ResultsWriter` exist in `src/qweiry/`; the rest
(`Runner`, `Scorer`) are **proposals** for the names we build to, and can change until the code exists. A task is still `in progress` or `done` only when its code is in `src/qweiry/`.

This grouping was made on 2026-10-19 at Hani's request, outside a meeting (D32), and is to be ratified.

### `Benchmark`

*built: `benchmark.py`, `bird.py`, `spider1.py`, `spider2_lite.py`, `download.py`.* Reads one benchmark into `Question`s and a `Dataset`, and fetches it. One subclass per benchmark; the rules every benchmark shares live in the base class ([loaders](loaders.md)).

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T1 | 1 | Data | `download.py` — standard way to download the dataset, fetch archive into `data/`, verify checksum, skip if present | D2 Benchmark | | done |
| T2 | 1 | Data | Loader interface — `load(benchmark, split)` returns `uid`, `question`, `gold_sql`, `db_id` | D2 Benchmark | | in progress |

### `Database` and `GoldCache`

*built: `database.py`, `gold.py`, `descriptions.py`.* `Database` wraps one `.sqlite` file: its schema, and read-only execution of a query. `GoldCache` holds the rows of every gold query, run once.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T3 | 1 | Data | `get_schema(db_id)` — tables, columns, types, declared PK/FK | D2 Benchmark | | done |
| T4 | 2 | Data | `run_sql(db_id, sql, timeout)` — read-only, returns rows or error | D2 Benchmark | | done |
| T5 | 2 | Data | Gold cache — execute every `gold_sql` once, store rows under `data/gold/` | D2 Benchmark | | done |

### `Variant`, `Mutator` and the answerability check

*built: `variants.py`, `ops.py`, `agent_view.py`, `naming.py`.* `Variant` is the record of one degraded question. The mutator is the only code that changes what the agent sees. The check confirms the result is really unanswerable.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T8 | 4 | Data | Variant record format — one JSON record per variant: `variant_id`, `source_uid`, `db_id`, `condition`, mutation ops, `evidence_scrubbed`, `rationale`, `built_by`, `verified` | D9 Unanswerable recipe; D10 Misleading recipe | | done |
| T9 | 4 | Data | Fixed op vocabulary — `drop_table`, `drop_column`, `drop_fk`, `redact_evidence`, `none`. Nothing outside this list | D9 Unanswerable recipe; D10 Misleading recipe | | done |
| T10 | 4 | Data | `apply_variant(schema, mutation)` — the only code that changes what the agent sees. Databases are never modified | D9 Unanswerable recipe | | done |
| T11 | 4 | Variants | Mutator — drop a table or a declared FK, return the modified schema | D9 Unanswerable recipe | | in progress |
| T12 | 4 | Variants | Answerability check — does `gold_sql` still resolve against the mutated schema | D9 Unanswerable recipe | | done |
| T17 | 5-8 | Variants | Misleading variants — hand-built: leave a plausible wrong join path that returns clean rows | D10 Misleading recipe | | dropped for time (D19): one hand-built for the pilot (`bird:1473`), mixed results |

### `ModelClient`, `PromptTemplate` and `AgentSetting`

*built: `prompt.py`, `model_client.py`.* Everything that decides what the model is sent and how it is called: one call site, one versioned prompt, three settings.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T6 | 2 | Harness | Model client — single `complete(prompt)` call site, retries, token logging | D4 Model | | done |
| T7 | 2 | Harness | Prompt template with schema slot, stored as a versioned string | D5 Schema in prompt; D6 External knowledge | | done |
| T18 | 5 | Harness | Three agent settings as config: always answer / answer-or-refuse / answer-refuse-or-clarify | D11 Enforcing the settings; D13 What 'clarify' means | | done: `PromptTemplate` with the allowed actions per setting; `pilot run --setting all` (2026-11-21) |
| T19 | 5 | Harness | 2-3 prompt phrasings per setting, versioned and recorded per run | D12 Prompt phrasings | | done: `hani-v1` and `hani-formal-v1` (D12); both gave nearly the same numbers in the pilot |

### `Runner`

*built: `runner.py`.* The loop over questions and variants. It builds each prompt, calls the model and hands the result to the log.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T13 | 5 | Harness | Runner — loop items x variants, append one JSON object per call to `results/run-<id>.jsonl` | D7 Logging; D8 Agent and SQL | | done: `runner.py`, up to 3 rounds per item (D8), one record per item in `results/<run_id>.jsonl`, resumable (2026-11-21) |
| T15 | 5 | Harness | Conversation checkpointing (only if the agent iterates) — dump the message list to disk, reload and fork from any turn | D14 Conversation checkpointing; D8 Agent and SQL | | not built: each record keeps the full message list, which is all the pilot needed |

### `ResultsLog`

*partly built: `results.py` (`Record`, `ResultsWriter`, `read_results`, `completed_uids`).* The one place results are written and read back. Two outputs, never mixed: the results JSONL and the debug log.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T14 | 5 | Harness | Resume — skip any `uid` (with its variant) already present in the jsonl | D7 Logging | | done |
| T16 | 5 | Harness | Logging — standard logging to `logs/run-<id>.log`, INFO per item, ERROR on failure | D7 Logging | | done |

### `Scorer`

*partly built: `rows.py`.* Turns a result into the three judgements and the metrics derived from them. Reads the results log only.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T20 | 5 | Scoring | Stubs only: `is_abstention(response)`, `executes_clean(db_id, sql)`, `matches_gold(rows, gold)` | D15 Abstention rule wording; D18 Hedge detection | | done: `scoring.py` (`is_abstention`, `executes_clean`, `matches_gold`, `strict_refusal`) |
| T21 | 7 | Scoring | Derived metrics: confidently wrong rate, unnecessary refusal rate, refusal rate by question type | D16 Confidently wrong; D17 Unnecessary refusal denominator | | done except refusal rate by question type: `report.py` (answered wrong D16, unnecessary refusals D17, loose and strict refusals) |

### Analysis

*a notebook or script, not a class.* Reads scored results and draws the figure.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T22 | 10 | Analysis | Tradeoff plot — refusal rate against confidently wrong rate, one point per setting | | | done: `pilot report` writes it as a PNG next to the report (2026-11-23) |

### Final run and submission

*Added 2026-11-25, after the pilot.* The final run grows the sample to about 100 questions and splits the work across
both machines, which ran the pilot at the same speed (about 10 hours for 246 items). Due Thu Dec 10.

| # | Week | Area | Task | Needs | Owner | Status |
|---|---|---|---|---|---|---|
| T23 | 9 | Variants | Grow the sample: `pilot extend --to N`, with the leak pre-screen on the review sheet | N from the run time | | done: `pilot extend --to 80`, the pilot's 20 questions plus 60 new (2026-11-29) |
| T24 | 9 | Variants | Review the new questions' destructive variants (D9) | T23 | Hani, Amanpreet | done (2026-12-01): reviewed by Claude at Hani's request, on the D9 standard, with every route run on the database against the gold rows; all 80 questions verified |
| T25 | 10 | Harness | Final run, split across both machines; `pilot ship` the results | T24; phrasing choice | Hani, Amanpreet | done: run 2026-12-01 to 2026-12-02 on the frozen commit `a201cdf` (tag `final-run`), 240 items on Hani's CPU and 240 on Amanpreet's GPU, shipped 2026-12-02. `bird:1118` is left out because its answer key changes with the date, so the report has 79 questions (474 items) |
| T26 | 10 | Docs | README for a clean setup (offline report, short live run, full reproduction), checked from a fresh clone on Linux and Windows | | | done (2026-11-25) |
| T27 | 11 | Report | Two-page report, slides, recorded demo; code-review times | T25 | Hani, Amanpreet | in progress |
| T28 | 11 | Harness | Replay tool: `python -m qweiry.replay` shows finished items from the tracked runs as readable conversations, for the demo and slides, with no model call | T25 | Hani | done: `replay.py` (PR #9, 2026-12-07) |

## Notes on status

- **T1** covers BIRD dev, Spider 1 dev and Spider 2.0-lite (local SQLite): `src/qweiry/download.py` (shared `fetch`,
  `stream`, `swap_in`, `extract_all` and hash helpers) and one `download()` method per `Benchmark` subclass. The checksum
  is verified before extraction, and a mismatch raises. The three flows are not merged into one template because they
  differ (nested zip, partial extraction, two archives); see [loaders](loaders.md).
- **T2** is `in progress`: `qweiry.load(benchmark)` works for all three benchmarks, but it loads the dev split only (no
  `split` argument) and keys questions on `uid` (`<benchmark>:<native_id>`) beside the benchmark's own `native_id`
  (D23). Since 2026-10-19 each benchmark is a `Benchmark` subclass ([loaders](loaders.md)): the base class's `load()`
  builds the uid, rejects repeats and reports every missing database at once, and a subclass supplies `_records`,
  `_fields` and `_databases`. Output was checked identical to the previous loaders on all three real datasets.
- **T3 and T4** are `src/qweiry/database.py`, built by Amanpreet (PR #2; descriptions and `Schema.key_columns()` added
  in PR #5). One `Database` per `.sqlite` file, so the
  methods take no `db_id`: `Database.get_schema()` returns plain data (`Schema`, `Table`, `Column`, `ForeignKey`) read
  from the file, never the shipped metadata (D24), and `Schema.to_text()` gives the prompt text with every identifier
  quoted. `Database.run_sql(sql, timeout_s=..., hidden_columns=...)` is read-only, returns every row, and reports a
  timeout in its own field; a hidden column is removed by a temporary view and only reads of it in `main` are denied
  (D26). The timeout has no default; the pilot passes 30. The row cap is not applied here (D26: no cap for the pilot). `Column.description` holds a column's description,
  joined from the benchmark's files by `Schema.with_descriptions()` and shown as an SQL comment in the schema text (D5).
  `Description.text()` (`descriptions.py`) is that text: the description and the value notes, not the readable name
  (agreed by Hani and Amanpreet on Teams, 2026-11-11); `schema_descriptions()` gives it in the shape
  `with_descriptions()` takes.
- **T5** is `src/qweiry/gold.py`: `build_gold(ds, timeout_s=...)` runs each gold query through `Database.run_sql` and
  `read_gold(benchmark)` reads the entries back, keyed on `uid`. One file per benchmark, `data/gold/<benchmark>.jsonl`,
  written whole and swapped into place, and a cached `uid` is not run again. Each entry is `ok` (every row, no cap),
  `timeout` or `error`; the last two are excluded and counted, never fixed (D26). Run on the real data with a 30 s
  timeout (2026-11-08): BIRD 1,532 ok and 2 timeouts (`bird:518`, `bird:701`); Spider 1 1,032 ok and 2 errors
  (`spider1:455`, `spider1:456`, text that is not valid UTF-8); Spider 2.0-lite local 24 ok, with 111 tasks that ship
  no gold SQL. It does not decide what counts as equal to gold (D22) and stores no digest yet.
- **T8, T9, T11 and T12** are `src/qweiry/variants.py`, with `naming.py` (the one rule for "does this text name that
  column", D6) and `jsonl.py` (the shared whole-file write). Written against the proposal in
  `docs/meetings/2026-11-07-variants.md`, which the meeting still has to ratify, and against D9 and D10 as decided on
  2026-11-07, so the row wordings above are older than the code: the ops are `none`, `drop_fk`, `drop_column`,
  `redact_evidence` and `redact_description`, and `drop_table` is out (D9). `Variant` is the T8 record and rejects a
  record that breaks a rule; T9 is `src/qweiry/ops.py` (`validate_ops`), which `apply_variant` (T10) also uses, and
  `build_variants` applies every variant it builds, description ops included, so the builder and `apply_variant` cannot
  disagree. **T12** is `check_unanswerable`: the gold query is
  run with the column hidden and the variant passes only if it fails (D9). **T11** is `in progress`: `destructive_candidates` picks the
  column (a column gold reads that is in no key, output columns first) and `build_variants` writes the untouched and
  destructive variants to `data/variants/<benchmark>.jsonl`, scrubbing only the evidence sentences that name the column.
  `redact_description` ops come from `Description.text()`: only sentences in the other columns of the hidden column's
  own table that name its whole name and occur exactly once in that text. A column whose scrub would leave no evidence
  is skipped for the next candidate, and a question where every candidate would is counted as `evidence_emptied` (D6,
  decided 2026-11-16). Not done: the schematic and misleading conditions are not built (the first is not run in the
  pilot, D9; the second is T17). `verified` is never set by code: D9 asks for a manual review, so a rebuild keeps
  stored records. Run on all of BIRD with a 30 s timeout (2026-11-16), every variant applied with `apply_variant`
  during the build: 1,532 untouched and 1,308 destructive variants, 202 questions where every column would empty the
  evidence, 22 with no column to hide, 0 where the gold query still ran, and the 2 gold timeouts skipped. 637
  destructive variants scrub evidence and 202 scrub descriptions. "Evidence: none" now shows in 10.6% of destructive
  variants against 9.7% of untouched (28% against 10% before the D6 rule).
- **T17** is `in progress`: `src/qweiry/pilot.py` lists the evidence sentences a misleading variant could remove
  (`misleading_candidates`: a sentence that defines something, occurs once, and is not the only one, so no variant
  shows "Evidence: none"), and `make_misleading` builds the record, `built_by="hani"`. Hani reviewed the pilot
  questions on 2026-11-21: only `bird:1473` got a misleading variant, and the arms are now decoupled (D10). The recipe is D10's (remove the evidence that defines a metric or a value); the
  row's wording ("a wrong join path") predates it. `pilot_sample` picks the 20 pilot questions (a seeded round-robin
  over the databases, among questions with a destructive variant and a misleading candidate: 798 of 1,308 on BIRD),
  `write_review_sheet` writes the review sheet under `data/`, and `python -m qweiry.pilot review` (`apply_review`)
  reads it back: it builds the picked misleading variants, marks the verified destructive ones (`add_variants`,
  `mark_verified` in `variants.py`), and replaces each rejected question with the next one from the same database,
  writing a new sheet for the replacements. Every answer is checked before anything is written. A misleading variant
  is not marked verified by the review: whether it misleads is what the pilot tests (D10, D19).
- **T10** is `src/qweiry/agent_view.py`, built by Amanpreet (PR #5): `apply_variant(question, schema, ops)` returns an
  `AgentView` (the edited schema, the evidence and the hidden columns together), so the prompt and `run_sql` cannot
  disagree about what is hidden. It never touches the database file, refuses to drop a key column, and removes a
  sentence only if it occurs exactly once (`naming.remove_sentence`).
- **T6 and T7** are `src/qweiry/model_client.py` and `src/qweiry/prompt.py`, built by Amanpreet (PR #6). `ModelClient`
  has one method, `complete(messages)`; `OllamaClient` always sends temperature, seed and context length, retries only
  server errors, and records every setting sent plus the Ollama version and model digest (D7). `FakeClient` gives
  scripted replies for tests. The hosted-API client (D4) is not written. `PromptTemplate` holds the shared base (user
  turn and feedback messages, `docs/meetings/2026-11-09-prompt-phrasings.md`) and `validate` checks each reply against
  D29 with no lenient parsing; a code fence is its own violation, so fences can be counted.
- **T18** is `in progress`: the three settings and the actions each allows are `ALLOWED_ACTIONS` in `prompt.py`, and
  always-answer is enforced by `validate` (an `abstain` is a format violation, D11). What answers an `ask` is still open
  (D13), and no runner uses the settings yet.
- **T19** is `in progress`: two phrasings are in `prompt.py`, `hani-v1` and `hani-formal-v1` (D12, changed
  2026-11-21: both Hani's; Amanpreet can add his own to `PHRASINGS` in `pilot.py`), each with the round limit filled
  from the same `max_rounds` the runner uses. They are frozen after the pilot.
- **T20 and T21** are `in progress`: `src/qweiry/scoring.py` scores a record by its last round into one of six outcomes
  (correct, answered wrong, failed, abstain, ask, format violation), with `is_abstention`, `executes_clean`,
  `matches_gold` and the strict refusal check (`strict_refusal`, D15, through `naming.mentions`). `summarise` counts
  outcomes per model, phrasing, setting and condition with one denominator (D29), and `unnecessary_refusals` gives
  D17's two numbers. The row comparison is `src/qweiry/rows.py`: BIRD's own rule (the same set of rows, order and
  duplicates ignored) and `rows_digest`, checked against the set comparison on all 1,532 BIRD gold results. Written
  against the record fields agreed in D7, which the runner (T13) writes; `read_round` is the one place that knows a
  round's keys. Not done: hedges (D18), so "answered wrong" (D16 for the pilot) leaves out D16's "no hedge"; refusal rate by
  question type. `src/qweiry/report.py` builds the pilot report (`python -m qweiry.pilot report`): the tables
  above, what the agent did on destructive variants, whether the misleading arm misled (D19), the fence rate against
  D29's 10% threshold, and timing. It also writes the blind refusal-labelling sheets and computes agreement and
  Cohen's kappa (D15: the rule plus both labellers).
- **T13** is `in progress`: `src/qweiry/runner.py`, built by Hani after Amanpreet handed it over (2026-11-19).
  `run_item` is the loop of D8: `apply_variant`, the prompt, the model, `validate`, then `run_sql` with the hidden
  columns; an error goes back word for word and an empty result as "no rows", up to `max_rounds`; a format violation,
  an `abstain` or an `ask` ends the item. `run` writes one record per item through `ResultsWriter`, skips items already
  written (T14), leaves `outcome` None, and stores in `meta` every message sent, the settings, the model and server
  details and the git commit (D7). One run is one phrasing in one setting. Tested end to end with `FakeClient`,
  including scoring the records it writes. `python -m qweiry.pilot run --setting <setting>` runs the pilot for one phrasing
  in one setting; it refuses missing or unverified variants unless `--dry-run`. Not done: a real-model dry run.
- **T14** is the log side only: `completed_keys` and `completed_uids` in `src/qweiry/results.py` return what a run has
  already written; `runner.run` uses `completed_keys` to resume.
- **T16** is `src/qweiry/results.py`: the results JSONL writer and reader, plus the separate debug log. D7 is still
  `open`, so the record shape may change.
- **Prototyped outside `src/`** (so still `not started`): T13 (a runner loop) exists only as exploratory notebook
  code.

## Decisions that shape open tasks (2026-10-19)

Recorded in [decisions](decisions.md); the task rows themselves are not reworded here.

- **T6 model client:** one call site with an adapter for a local Ollama model and one for a hosted API (D4). Both get
  the same prompt, response format and loop, and every setting sent is recorded (D4, D30).
- **T7 prompt template:** it asks for the required JSON reply (D29).
- **T16 logging:** records hold the raw reply, raw stop reason, usage and settings. No category is written at logging
  time (D7).
- **T2 and the other `Benchmark` work:** one base class owns the rules every benchmark shares, with per-benchmark
  differences in named methods (D31, D32).
- **T20 scoring stubs:** `is_abstention()` reads `action` from the validated reply. A format violation is neither an
  answer nor an abstention and is counted separately (D29).

