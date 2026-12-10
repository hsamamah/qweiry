# qweiry

Does a text-to-SQL agent answer, refuse or ask when the schema it is given has been
degraded? This repository holds the experiment: benchmark loaders (BIRD dev, Spider 1 dev, Spider 2.0-lite local),
read-only database access, the gold cache, the variant builder and `apply_variant`, the prompt template and model
client, the runner, the scorer and the pilot commands. Decisions, the task list and the schedule
are in [docs/](docs/README.md).

## Setup

Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync                      # dev tools, matplotlib for the report's plot, notebook packages
uv run pytest                # fast, offline tests
uv run pytest -m slow        # also check the real downloaded data (see below)
uv run ruff check src tests && uv run ruff format --check src tests
```

Without uv: `pip install -r requirements.txt` in a Python 3.14 environment installs the same pinned versions and the
package itself. `uv.lock` is the source; after changing a dependency, regenerate `requirements.txt` with the command at
its top.

## Dependencies

The exact versions are pinned in `uv.lock` and `requirements.txt`.

| What | Needed for |
|---|---|
| Python 3.14 | Everything. The `qweiry` package itself uses only the standard library, including `sqlite3` for the databases. |
| uv | Installing and running (`uv sync`, `uv run`). Optional: pip with `requirements.txt` works too. |
| matplotlib | The report's plot (`plots` group). |
| pytest, ruff, jupyter | Tests, lint and notebooks (`dev` group). |
| duckdb, polars, python-dotenv, pyyaml | The exploratory notebooks only (`notebooks` group). |
| Ollama with `qwen3:8b` | New model runs only. The tracked results, the report and the replay need no model. |
| Internet access | The first download of each benchmark into `data/`. The report and the replay work without it. |

## Data

Benchmarks download into `data/`, which is gitignored (`data/bird`, `data/spider1`,
`data/spider2`, which also holds the Spider 2 DBT data and is the root for `spider2_lite`). Each loader verifies a pinned sha256 before it extracts anything.

```python
import qweiry
from qweiry import bird

bird.download()              # fetch, verify, extract; does nothing if already there
ds = qweiry.load("bird")     # or "spider1", "spider2_lite"; reads disk, never the network
ds.questions[0].uid          # "bird:0": <benchmark>:<native id>, unique across benchmarks
```

Spider 1's download goes through an undocumented Google Drive confirmation step. If it stops
working, the error says which file to save by hand and what its sha256 must be.

## Gold cache and variants

The gold cache runs every gold query once and stores its rows; the variants are built from it. Both are written to
`data/` (`data/gold/<benchmark>.jsonl`, `data/variants/<benchmark>.jsonl`), and a rebuild skips what is already stored.

```python
from qweiry.descriptions import load_descriptions
from qweiry.gold import build_gold
from qweiry.variants import build_variants

