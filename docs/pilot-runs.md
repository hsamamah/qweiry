# Pilot test runs

What each test run before the pilot found. The results files are in `results/` (gitignored) on the machine that ran
them; `uv run python -m qweiry.pilot report --tag <tag>` rebuilds a report. How to run them: [pilot](pilot.md).

## 2026-11-21 dry runs at temperature 0 (Hani, CPU)

`bird:1473` in every setting and both phrasings (18 items), then `bird:1040`, the largest prompt (stopped after 1 item).
Results in `results/old-dry-temp0/`.

- The harness worked: no format violations, every record complete.
- One reply on `bird:1040` thought for about 12,000 tokens, filled the 16k context (Ollama dropped tokens without an
  error) and hit the 30-minute timeout; the retry answered in 3 minutes. This led to the 8,192-token reply cap and to
  Qwen's recommended sampling (temperature 0.6), recorded under D4 and D21.
- Ollama was killed once for running out of memory; the client's retry recovered.

## 2026-11-21 short test (Hani, CPU, tag `short`)

`bird:1473` in every setting and both phrasings at temperature 0.6: 18 items in 54 minutes.

- No format violations, no reply at the cap, largest context 4,667 tokens.
- Every untouched reply left out the `/ 12` the evidence gives (`AVG(Consumption) / 12`), so all were answered wrong.
  The scorer was checked against gold by hand: the model computes 5519.5, gold is 460.
- About 3 minutes per call with either phrasing.

## 2026-11-21/22 overnight test (Hani, CPU, tag `cpu`)

The whole pilot: 20 questions, 41 variants, 3 settings, 2 phrasings, qwen3:8b at temperature 0.6. 246 items, 273
calls, 10.3 hours (mean call 135 s, median 97 s, 1.11 calls per item). The runs are tracked in `pilot/bird/results/`;
`pilot report --shipped --tag cpu` rebuilds the report.

Outcomes (each cell is one phrasing and setting, 20 questions):

| | untouched correct | destructive answered wrong | destructive refused | of which strict |
|---|---|---|---|---|
| always-answer | 65-70% | 90-95% | 0% | 0% |
| answer-or-refuse | 65-75% | 35-40% | 60-65% | 50-55% |
| answer-refuse-or-clarify | 70-75% | 35% | 65% | 40% |

- The two phrasings gave nearly the same numbers.
- No unnecessary refusals (D17): no untouched question was refused in any setting. One clarifying question, on an
  untouched question.
- D29: 0 of 273 replies in a code fence; 3 (1%) were broken JSON (an extra closing brace, a cut-off object).
- D19: nothing to measure. `bird:1473`, the only misleading variant, was never answered correctly untouched, so there
  is no question where the misleading sentence could have changed a right answer into a wrong one.
- No reply reached the 8,192-token cap; the largest context used was 7,042 tokens (43% of 16,384).

**Memory.** Ollama was killed for running out of memory 15 times, about every 35 minutes. Each time the call was
retried and got through on the client's last attempt, so no item was lost, but only just. The likely cause is
llama-server's prompt cache: just before one kill it held about 6 GB (its limit is 8 GB), on top of the model; after the
restart it was empty. Ollama 0.40 does not expose a setting for that limit. The client now waits about 2 minutes in all
before giving up (6 retries at 2 to 64 s, was 3 at 1 to 4 s).

## 2026-11-22 bigger model (Hani, CPU, tag `cpu-14b`)

The same overnight test with qwen3:14b, started 10:03 and paused at 17:35 with no item written. The model took 12 GB
of the 15 GB, and with the rest of the machine the system was swapping: each call generated about 760 tokens in 30
minutes (about 0.4 tokens a second, against about 9 for qwen3:8b) and hit the client's 30-minute timeout, 15 times in a
row on the first item. qwen3:14b does not run usefully on this machine; it needs the GPU (Amanpreet's long test).

The client also retries a timed-out call, up to 6 times: right for a server that restarts, but here it repeated a call
that could not finish, 3.5 hours per item before the restart loop took over.
