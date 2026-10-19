# Loaders: how a benchmark becomes a `Dataset`

Reference for the data layer in `src/qweiry/`. For usage see the [README](../README.md); for the words used
here see the [glossary](glossary.md).

## The contract

Every benchmark is a subclass of `Benchmark` ([`benchmark.py`](../src/qweiry/benchmark.py)) and offers two calls:

- `download(dest=None) -> Path` fetches, verifies and extracts. It is idempotent and returns the benchmark root.
- `load(root=None) -> Dataset` reads what `download()` left on disk. It never touches the network.

`load()` returns a `Dataset`: `benchmark` (name), `questions` (a list of `Question`) and `databases` (`db_id` to
`.sqlite` path). Both types are frozen dataclasses in [`models.py`](../src/qweiry/models.py).

`qweiry.load("bird")` goes through the registry in [`loaders.py`](../src/qweiry/loaders.py). Each benchmark module
also exposes plain `download()` and `load()` functions, so `bird.download()` works.

## What `load()` guarantees for every benchmark

`Benchmark.load()` is a template method. These rules live in one place, so a new benchmark cannot forget them:

| Rule | Detail |
|---|---|
| uid | `uid = f"{name}:{native_id}"`. Results, resume and scoring key on it. |
| `native_id` | The benchmark's own id, kept beside the uid. Test it with `is None`, never truthiness: 0 is a valid BIRD id. |
| No repeats | A repeated uid raises `ValueError`. |
| Databases exist | Every `db_id` a question names must have a `.sqlite` file. If not, one `MissingDatabase` names **all** missing databases. |
| Gold SQL and evidence | Passed on as shipped, never repaired or normalised. |

## What a benchmark writes

Three hooks, plus `download()`:

| Hook | Job |
|---|---|
| `_records(root)` | Yield `(native_id, raw_record)` in file order. |
| `_fields(native_id, raw, root)` | Turn one raw record into `Question` fields (`db_id`, `question`, `gold_sql`, and optionally `evidence`, `difficulty`). The base class adds `benchmark`, `uid` and `native_id`. |
| `_databases(root, questions)` | Return `db_id -> path` for the databases that exist. The base class reports the ones that don't. |
| `download(dest)` | Fetch, verify, extract. Not templated, because the three sources differ too much (below). |

## How the three differ

| | BIRD dev | Spider 1 dev | Spider 2.0-lite (local) |
|---|---|---|---|
| Source | zip containing a nested zip | Google Drive zip, partly extracted | GitHub tar.gz plus a Drive zip |
| `native_id` | `question_id` (equals the row index of `dev.json`) | row index in `dev.json`; no id ships | `instance_id` (`local<digits>`) |
| Gold SQL | `SQL` in the record | `query` in the record | one file per task; some tasks have none, so `gold_sql=None` |
| `evidence` | in the record | always `None` | text of the external-knowledge document, if the task names one |
| `difficulty` | in the record | always `None` | always `None` |
| Databases | every `.sqlite` under `dev_databases/` | built from the `db_id`s in `dev.json` | flat `spider2-localdb/`, names matched with case and `-`/`_` folded |
| Default root | `data/bird` | `data/spider1` | `data/spider2` (see below) |
| "Already extracted?" | `dev.json` parses and every database it names exists | `load()` succeeds and the files exist | marker file keyed to the pinned sha256 |
| Bad cached archive | raises `ChecksumMismatch` | silently refetched | raises `ChecksumMismatch`; delete the file to refetch |

Spider 1's ids (the row index) and BIRD's (equal to the row index) cannot detect a reordered file.

**Spider 2.0-lite's root.** `Spider2Lite.dirname = "spider2"`, because the whole Spider 2 family, including the DBT
data, lives in `data/spider2`. For every other benchmark the directory is the benchmark's name. Set `dirname` only for
a reason like this one, and comment it.

## Shared download helpers

[`download.py`](../src/qweiry/download.py) holds the pieces the three `download()` methods have in common, as plain
functions:

| Function | Use |
|---|---|
| `stream(url, dest, timeout=None)` | Copy a URL to a file as is. The caller owns atomicity. |
| `fetch(url, dest)` | `stream` through `<dest>.part`, cleaned up on failure, so no partial file has the final name. |
| `drive_url(file_id)` | Public Google Drive URL with `confirm=t`, which skips the virus-scan page. |
| `swap_in(staged, dest)` | Replace `dest` with a finished tree. Extract to a sibling first, so a killed run never leaves a half-written tree and an old tree goes only once its successor is complete. |
| `extract_all(archive, dest)` | Extract a `.zip` or `.tar.gz`, skipping macOS cruft. |
| `sha256_of`, `verify_sha256` | Hash a file, or raise `ChecksumMismatch`. |
| `is_macos_cruft(name)` | True for `__MACOSX/`, `._*` and `.DS_Store` entries. |

None of the three benchmarks publishes a checksum, so each module pins the sha256 of the copy this project profiled. The hash is
checked before anything is extracted.

## Adding a benchmark

1. Write `src/qweiry/<name>.py` with module constants (`BENCHMARK`, URL, pinned sha256 and size) and a `Benchmark`
   subclass with `name = BENCHMARK`.
2. Implement `download()` from the helpers above, and the three hooks.
3. End the module with `_x = Cls(); download = _x.download; load = _x.load` so the module-level calls work.
4. Register the class in `loaders.py` (the `_BENCHMARKS` dict).
5. Tests: build a tiny fixture archive and cover download, idempotence, a bad checksum, load, and the quirks that are
   particular to the benchmark. Real-data checks are marked `slow`. The shared rules in the table above are already
   covered by [`tests/test_benchmark.py`](../tests/test_benchmark.py); don't repeat them.
6. Add a column to the comparison table above.

## History

Decisions: [D31](decisions.md) (this structure) and [D32](decisions.md) (explainability is a priority, the reason
for it).

The three loaders were refactored onto `Benchmark` on 2026-10-19 (branch `refactor/benchmark-base`). Output was
checked to be unchanged: the same 1534, 1034 and 135 questions, with every field and every database path identical to
the previous implementation. Behaviour that did change:

- Spider 1 now reports every missing database at once, as the other two did.
- Missing-database errors list database names only. Spider 2.0-lite's used to add the task ids.
- `fetch` removes its `.part` file on failure; BIRD's old download left it behind.
