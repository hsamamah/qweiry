# Running the pilot

The pilot is 20 BIRD questions, each run as an untouched and a destructive variant, plus a misleading variant where
the review found a sentence that misleads, in the three agent settings (always answer, answer or refuse, answer, refuse or clarify). It runs on qwen3:8b through a local Ollama with
thinking on, one call per item with seed 7380 and Qwen's recommended sampling (temperature 0.6, top-p 0.95, top-k 20,
min-p 0: Qwen warns that greedy decoding loops in thinking mode), up to 3 replies per item, a 16,384-token context
(the largest prompt is about 4,500 tokens; the report shows the most any call used) and at most 8,192 tokens per reply
(a reply that loops ends as `length`; the report counts those and any retried call). Decisions: D4, D8, D21,
D30 in [decisions](decisions.md).

The pilot's exact inputs are tracked in git, in `pilot/bird/`:

- `sample.json`: the seed, the 20 question ids, and every question rejected in the review with the reason;
- `variants.jsonl`: the variants of those 20 questions that `pilot run` runs;
- `results/` and `gold/bird.jsonl`: finished runs and the gold rows of their questions, so the report rebuilds from
  git alone (see step 4).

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

**Pre-screen.** Each question on a sheet has a *pre-screen* line: other ways found to rebuild the hidden column from its
own table (the hidden text inside another column, as a name in a URL; another column or its first characters
determining it, as a county from the first digits of CDSCode; or two numeric columns combined, as a stored rate). On the
first review it flagged 13 of the 19 rejects and none of the 20 verified variants. It is a lead to check, never a
verdict, and it cannot see stored totals in other tables, rebuilds from several columns, or wrong gold.

**Growing the sample for the bigger run.** `uv run python -m qweiry.pilot extend --to 100` keeps every question in the
sample and adds the next ones one database at a time (same seed), then writes a review sheet for them. New questions no
longer need a misleading candidate sentence (add `--keep-misleading-filter` to keep that rule). Review and apply the
sheet as above; `pilot run` refuses the new questions until their destructive variants are verified. Choose the number
from how long the GPU takes per item.

## 3. Test, then run the pilot

Two tests come before the pilot. Each has its own `--tag`, so its results never mix with the pilot's or each other's;
`report --tag <tag>` writes `results/pilot-report-<tag>.md` for it.

**Short test (Hani, CPU, about 1 hour).** One question, `bird:1473`, the only one with all three variants, in every
setting and both phrasings: 18 items. It checks the harness end to end and gives the time per call.

```
uv run python -m qweiry.pilot run --setting all --phrasing all --only bird:1473 --tag short
uv run python -m qweiry.pilot report --tag short
```

**Long test (Amanpreet, GPU).** The whole pilot, all 20 questions, every setting and both phrasings: 246 items. It
gives the real time on the GPU, shows how often a reply hits the 8,192-token cap, and is a full rehearsal of the
pilot. Before starting, run `ollama ps` while the model is loaded and note how much is on the GPU (qwen3:8b with a
16k context is about 7.4 GB, more than a 6 GB card holds, so part of it runs on the CPU).

```
uv run python -m qweiry.pilot run --setting all --phrasing all --tag gpu
uv run python -m qweiry.pilot report --tag gpu
```

Send back `results/pilot-*-gpu.jsonl`, `results/pilot-report-gpu.md` and the `ollama ps` line. If it stops, run the
same command again: it carries on where it stopped.

On a laptop, close the browser and other large programs first: in the 2026-11-21 dry run the system ran out of memory
and killed Ollama; overnight it happened 15 times, each time recovered by the client's retries (the report counts
retried calls).

The real run, once the review is applied and pushed:

`uv run python -m qweiry.pilot run --setting all --phrasing all`

- It refuses to start while an untouched or destructive variant is missing or a destructive one is not verified. A
  misleading variant runs where one exists.
- It writes one file per setting, `results/pilot-hani-v1-<setting>.jsonl`, one record per item, as each item ends. If
  it stops, run the same command again: it skips what is written.
- Two phrasings exist, `hani-v1` (the default) and `hani-formal-v1` (D12). `--phrasing all` runs both; anyone can
  add another to `PHRASINGS` in `src/qweiry/pilot.py`.
- On a second machine, add `--tag <machine>` so the two sets never mix.

