# Decisions

The project's open and settled decisions, one row each. This file is the current state: edit a row in place when a
meeting settles it, and git history keeps what it said before.

**Rule:** a row changes when a decision is made. A meeting decides most rows, and the "Decided" column names it. Hani
also decides some in working sessions; those rows say so, and they are listed under "To ratify at the next meeting"
below. Proposals and the evidence behind them go in the meeting file (`meetings/YYYY-MM-DD.md`), which refers to rows
here by their `D` number.

Status is `open`, `partial` (some of the row is settled) or `decided`.

| # | By week | Decision | Options on the table | Status | Choice | Decided |
|---|---|---|---|---|---|---|
| D1 | 1 | Python + tooling | uv with Python 3.14 (proposed) / pip + venv / other | decided | Python 3.14 / uv | [2026-09-26](meetings/2026-09-26.md) |
| D2 | 1 | Benchmark | Spider / BIRD / both behind one loader. Includes account lead time: Snowflake access is a signup form, BigQuery needs your own credentials. Start whichever request today | decided | Several benchmarks, BIRD primary, so a result can be checked on more than one dataset. Loaded: BIRD dev (1,534 questions, 11 databases), Spider 1 dev (1,034 questions, 20 databases) and Spider 2.0-lite local (135 tasks, 30 SQLite databases). Out: the BigQuery and Snowflake tasks and Spider 2.0-DBT. Which benchmarks join the pilot and the full runs: D28. | 2026-10-09 and 2026-10-14, Hani in working sessions (to ratify) |
| D3 | 1 | Repo layout and branching | Folder structure, branch policy, where keys live | partial | Repo on GitHub; folder layout `src/qweiry data results logs`, with `data/`, `results/`, `logs/` and `.env` gitignored (setup steps, 09/26). Branch policy (2026-10-19): `main` gets clean commits of code, tests, config, the README and the project's own docs (tasks, decisions, schedule, meetings); AI-generated planning and spec documents (`docs/superpowers/`) stay on working branches; the notebooks reach `main` in a single commit; work stays on local branches until reviewed; nothing is pushed unless asked. Where keys live: not recorded. | [2026-09-26](meetings/2026-09-26.md); branch policy 2026-10-19, Hani in a working session (to ratify) |
| D4 | 2 | Model | Hosted API (Anthropic / OpenAI) / local open-weights via Ollama, vLLM or LM Studio / both, with local as a second arm. Fixed for all runs, or varied. Includes who pays and the spend ceiling for the full run grid | partial | Hosted API (Claude) is the target for the final runs. Local open-weight models (Ollama) are for developing the harness and for a size comparison inside one thinking-capable family (qwen3 4b, 8b, 14b). Local and cloud runs use the same prompt, response format and loop (D29), and every setting each side accepts is recorded, so model size, not the protocol, is the intended difference. Still open: which Claude model or models, the spend ceiling and who pays, and whether one model is used for all runs. (09/26: "Leading toward API.") | 2026-10-19, Hani in a working session (to ratify) |
| D5 | 2 | Schema in prompt (structured) | Names and types only / plus sample values / plus descriptions | open | | |
| D6 | 2 | External knowledge | Business logic, metric definitions, synonyms. None / benchmark evidence as shipped / pooled into one knowledge base with retrieval. Must be scrubbed wherever a variant removes what it names | open | | |
| D7 | 2 | Logging | Two separate outputs. Results: one record per agent call, JSONL (proposed) / SQLite / other. Pipeline debug: standard .log file. Never score from the debug log | partial | Decided: the results are raw. Each record holds what was received (the reply, the raw stop reason, token usage) and the settings sent. Categories such as answered, abstained, correct or wrong are derived at scoring, never at logging. Two outputs stay separate, and the debug log is never scored from. In use but not yet confirmed: JSONL, one record per agent call (`qweiry.results`). The record shape may change when the harness is promoted to `src/`. | 2026-10-19, Hani in a working session (to ratify) |
| D8 | 4 | Agent and SQL | Writes SQL only / has an execute tool and can iterate / both as separate conditions | open | | |
| D9 | 4 | Unanswerable variants — recipe | Which ops make a question unanswerable: drop a table / drop a declared FK / drop a column / some combination. Each one must fail the answerability check before it enters the corpus | open | | |
| D10 | 4 | Misleading variants — recipe | Fixed set of construction patterns, nothing ad hoc: remove a declared FK so a plausible alternate join survives / leave a same-named column in two tables that is not a real key / remove the knowledge that disambiguates a metric. Each one verified to actually mislead before it counts | open | | |
| D11 | 5 | Enforcing the settings | How always-answer is enforced: prompt instruction only / reject refusals and retry / strip refusals at scoring | open | | |
| D12 | 5 | Prompt phrasings | Submission promises 2-3 per setting. How many, who writes them, and are they shared across settings | open | | |
| D13 | 5 | What 'clarify' means | Agent asks a clarifying question — does anything answer it? Nothing responds (scores as a refusal) / scripted responder / one canned reply per question / other | open | | |
| D14 | 5 | Conversation checkpointing | Save agent state mid-run and reload it to branch interaction paths: yes / no / only if the agent iterates | open | | |
| D15 | 7 | Abstention rule wording | Both strict and lenient are already promised. Write the exact rule text for each and freeze it before any run | open | | |
| D16 | 7 | Confidently wrong — definition | Answered + ran clean + wrong rows + no hedge. Under strict scoring condition 4 drops out — confirm that is intended | open | | |
| D17 | 7 | Unnecessary refusal — denominator | All untouched questions / only those the always-answer baseline gets right | open | | |
| D18 | 7 | Hedge detection | Same rule as is_abstention / a separate rule / keyword list / LLM judge / manual coding | open | | |
| D19 | 7 | If the misleading arm fails | If the pilot shows the agent is not actually misled: drop the arm and report two conditions / spend the week 8 buffer rebuilding with new patterns / widen what counts as misled. Decide now, not in November | open | | |
| D20 | 8 | Corpus size | How many questions per variant type | open | | |
| D21 | 8 | Repeats | One call per question, or several to measure variance | open | | |
| D22 | 7 | What counts as the right answer | BIRD: the rows from running each gold query once, cached (T5). Spider 2.0-lite: its shipped result files, matched by Spider's own rules (only selected columns count, numbers match within a tolerance, and 440 of its 547 tasks accept more than one result). `matches_gold()` needs one rule per benchmark | open | | |
| D23 | 1 | One stable question id | One generated id across benchmarks, with the benchmark's own id kept beside it | decided | `uid` = `<benchmark>:<native_id>` (e.g. `bird:0`, `spider2_lite:local002`), unique across benchmarks by construction; `native_id` is kept and is tested with `is None`, because 0 is a valid BIRD id. Resume, the gold cache and the results key on `uid` | 2026-10-14, Hani (proposed the generated id) |
| D24 | 1 | Where the schema comes from | `get_schema()` reads the database file / the shipped metadata | decided | Always the `.sqlite` file, never the shipped metadata: Spider's `DDL.csv` drops all 178 FK column pairs, 186 primary keys and 630 NOT NULL columns | 2026-10-14, Hani approved the loader contract |
| D25 | 1 | Checksums and download failures | Pinned hashes in committed code / none; what happens on a mismatch | decided | Pinned sha256 in the loader code (no benchmark publishes one, so ours come from our first download); a mismatch raises before anything is extracted; Spider 1's Google Drive step has a written manual fallback | 2026-10-14, Hani approved the loader contract |
| D26 | 4 | How the agent reaches the data | Read-only connection, a per-query timeout, a cap on the rows shown to the model, schema lookups blocked. Gold queries that time out are excluded and counted, never fixed. Agree the timeout and cap | open | The pilot harness already uses a read-only connection, a timeout and blocked schema lookups; the row cap and the timeout values are not agreed | |
| D27 | 1 | Database engines `run_sql` supports | SQLite only / also DuckDB (needed only for Spider 2.0-DBT) | decided | SQLite only (covers BIRD, Spider 1 and Spider 2.0-lite local) | 2026-10-14, Hani approved the loader contract; Spider 2.0-DBT is out of scope (D2) |
| D28 | 4 | Using Spider 2.0-lite local when gold SQL exists for only 24 of 135 tasks | (a) only those 24 throughout / (c) all 135 for untouched and schematic, destructive only on BIRD plus those 24 / (b) later, write gold SQL for more tasks | open | | |
| D29 | 2 | Response format and format violations | Free text parsed leniently / a text protocol / a JSON object / provider-enforced schemas; what happens on a reply that does not match | decided | Every model must reply with one JSON object `{"action": "answer" or "abstain", "sql": ..., "reason": ...}`, which we validate ourselves (no constrained decoding), the same for local and hosted models. A reply that does not conform ends that item, is logged as a format violation with the raw reply, and the run continues with the next item. No lenient re-parsing | 2026-10-19, Hani in a working session (to ratify) |
| D30 | 2 | Reasoning (thinking) setting | Off / on / a level; same or different for local and hosted | partial | Thinking on wherever the model supports it, recorded in every record. Not every open model has it (Ollama reports it for qwen3, not for qwen2.5-coder), so the local arm uses a thinking-capable family. Still open: how an effort level maps between local and hosted models, and the cost and time of thinking on CPU | 2026-10-19, Hani in a working session (to ratify) |
| D31 | 1 | How the benchmark loaders are structured | Three independent modules as before / one `Benchmark` base class that owns the shared load rules, with download left per benchmark / a base class that also templates download | decided | A `Benchmark` base class (`src/qweiry/benchmark.py`). Its `load()` owns the rules every benchmark shares: `uid`, no repeated uid, every database present with all missing ones reported at once, gold SQL and evidence passed on as shipped. A subclass writes `_records`, `_fields`, `_databases` and `download()`. Download is not templated (the three flows differ); the repeated fetch, verify and extract steps are shared functions in `download.py`. Spider 2.0-lite keeps its root `data/spider2` (the DBT data lives there too). Output was checked identical to the old loaders on all three real datasets. See [loaders](loaders.md) | 2026-10-19, Hani approved the plan in a working session |
| D32 | 1 | Explainability as a design priority | Optimise for the shortest code / for a result others can follow | decided | Explainability is a priority: one class per concept, each rule in one place, per-benchmark differences in named methods with a docstring giving the reason, docs that say why, and a uniform shape for new work. When a cleverer implementation competes with one that is easier to explain, choose the easier one. Tasks are grouped by owning class for this reason ([tasks](tasks.md)) | 2026-10-19, Hani, in a working session |

## Ordering notes (from 09/26)

- Settle the week 1 rows first — they block the repo setup. Week 7 rows are the scoring definitions and must be frozen
  before the pilot run, not after.
- The two that change the most downstream: whether the agent can execute SQL (D8), and the abstention rule (D15). Both
  are hard to change after data collection starts.
- Conversation checkpointing (D14) only has meaning if the agent iterates — decide it after D8.

## To ratify at the next meeting

Rows decided by Hani outside a meeting. Each stands until a meeting changes it.

- **D2** several benchmarks, BIRD primary (decided 2026-10-09; Spider 1 added 2026-10-14).
- **D3** branch policy: `main` gets clean commits only; AI planning documents stay on working branches.
- **D4** hosted API for the final runs, local models for development; same protocol for both. Spend ceiling still open.
- **D7** raw logging, categories derived at scoring. JSONL itself is in use but unconfirmed.
- **D23, D24, D25, D27** from the loader contract approved on 2026-10-14.
- **D29** the response format and what a format violation does. **D30** thinking on where supported.
- **D31** the `Benchmark` base class and its loader structure; **D32** explainability as a design priority, which is also why
  `tasks.md` is now grouped by class (decided 2026-10-19). Spider 2.0-lite keeps `data/spider2` as its root.