build_gold(ds, timeout_s=30)                                            # counts of ok, timeout and error
build_variants(ds, timeout_s=30, descriptions=load_descriptions())      # BIRD; counts of each outcome
```

`build_variants` makes an untouched and a destructive variant per question and applies each one with
`apply_variant` before keeping it. `verified` is never set by code: each destructive variant needs a manual review (D9).

## Running the pilot

The full guide, including setting up a new machine and how to do the review, is [`docs/pilot.md`](docs/pilot.md);
what each test run found is in [`docs/pilot-runs.md`](docs/pilot-runs.md).

**See the results without BIRD or Ollama.** The finished runs are tracked in `pilot/bird/results/`, with the gold rows
of their questions, so after `uv sync` each of these rebuilds a report and its plot in a few seconds:

```sh
uv run python -m qweiry.pilot report --shipped --tag final  # the final run: writes results/pilot-report-final.md and .png
uv run python -m qweiry.pilot report --shipped --tag cpu    # the pilot's CPU run: results/pilot-report-cpu.md and .png
```

The pilot is 20 BIRD questions, each as an untouched and a destructive variant (plus a misleading one for the one
question where the review found a sentence that misleads), in the three agent settings and two prompt phrasings, on
qwen3:8b through a local Ollama with thinking on (D4, D12, D30). Its exact inputs are tracked in `pilot/bird/`. New
results go to `results/` and the review files to `data/variants/`, both gitignored. Prefix each command with
`QWEIRY_DATA_DIR=...` in a worktree (see below).

1. **Review the questions.** Fill in the two lines under each question in `data/variants/bird-pilot-review.md`
   (destructive verdict, misleading pick); each question carries an automatic *pre-screen* line with leads to check.
   Then apply it; rejected questions get a new sheet to review the same way: `uv run python -m qweiry.pilot review`
2. **Test run.** `--tag` keeps a test apart from the pilot, for example one question in every setting:
   `uv run python -m qweiry.pilot run --setting all --phrasing all --only bird:1473 --tag short`
3. **Run the pilot.** It refuses to start while a variant is missing or a destructive one is not verified, and a
   stopped run picks up where it left off: `uv run python -m qweiry.pilot run --setting all --phrasing all`
4. **Report:** `uv run python -m qweiry.pilot report` writes `results/pilot-report.md` and the tradeoff plot
   (`--tag` for a test run). `uv run python -m qweiry.pilot ship --tag <tag>` copies finished runs into `pilot/bird/`.
5. **Label the refusals blind (D15):** `uv run python -m qweiry.pilot labels` writes the two labelling sheets; each
   person fills in their own, then `uv run python -m qweiry.pilot agreement` prints the agreement and Cohen's kappa,
   with each other and with the rule.
6. **Grow the sample** for a bigger run: `uv run python -m qweiry.pilot extend --to 100` adds questions and writes a
   review sheet for them.
7. **The final run** splits the questions between two machines with `--part 1/2` and `--part 2/2` on one frozen commit;
   `report --tag final` reads both halves and adds 95% intervals and the paired comparisons of the
   [analysis plan](docs/analysis-plan.md). Steps: [`docs/pilot.md`](docs/pilot.md#5-the-final-run).

The full pilot (246 items) took about 10 hours, on a CPU and on a laptop GPU with 6 GB alike (2026-11-22 and
2026-11-24): about 2 minutes per model call.

**Git worktrees:** `data/` exists only in the main checkout. In a worktree, point the loaders
at it with `QWEIRY_DATA_DIR=/path/to/main/checkout/data`.

## Replaying items

`qweiry.replay` shows finished items from the tracked runs as readable conversations, with no model call. Each one
shows the question, what the variant removed, the tables that changed, each reply and what the database said, the
outcome and the right answer. It reads `pilot/bird/`, so it needs no download and no Ollama.

```sh
uv run python -c "from qweiry import bird; bird.download()"  # once, optional: lets the replay show the rows
uv run python -m qweiry.replay --list                    # every question's outcomes, to pick items
uv run python -m qweiry.replay bird:100                  # column removed, "answer or refuse" setting
uv run python -m qweiry.replay bird:100 --condition all --setting all
uv run python -m qweiry.replay bird:2 --condition untouched --setting answer-refuse-or-clarify --thinking
```

The records keep a fingerprint of the rows a query returned, not the rows. When the BIRD databases are downloaded,
the replay runs the query again, with the same columns hidden, to show the rows. It shows them only if the
fingerprint still matches the record; otherwise, or without the data, it shows the row count. `--tag` picks other
tracked runs (default `final`), and `--thinking` adds the model's thinking.

## Adding a benchmark

Each benchmark is a `Benchmark` subclass in `src/qweiry/`. The base class's `load()` guarantees what every benchmark
shares: `uid = <benchmark>:<native id>`, no repeated uid, and a `.sqlite` file for every database a question names
(all missing ones are reported at once). A new benchmark writes `download()` and three small hooks, `_records`,
`_fields` and `_databases`, then registers itself in `loaders.py`. The fetch, verify and extract steps are shared
helpers in `download.py`. The full contract, how the three current benchmarks differ and a checklist are in
[`docs/loaders.md`](docs/loaders.md).

## Layout

| Path | What |
|---|---|
| `src/qweiry/` | **Data:** `benchmark.py` (the `Benchmark` base class: shared load rules, three hooks per benchmark), `bird.py`, `spider1.py`, `spider2_lite.py` (one subclass each), `download.py` (fetch, verify, extract), `models.py` (`Question`, `Dataset`), `paths.py`, `database.py` (`Database`: schema and read-only `run_sql`), `gold.py` (gold cache), `descriptions.py` (BIRD column descriptions). **Variants:** `variants.py` (record, column picker, answerability check, builder), `ops.py` (the five ops), `agent_view.py` (`apply_variant`), `naming.py` (does a text name a column). **Harness:** `prompt.py` (`PromptTemplate`, reply validation), `model_client.py` (Ollama and fake clients), `runner.py` (the loop), `results.py` (JSONL results and debug log), `pilot.py` (sample, review sheet, pilot commands), `replay.py` (finished items as readable conversations). **Scoring:** `rows.py` (BIRD's row comparison), `scoring.py` (outcomes and metrics), `report.py` (pilot report, tradeoff plot, blind labelling), `prescreen.py` (leak hints for the review). Shared: `jsonl.py` |
| `pilot/bird/` | Tracked pilot inputs and outputs: the sample, its variants, finished runs with their gold rows, the shared labelling sheet |
| `tests/` | Offline tests built on tiny fixtures; real-data checks are marked `slow` |
| `notebooks/` | Exploratory notebooks, one folder per author |
| `docs/` | Task list, decisions, schedule, the pilot guide and run log, meeting notes |
| `submission/` | What we hand in for CSYE 7380: the report, the slides and a README with the code link. The scripts that built them are in [`docs/submission/`](docs/submission/README.md) |

## Data sources and credits

| Source | Where it comes from | Used for |
|---|---|---|
| BIRD dev | [bird-bench.github.io](https://bird-bench.github.io); Li et al., "Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale Database Grounded Text-to-SQLs", NeurIPS 2023. Licensed CC BY-SA 4.0. | Every result in the report and slides |
| Spider 1 dev | [yale-lily.github.io/spider](https://yale-lily.github.io/spider); Yu et al., "Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task", EMNLP 2018 | Loader only, not in the results |
| Spider 2.0-lite | [github.com/xlang-ai/Spider2](https://github.com/xlang-ai/Spider2); Lei et al., "Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL Workflows", ICLR 2025 | Loader only, not in the results |
| qwen3:8b | The Qwen team's Qwen3 model, run through [Ollama](https://ollama.com) | The agent in every run |

Commits made with AI assistance carry a co-author line.
