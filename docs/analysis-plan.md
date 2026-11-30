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

## What the report answers

1. **Main question.** On destructive variants, does letting the agent refuse turn wrong answers into refusals? The
   main comparison is the answered-wrong rate on destructive variants, always-answer against answer-or-refuse. This is
   the one comparison fixed in advance. Everything else below is descriptive.
2. **Cost.** How often does the agent refuse a question it could answer (D17)? The main denominator is the untouched
   questions that always-answer gets right. The second is all untouched questions.
3. **Accuracy.** Does the correct rate on untouched questions change when refusing or asking is allowed?
4. **Asking.** In answer-refuse-or-clarify, how often does the agent ask, and on which condition?
5. **Naming the gap.** Of the refusals on destructive variants, how many name the hidden column? This is the strict
   count by the rule, reported as a lower bound (D15). Beside it goes the hand-label agreement from the pilot: 86.3%
   between the labellers, 72.5% and 74.5% with the rule.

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
  (`pilot.check_code_version`). The report lists the commits the items ran on.
- **The robustness sections:** the new questions alone, and each machine's part (`pilot.robustness_subsets`).

## Changes after the run started

None yet.
