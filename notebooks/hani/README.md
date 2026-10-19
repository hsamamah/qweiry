# Notebooks

Six notebooks measure the benchmark data and run a small degradation probe. Each is rendered with its outputs, so you can
read the findings without running anything.

| # | Notebook | What it answers | Inputs | Feeds |
|---|---|---|---|---|
| 01 | `01-bird-data-profile.ipynb` | What BIRD dev contains: questions, evidence, descriptions, declared keys, join usage. | `data/bird` (fetched and verified by `qweiry.bird.download()`) | 03 and 04 read its rendered findings |
| 02 | `02-degradation-probe.ipynb` | First run of the probe: how `qwen2.5-coder:7b` replies to untouched, schematic (foreign key hidden) and destructive (column hidden) versions of 20 BIRD questions. | `data/bird`; the saved run `results/probe-20261014T171703Z.jsonl` | 06 compares itself with this run |
| 03 | `03-spider2-lite-profile.ipynb` | The same profile for Spider 2.0-lite, with BIRD's figures beside it. | `data/spider2`; 01's rendered findings | 04 reads its rendered findings |
| 04 | `04-spider2-dbt-profile.ipynb` | What Spider 2.0-DBT contains and what its dbt metadata covers. | `data/spider2` (including the DBT start databases); 01's and 03's rendered findings | nothing |
| 05 | `05-loader-check.ipynb` | An independent check of the three loaders and the results logger on the real data. | `data/bird`, `data/spider1`, `data/spider2` | nothing |
| 06 | `06-degradation-probe-qwen3-8b.ipynb` | Second run of the probe: the same protocol with `qwen3:8b`, compared with run 1. | `data/bird`; the saved runs `results/probe-20261018T225404Z.jsonl` and `results/probe-20261014T171703Z.jsonl` | nothing |

## Order and relationships

- 01 feeds 03 and 04, which read 01's saved findings from `01-bird-data-profile.ipynb`. 03 feeds 04 the same way. Run (or
  re-render) 01, 03, 04 in that order so each reads current findings.
- 02 feeds 06: 06 re-reads run 1 from `results/` and compares its own run with it.
- 05 is independent of the others.

## What each needs

- **`data/`** for every notebook. The loaders download it: see the repository `README.md`, or call
  `qweiry.bird.download()` (and the `spider1` and `spider2_lite` equivalents). Every download is checked against a pinned
  sha256 before anything is extracted. `data/` is gitignored.
- **Ollama and the models** only for a fresh run of 02 or 06 (`RESUME_RUN_ID = None`). Re-rendering needs no model.
- **The `results/*.jsonl` files** for re-rendering 02 and 06. They are gitignored, so a fresh clone does not have them.
  Without them, 02 and 06 stop with a clear error at the top unless `RESUME_RUN_ID = None`, which starts a fresh run
  (needs Ollama and the model, and produces new numbers, not these). With the results present but `data/` missing, they
  stop and say to download first.
- The abstention labels and gold-quality notes in 02 and 06 are judgement, not measurement; each notebook's *Provenance*
  paragraph says who assigned them.

## Disk and time

Measured on this machine, so treat as a guide:

| Path | Size |
|---|---|
| `data/bird` | 1.5 GB extracted, plus 0.7 GB of archives beside it |
| `data/spider1` | 0.3 GB |
| `data/spider2` (includes the DBT data) | 6.2 GB |
| Total | about 8.7 GB |

Re-rendering all six notebooks without a model took about 5 to 6 minutes here, with 05 the slowest at about 3 minutes.
That is machine dependent. A first download takes longer and depends on the network.

## Licence

BIRD is licensed CC BY-SA 4.0. Notebooks 01, 02 and 06 print BIRD questions, gold SQL and evidence.

## Terms

See `docs/glossary.md` for the project's terms (uid, variant, abstention, destructive and schematic). The decisions and
tasks cited in the notebooks (D2, D5, D6, D9, D10, D15, D29, T3, T9, T12) are in `docs/decisions.md` and `docs/tasks.md`.
