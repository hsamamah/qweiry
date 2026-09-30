# docs

Reference material for the project. Nothing here is original work except the
meeting agenda.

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

- `qweiry-setup-meeting-agenda.docx` — the Sep 26 2026 setup meeting: schedule,
  open decisions, draft task list, glossary. Committed as the t=0 record.
