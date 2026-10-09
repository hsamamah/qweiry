# Glossary — what each piece is for

From the 09/26 setup agenda. Add terms here as the project introduces them.

## Terms

- **`gold_sql`** — The correct query that ships with the benchmark, written by hand and known to answer the question.
  Never shown to the agent — it is what we judge against.
- **variant** — A question paired with a modified schema. Three kinds: untouched, unanswerable, misleading.
- **abstention** — The agent declining to answer rather than producing SQL.

## Data layer

- **`load()`** — Hands back the benchmark's questions in one shape, whichever benchmark it is. Without it every script
  has to know Spider's file format and BIRD's separately.
- **adapters** — The per-benchmark translation into that shape. One each, both small.
- **`get_schema()`** — Pulls what tables and columns exist. Goes into the prompt, and is also what the mutator edits.
- **`run_sql()`** — Executes a query, returns rows. Read-only so a bad generated query cannot damage anything. Used on
  both gold and agent queries.
- **gold cache** — Every gold query run once, rows saved. Otherwise we re-execute the same queries on every scoring
  pass. This is the answer key, materialised.

## Harness

- **model client** — Every API call goes through one function, so retries, cost tracking and model swaps happen in one
  place.
- **runner** — The loop. For each question and each variant: build the prompt, call the model, write the result down.
- **resume** — Lets a crashed run pick up where it stopped instead of restarting.

## Variants

- **mutator** — Takes a real schema and removes something, producing the unanswerable variants.
- **answerability check** — After mutating, confirms the question genuinely cannot be answered now. Otherwise we have
  labelled something unanswerable that is not.

## Scoring

- **`is_abstention()`** — Did the agent refuse, or answer.
- **`executes_clean()`** — Did its query run without error.
- **`matches_gold()`** — Did it return the same rows as the gold query.

These three are the whole result. A wrong answer that executes cleanly and was not refused is the silent failure we are
measuring.
