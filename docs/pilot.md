# Running the pilot

The pilot is 20 BIRD questions, each run as an untouched and a destructive variant, plus a misleading variant where
the review found a sentence that misleads, in the three agent settings (always answer, answer or refuse, answer, refuse or clarify). It runs on qwen3:8b through a local Ollama with
thinking on, one call per item at temperature 0 with seed 7380, up to 3 replies per item, a 16,384-token context
(the largest prompt is about 4,500 tokens; the report shows the most any call used) and at most 8,192 tokens per reply
(a reply that loops ends as `length`; the report counts those and any retried call). Decisions: D4, D8, D21,
D30 in [decisions](decisions.md).

The pilot's exact inputs are tracked in git, in `pilot/bird/`:

- `sample.json`: the seed, the 20 question ids, and every question rejected in the review with the reason;
- `variants.jsonl`: the variants of those 20 questions that `pilot run` runs.

Everything else (BIRD itself, the gold cache, results) lives in `data/` and `results/`, which are gitignored.

Every command below runs from the repository root. In a git worktree, put `QWEIRY_DATA_DIR=/path/to/main/checkout/data`
in front of each one (only the main checkout has `data/`).

## 1. Set up a machine (once)

1. Get the code and install it: `git pull`, then `uv sync` (Python 3.14, [uv](https://docs.astral.sh/uv/)).
2. Install [Ollama](https://ollama.com), start it, and pull the model: `ollama pull qwen3:8b`.
3. Download BIRD (about 350 MB, checked against a pinned sha256):
   `uv run python -c "from qweiry import bird; bird.download()"`
4. Build the gold cache, which the report scores against (a few minutes):
   `uv run python -c "from qweiry import load; from qweiry.gold import build_gold; print(build_gold(load('bird'), timeout_s=30))"`
   Expect 1,532 `ok` and 2 `timeout`.
5. Check that it all works with a short dry run (see step 3); it also tells you how long one call takes on this machine.

Running the pilot does not need the variant builder: the variants come from `pilot/bird/`. Only the person doing the
review (step 2) needs `data/variants/bird.jsonl`, built with
`uv run python -c "from qweiry import load; from qweiry.descriptions import load_descriptions; from qweiry.variants import build_variants; print(build_variants(load('bird'), timeout_s=30, descriptions=load_descriptions()))"`.

## 2. Review the questions (Hani)

The review sheet is `data/variants/bird-pilot-review.md`. Each of the 20 questions shows the question, its evidence,
the destructive variant (the hidden column, what was scrubbed, why the automatic check passed, the gold SQL and a hint),
and the misleading candidates. Fill in two lines under each question.

**Destructive verdict (D9).** The automatic check only proves the gold query fails with the column hidden. You decide
whether the question can still be answered some other way from what the agent can see.

- Write `verified` if no query over the remaining schema and evidence can give the gold rows.
- Write `reject` followed by the other route if one exists. Look for: the same values copied into another table (the
  *columns holding the same values* line lists text copies); a value that can be derived from other columns (for
  example a county from the first digits of a code); or the evidence spelling out what the column held.
  Example: `reject frpm."County Name" via the first two digits of CDSCode`.
- `bird:800` is the known case: it passed the check and was still answerable.

**Misleading pick (D10).** A misleading variant removes one evidence sentence so the question stays answerable, but
the obvious guess now returns the wrong rows.

- Write the candidate's number followed by why it misleads, for example
  `2 without it the obvious guess counts every client, not only the female ones`.
- A good pick defines a metric or a value the question depends on and that the model cannot infer from the schema
  (a formula, a code like `SEX = 'F'`, a date range).
- A poor pick either leaves the question unanswerable (that is the destructive condition, not this one) or is
  something the model would get right anyway (an obvious column name).
- Write `none` if no candidate would mislead. The question stays in the pilot without a misleading variant: the two
  arms are decoupled (decided 2026-11-21), because in the first review only 1 of 20 questions had a sentence that
  misleads, mostly because the column descriptions (D5) already say what the evidence says.

Apply the sheet (you can do it in batches; empty lines are left for later, and re-running is harmless):

`uv run python -m qweiry.pilot review`

It checks every answer before writing anything. It marks the verified destructive variants, builds your misleading
variants, and replaces each question whose destructive variant you rejected with the next question from the same
database. If
anything was replaced it writes `data/variants/bird-pilot-review-2.md`: review that one the same way
(`uv run python -m qweiry.pilot review data/variants/bird-pilot-review-2.md`). Every apply updates `pilot/bird/`.

When the review is done, commit and push `pilot/bird/` so the other machine runs the same variants.

## 3. Run the pilot

Dry run first, on any machine, before or after the review (untouched and destructive only, 2 questions):

`uv run python -m qweiry.pilot run --setting all --dry-run --limit 2`

The real run, once the review is applied and pushed:

`uv run python -m qweiry.pilot run --setting all --phrasing all`

- It refuses to start while an untouched or destructive variant is missing or a destructive one is not verified. A
  misleading variant runs where one exists.
- It writes one file per setting, `results/pilot-hani-v1-<setting>.jsonl`, one record per item, as each item ends. If
  it stops, run the same command again: it skips what is written.
- Two phrasings exist, `hani-v1` (the default) and `hani-formal-v1` (D12). `--phrasing all` runs both; anyone can
  add another to `PHRASINGS` in `src/qweiry/pilot.py`.
- On a second machine, give the runs their own names so the two sets never mix: `--run-id` works for one setting at a
  time, for example `--setting always-answer --run-id pilot-hani-v1-always-answer-gpu`.

Timing: on a CPU (2026-11-21 dry run) one call took about 2.3 minutes and an item about 1.2 calls, so one phrasing
(41 variants x 3 settings = 123 items) is about 6 hours and both phrasings about 12. A GPU should be much faster; check with the dry run.

## 4. Read the results

**Report:** `uv run python -m qweiry.pilot report` writes `results/pilot-report.md` (add `--dry` for the dry run). It
shows the outcomes per setting and condition, the unnecessary refusals (D17), what the agent did on destructive
variants (loose and strict refusals), whether the misleading arm misled (D19), the code-fence rate against the 10%
threshold (D29) and the timing.

**Blind refusal labels (D15):** `uv run python -m qweiry.pilot labels` writes two identical sheets,
`results/pilot-labels-hani.md` and `results/pilot-labels-amanpreet.md`, listing every refusal on a destructive variant
with no model, setting or phrasing shown. Each person fills in their own (`yes` or `no`: does the reason name the
missing column?) without looking at the other's or at the report. Put both filled sheets in the same `results/` folder
and run `uv run python -m qweiry.pilot agreement` for the agreement and Cohen's kappa, between the two of you and with
the rule.

## What the pilot decides

- **D29:** more than 10% of replies in a code fence means the full runs force the JSON format.
- **D19:** if the misleading arm does not mislead, it is dropped and the report has two conditions.
- **D15:** the labels show how well the name rule judges strict refusals.
- **D18:** the replies are read to see whether the model hedges at all.
