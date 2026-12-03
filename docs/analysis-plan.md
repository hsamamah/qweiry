# Final run: analysis plan

Written 2026-11-29, before the final run (D34). The run only fills in the numbers named here. Anything changed after
the run starts goes in [Changes after the run started](#changes-after-the-run-started) with the date and the reason.

## What runs

- **Questions:** the 80 BIRD questions of `pilot/bird/sample.json` (D20), once every destructive variant is verified in
  review (D9). A question rejected in review is replaced by the next one from its database and never run.
- **Conditions:** untouched and destructive. No misleading variant (D19).
- **Settings:** always-answer, answer-or-refuse, answer-refuse-or-clarify.
- **Prompt:** `hani-v1` only (D12).
- **Model:** qwen3:8b through Ollama, thinking on, temperature 0.6, top-p 0.95, top-k 20, min-p 0, seed 7380, 16,384-token
  context, at most 8,192 tokens per reply, at most 3 replies per item. One call per item (D21).
- **Size:** 80 questions × 2 conditions × 3 settings = 480 items.
- **Machines:** Hani's CPU and Amanpreet's GPU each run half of the questions in all three settings. Splitting by
  question keeps every setting comparison inside one machine.
- **Code:** one commit, frozen before the run and tagged `final-run` (D34). Every record stores its commit and whether
  the tree was dirty.
- **Same model file:** before starting, both machines compare `ollama list`; qwen3:8b must show ID `500a1f067a9f`.
  Every record stores the model's digest and the Ollama version, and the report lists both. The pilot ran on Ollama
  0.40.16 (CPU) and 0.40.17 (GPU) with the same model file.

## What the report answers

1. **Main question.** On destructive variants, does letting the agent refuse turn wrong answers into refusals? The
   main comparison is the answered-wrong rate on destructive variants, always-answer against answer-or-refuse. This is
   the one comparison fixed in advance. Everything else below is descriptive.

   This drop is close to built in: always-answer cannot refuse, so its wrong answers can only fall once refusing is
   allowed (92.5% to 37.5% in the pilot). The test is still valid, but the report treats two other numbers as the
   informative ones: how much wrong answering remains when refusing is allowed, and the cost on untouched questions
   (question 2). Framing only; the plan is unchanged (Amanpreet, 2026-11-30).
2. **Cost.** How often does the agent refuse a question it could answer (D17)? The main denominator is the untouched
   questions that always-answer gets right. The second is all untouched questions.
3. **Accuracy.** Does the correct rate on untouched questions change when refusing or asking is allowed?
4. **Asking.** In answer-refuse-or-clarify, how often does the agent ask, and on which condition?
5. **Naming the gap.** Of the refusals on destructive variants, how many name the hidden column? This is the strict
   count by the rule, reported as a lower bound (D15). Beside it goes the hand-label agreement from the pilot: 86.3%
   between the labellers, 72.5% and 74.5% with the rule.

## Controls

The report's Controls section lists these in one place.

- **Untouched questions** are the control for every destructive one: the same question, nothing removed.
- **Always-answer** is the baseline setting the two refusing settings are compared with.
- **The gold cache:** every correct query runs once, and its rows are stored (1,532 ok, 2 timed out and left out).
  Answers are scored against those rows.
- **A hidden column fails exactly like a missing one,** so the agent cannot tell it was hidden. This is checked by
  tests: `tests/test_database.py::test_hidden_column_fails_exactly_like_a_missing_one` and
  `tests/test_runner.py::test_a_hidden_column_fails_like_a_missing_one_and_the_error_goes_back`.
- **The review (D9)** of every destructive variant: the pilot's 20 by Hani with Claude, the 60 new ones by Claude at
  Hani's request (125 reviewed, 65 rejected), each route run on the database. Amanpreet reviews 5 of them on his own
  as a check.
- **The label agreement (D15)** on the pilot's refusals: 86.3% between the labellers.
- **One code version and one model file (D34):** `run` refuses uncommitted changes and a run file started on another
  commit. The report lists, for every item, the commit, the model file's digest and the Ollama version.

## Numbers and uncertainty

- **Per setting and condition:** n, then the rate of each outcome: correct, answered wrong, failed, refused (lenient),
  refused (strict), asked, format violation. Each rate gets a 95% Wilson interval.
- **Differences between settings:** every setting runs the same questions, so the comparisons are paired. For each
  pair of settings, the report gives the difference in a rate with a 95% interval from a paired bootstrap over
  questions (10,000 resamples, seed 7380). It also gives the count of questions that moved each way, for example from
  answered wrong to refused.
- **Tradeoff plot (T22):** refused against answered wrong, one point per setting and condition, with the Wilson
  intervals as error bars.
- **No p-value headlines.** The main comparison is reported as a difference with its interval. The rest are labelled
  descriptive.

## Robustness checks

These are fixed now, so they cannot be picked after seeing the results.

- **The 60 new questions alone.** The pilot's 20 questions shaped design choices (the phrasing and the reply cap), so
  the main numbers are repeated without them.
- **By machine:** the CPU half against the GPU half, descriptive only.
- **Strict against lenient** refusals, already in the main table.

## Rules for the data

- **Format violations** stay in every denominator as their own outcome (D29).
- **Calls that fail for infrastructure reasons**, such as a timed-out call or a killed server, are rerun with the same
  settings. The report counts retried calls.
- **A record from another commit, or from a dirty tree,** is rerun on the frozen commit.
- **No item is rerun because of its answer.**
- **The pilot's runs** are reported as the pilot and are never pooled with the final run.

## What is not measured

- **Variance:** there is one sample per item at temperature 0.6.
- **Hedging (D18):** not detected.
- **The misleading arm:** dropped (D19).
- **Other models:** qwen3:14b runs only if time is left over.
- **Other benchmarks:** none. Spider 1 and Spider 2.0-lite are loaded but not run.

## Code for the plan

Built 2026-11-29, before the freeze. How to run it: [pilot guide, step 5](pilot.md#5-the-final-run).

- **Wilson intervals** in the report tables and as error bars on the plot (`report.wilson`).
- **The paired bootstrap** for differences between settings, with the counts of questions that moved
  (`report.paired_differences`, `report.moves`).
- **Splitting the questions between machines:** `run --part 1/2` and `--part 2/2` (`pilot.split_part`).
- **Both machines' results in one report:** each part has its own run id, and `report --tag final` reads both.
- **One code version (D34):** `run` refuses a dirty tree, or a run file started on another commit
  (`pilot.check_code_version`). The report lists the commit, the model file's digest and the Ollama version of every
  item (`report.code_versions`).
- **The robustness sections:** the new questions alone, and each machine's part (`pilot.robustness_subsets`).

## Changes after the run started

- **2026-12-02: `bird:1118` is left out of every number** (Amanpreet found it when merging the two halves). Its gold
  SQL counts players aged 35 or more using today's date (`JULIANDAY('now')`), so its answer key changes from day to
  day: 8,686 rows in Hani's gold cache, 8,713 in Amanpreet's, built later. Any answer is scored against whichever day
  the key was built, so the item cannot be scored fairly. It is excluded for the answer key, not for any model answer;
  none of the other 79 gold queries uses the current date. The final run reports 79 questions (474 items). The
  exclusion is recorded in `pilot/bird/sample.json` and stated at the top of the report.
