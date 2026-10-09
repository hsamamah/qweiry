# Decisions

The project's open and settled decisions, one row each. This file is the current state: edit a row in place when a
meeting settles it, and git history keeps what it said before.

**Rule:** a row changes only after a meeting decides it, and the "Decided" column names that meeting. Proposals and the
evidence behind them go in the meeting file (`meetings/YYYY-MM-DD.md`), which refers to rows here by their `D` number.

Status is `open`, `partial` (some of the row is settled) or `decided`.

| # | By week | Decision | Options on the table | Status | Choice | Decided |
|---|---|---|---|---|---|---|
| D1 | 1 | Python + tooling | uv with Python 3.14 (proposed) / pip + venv / other | decided | Python 3.14 / uv | [2026-09-26](meetings/2026-09-26.md) |
| D2 | 1 | Benchmark | Spider / BIRD / both behind one loader. Includes account lead time: Snowflake access is a signup form, BigQuery needs your own credentials. Start whichever request today | open | — (09/26: "Challenges / Issues / How To. To figure out this week, due Oct 1.") | |
| D3 | 1 | Repo layout and branching | Folder structure, branch policy, where keys live | partial | Repo on GitHub; folder layout `src/qweiry data results logs`, with `data/`, `results/`, `logs/` and `.env` gitignored (setup steps, 09/26). Branch policy and where keys live: not recorded. | [2026-09-26](meetings/2026-09-26.md) |
| D4 | 2 | Model | Hosted API (Anthropic / OpenAI) / local open-weights via Ollama, vLLM or LM Studio / both, with local as a second arm. Fixed for all runs, or varied. Includes who pays and the spend ceiling for the full run grid | open | — (09/26: "Leading toward API.") | |
| D5 | 2 | Schema in prompt (structured) | Names and types only / plus sample values / plus descriptions | open | | |
| D6 | 2 | External knowledge | Business logic, metric definitions, synonyms. None / benchmark evidence as shipped / pooled into one knowledge base with retrieval. Must be scrubbed wherever a variant removes what it names | open | | |
| D7 | 2 | Logging | Two separate outputs. Results: one record per agent call, JSONL (proposed) / SQLite / other. Pipeline debug: standard .log file. Never score from the debug log | open | | |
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

## Ordering notes (from 09/26)

- Settle the week 1 rows first — they block the repo setup. Week 7 rows are the scoring definitions and must be frozen
  before the pilot run, not after.
- The two that change the most downstream: whether the agent can execute SQL (D8), and the abstention rule (D15). Both
  are hard to change after data collection starts.
- Conversation checkpointing (D14) only has meaning if the agent iterates — decide it after D8.
