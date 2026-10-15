# qweiry

Does a text-to-SQL agent answer, refuse or ask when the schema it is given has been
degraded? This repository holds the experiment: benchmark loaders (BIRD dev, Spider 1 dev,
Spider 2.0-lite local) and the results log. Decisions, the task list and the schedule are in
[docs/](docs/README.md).

## Setup

Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync                      # dev tools, plus the packages exploratory notebooks use
uv run pytest                # fast, offline tests
uv run pytest -m slow        # also check the real downloaded data (see below)
uv run ruff check src tests && uv run ruff format --check src tests
```

## Data

Benchmarks download into `data/`, which is gitignored (`data/bird`, `data/spider1`,
`data/spider2`). Each loader verifies a pinned sha256 before it extracts anything.

```python
import qweiry
from qweiry import bird

bird.download()              # fetch, verify, extract; does nothing if already there
ds = qweiry.load("bird")     # or "spider1", "spider2_lite"; reads disk, never the network
ds.questions[0].uid          # "bird:0": <benchmark>:<native id>, unique across benchmarks
```

Spider 1's download goes through an undocumented Google Drive confirmation step. If it stops
working, the error says which file to save by hand and what its sha256 must be.

**Git worktrees:** `data/` exists only in the main checkout. In a worktree, point the loaders
at it with `QWEIRY_DATA_DIR=/path/to/main/checkout/data`.

## Layout

| Path | What |
|---|---|
| `src/qweiry/` | `bird.py`, `spider1.py`, `spider2_lite.py` (each with `download()` and `load()`), `download.py` (shared helpers and exceptions), `models.py` (`Question`, `Dataset`), `paths.py`, `results.py` (JSONL results and debug log) |
| `tests/` | Offline tests built on tiny fixtures; real-data checks are marked `slow` |
| `notebooks/` | Exploratory notebooks, one folder per author |
| `docs/` | Task list, decisions, schedule and meeting notes |

BIRD is licensed CC BY-SA 4.0.
