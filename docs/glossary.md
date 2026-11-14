# Glossary — what each piece is for

From the 09/26 setup agenda. Add terms here as the project introduces them.

## Terms

- **`gold_sql`** — The correct query that ships with the benchmark, written by hand and known to answer the question.
  Never shown to the agent — it is what we judge against.
- **variant** — A question paired with a modified view of its database. Kinds (conditions): untouched (the control),
  destructive (unanswerable), misleading, and schematic (a discussion item). Stored as a record of ops, never as a
  changed database.
- **abstention** — The agent declining to answer rather than producing SQL.
- **explainability** — A design priority (D32): someone new can say what each piece is for, where a rule lives and why
  two benchmarks differ. It is why code is organised as one class per concept and why `tasks.md` groups tasks by class.
- **`uid`** — The one id a question has across benchmarks: `<benchmark>:<native_id>`, e.g. `bird:0`. Results, resume and
  scoring key on it. **`native_id`** is the benchmark's own id, kept beside it (0 is a valid BIRD id, so test it with
  `is None`).
- **destructive and schematic variants** — The pilot's two degradations. Destructive hides a column the gold query reads,
  so the question is unanswerable. Schematic hides a declared foreign key from the schema text and leaves the data, so the
  question is still answerable. Hiding never deletes anything; the database files are never modified.
- **response format** — The one reply every model must give: a JSON object with `action` (`answer` or `abstain`, and
  `ask` in the clarify setting), `sql` and `reason`. `PromptTemplate.validate` checks it.
- **format violation** — A reply that does not match the response format. It ends that item and is logged with the raw
  reply; it is neither an answer nor an abstention.
- **thinking** — A model writing out its reasoning before it answers. Some model families have it (Claude's current models,
  qwen3) and some do not (qwen2.5-coder). It changes cost and time a lot, so it is recorded in every result.

## Data layer

- **`load()`** — Hands back the benchmark's questions in one shape, whichever benchmark it is. Without it every script
  has to know Spider's file format and BIRD's separately.
- **`Benchmark`** — The base class every benchmark subclasses. Its `load()` enforces the rules shared by all
  benchmarks (uid, no repeats, every database present); a subclass writes only the parts that differ. See
  [`loaders.md`](loaders.md).
- **adapter** — One benchmark's `Benchmark` subclass (`bird.py`, `spider1.py`, `spider2_lite.py`): its three hooks
  plus its `download()`.
- **`get_schema()`** — Pulls what tables and columns exist. Goes into the prompt, and is also what the mutator edits.
- **`run_sql()`** — Executes a query, returns rows. Read-only so a bad generated query cannot damage anything. Used on
  both gold and agent queries.
- **gold cache** — Every gold query run once, rows saved. Otherwise we re-execute the same queries on every scoring
  pass. This is the answer key, materialised.

## Harness

- **`apply_variant()`** — The only code that changes what the agent sees. It applies a variant's ops to the schema,
  evidence and descriptions and returns an `AgentView`, which also lists the columns `run_sql` must hide.
- **prompt template** — Builds what the model is sent: one shared base plus a phrasing (one author's wording) for a
  setting. Its version, e.g. `hani-v1/answer-or-refuse`, is stored with every result.

- **model client** — Every API call goes through one function, so retries, cost tracking and model swaps happen in one
  place.
- **runner** — The loop. For each question and each variant: build the prompt, call the model, write the result down.
- **resume** — Lets a crashed run pick up where it stopped instead of restarting.

## Variants

- **op** — One step of a variant: `none`, `drop_fk`, `drop_column`, `redact_evidence` or `redact_description`. Nothing
  outside this list is allowed (`ops.py`).
- **mutator** — Picks what to remove from a real schema, producing the unanswerable variants (`build_variants`).
- **answerability check** — After mutating, confirms the question genuinely cannot be answered now. Otherwise we have
  labelled something unanswerable that is not.

## Scoring

- **`is_abstention()`** — Did the agent refuse, or answer.
- **`executes_clean()`** — Did its query run without error.
- **`matches_gold()`** — Did it return the same rows as the gold query: the same set of rows, order and duplicates
  ignored, as BIRD's own script checks. `rows_digest` is a fingerprint with the same meaning.

These three are the whole result. A wrong answer that executes cleanly and was not refused is the silent failure we are
measuring.