Timing: the full pilot (246 items) took 10.3 hours on Hani's CPU and 10.0 hours on Amanpreet's laptop GPU with 6 GB
(a 6 GB card does not hold the whole model), about 2.2 minutes per call and 1.1 calls per item. A bigger run is split
across machines with `--part` (step 5). What each test run found: [pilot runs](pilot-runs.md).

## 4. Read the results

**Without BIRD or Ollama:** `uv run python -m qweiry.pilot report --shipped --tag cpu` rebuilds the report of the
overnight run from the files tracked in `pilot/bird/`. To add a finished run there, run
`uv run python -m qweiry.pilot ship --tag <tag>` and commit `pilot/bird/`.

**Report:** `uv run python -m qweiry.pilot report` writes `results/pilot-report.md` (add `--dry` for the dry run). It
shows the outcomes per setting and condition, the unnecessary refusals (D17), what the agent did on destructive
variants (loose and strict refusals), the tradeoff plot (refused against answered wrong, one point per setting and
condition, written as a PNG next to the report; T22), whether the misleading arm misled (D19), the code-fence rate against the 10%
threshold (D29) and the timing.

**Blind refusal labels (D15):** `uv run python -m qweiry.pilot labels` writes two identical sheets,
`results/pilot-labels-hani.md` and `results/pilot-labels-amanpreet.md`, listing every refusal on a destructive variant
with no model, setting or phrasing shown. Each person fills in their own (`yes` or `no`: does the reason name the
missing column?) without looking at the other's, the report or `pilot/bird/results/`. Amanpreet's sheet is shared on the
branch as `pilot/bird/labels/pilot-labels-amanpreet.md`: he fills it in, commits and pushes it. The key
(`results/pilot-labels-key.json`, which names each item's setting and the rule's answer) and Hani's sheet stay in
`results/` on Hani's machine until both are filled. Then run `uv run python -m qweiry.pilot agreement` for the agreement
and Cohen's kappa, between the two of you and with the rule.

## 5. The final run

80 questions, untouched and destructive, in the three settings, with `hani-v1` only (D12, D20): 480 items, split
between the two machines by question. The numbers the report gives were fixed before the run in the
[analysis plan](analysis-plan.md).

1. **Freeze the code (D34).** Once the review is applied and merged into main, the merge commit is the frozen one, tagged
   `final-run`. On each machine: `git pull`, then `git checkout final-run`. The run refuses a working tree with
   uncommitted changes (`results/` and `data/` are gitignored, so they never count), and refuses to carry on a run file
   started on another commit.
2. **Check the model.** Run `ollama list` on both machines: qwen3:8b must show the same ID, `500a1f067a9f`. If it
   does not, stop and compare before running.
3. **Free the memory.** Close the browser, Teams and anything else large: qwen3:8b with a 16k context needs about 8 GB.
   On 2026-11-25 a call on a busy laptop generated 0.5 tokens a second instead of about 9 and timed out.
4. **Run your half.** `--part` gives each machine every second question, so each half has pilot and new questions from
   every database. `--conditions` leaves out the misleading arm (D19).

   ```
   # Hani (CPU)
   uv run python -m qweiry.pilot run --setting all --conditions untouched,destructive --tag final --part 1/2
   # Amanpreet (GPU)
   uv run python -m qweiry.pilot run --setting all --conditions untouched,destructive --tag final --part 2/2
   ```

   About 240 items each, about 10 hours. If it stops, run the same command again: it carries on where it stopped.
5. **Share it.** `ship` copies the gold rows of every question in the sample, so build the full gold cache first if
   you have not (step 1.4): a cache built before `extend` holds only the pilot's questions (Amanpreet, 2026-12-02).
   Then `uv run python -m qweiry.pilot ship --tag final`, then commit `pilot/bird/` on a branch and push it.
   The two halves have different file names (`...-final-part1of2.jsonl`, `...-final-part2of2.jsonl`), so they never
   conflict.
6. **Report.** `uv run python -m qweiry.pilot report --shipped --tag final` reads both halves together. Besides the
   pilot report's sections it gives each rate's 95% Wilson interval, the settings compared question by question (the
   main comparison marked), the new questions alone, each machine's half, and the commit, model file and Ollama version every item ran on.

What may be rerun, and what never is, is in the analysis plan's *Rules for the data*.

## What the pilot decides

- **D29:** more than 10% of replies in a code fence means the full runs force the JSON format.
- **D19:** if the misleading arm does not mislead, it is dropped and the report has two conditions.
- **D15:** the labels show how well the name rule judges strict refusals.
- **D18:** the replies are read to see whether the model hedges at all.
