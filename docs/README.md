# docs

Reference material for the project, plus our own planning documents (see
[Own documents](#own-documents)).

## Reading (not committed)

The two papers below are **not** in this repository. Both are open-access and
have permanent arXiv identifiers, so fetch them directly:

```sh
# BIRD — arXiv:2305.03111
curl -L -o BIRDPaper.pdf https://arxiv.org/pdf/2305.03111

# Spider 2.0 — arXiv:2411.07763
curl -L -o SPider2Paper.pdf https://arxiv.org/pdf/2411.07763
```

They are gitignored via `docs/*.pdf` so that 6 MB of third-party PDFs does not
become permanent repository history.

### BIRD

*Can LLM Already Serve as A Database Interface? A BIg Bench for Large-Scale
Database Grounded Text-to-SQLs*
Jinyang Li, Binyuan Hui, Ge Qu, et al. — NeurIPS 2023 Datasets & Benchmarks Track.
<https://arxiv.org/abs/2305.03111>

Relevant because it supplies the `gold_sql`/evidence structure and the
value-grounding challenge our loader has to reproduce. Scale to plan around:
12,751 text-to-SQL pairs, 95 databases, 33.4 GB total, 37 professional domains.
Reported execution accuracy: GPT-4 54.89%, human 92.96%.

### Spider 2.0

*Spider 2.0: Evaluating Language Models on Real-World Enterprise Text-to-SQL
Workflows*
Fangyu Lei, Jixuan Chen, Yuxiao Ye, et al. — ICLR 2025.
<https://arxiv.org/abs/2411.07763>

Relevant because it is the reason the Benchmark decision has **account lead
time**: its databases live in BigQuery and Snowflake rather than shipping as
SQLite files. Snowflake access is a signup form; BigQuery needs your own GCP
credentials. 632 problems, databases commonly exceeding 1,000 columns.
Reported success rate: o1-preview 21.3%, against 91.2% on Spider 1.0 and 73.0%
on BIRD.

## Own documents

### Living documents — edited in place

These hold the project's current state. Change a row only after Hani and
Amanpreet agree, in writing (a Teams reply is enough) or at a meeting; git
history keeps what it said before.

- [`decisions.md`](decisions.md) — every open and settled decision (D1, D2, ...).
- [`tasks.md`](tasks.md) — the task list with owners and status (T1, T2, ...).
- [`schedule.md`](schedule.md) — weeks and deadlines.
- [`glossary.md`](glossary.md) — what each piece is for.

### Reference — edited with the code

- [`pilot.md`](pilot.md) — how to set up a machine, review the questions, run the pilot and read the results.
- [`loaders.md`](loaders.md) — how a benchmark becomes a `Dataset`: the shared rules, what each
  benchmark writes, how the three differ, and how to add one.

### Meetings — one file per meeting

- [`meetings/`](meetings/) — `YYYY-MM-DD.md` each, agenda before and outcomes
  after. Start from [`meetings/_template.md`](meetings/_template.md).

**Routine:**

1. Before a meeting, copy the template to `meetings/YYYY-MM-DD.md`, carry over
   open action items from the previous meeting, and fill in the agenda.
2. After it, fill in the Outcomes section and apply it to `decisions.md` and
   `tasks.md`. Commit the meeting file and those edits together.
3. Need a Word copy? `pandoc docs/meetings/YYYY-MM-DD.md -o agenda.docx`.

### Frozen

- `qweiry-setup-meeting-agenda.docx` — the Sep 26 2026 setup meeting: schedule,
  open decisions, draft task list, glossary. Committed as the t=0 record and
  no longer edited; its content was transcribed into
  [`meetings/2026-09-26.md`](meetings/2026-09-26.md) and the living documents.
