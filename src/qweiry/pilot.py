"""The pilot's questions and the sheet a person reviews them on (D9, D10, T17).

The pilot runs 20 BIRD questions, each as an untouched, a destructive and a misleading variant. This module:

* `misleading_candidates` lists the evidence sentences a misleading variant could remove (D10: the evidence that defines
  a metric or a value). It only suggests; Hani picks one per question, and `make_misleading` builds the record.
* `pilot_sample` picks the questions: a seeded round-robin over the databases, among questions that have a destructive
  variant and at least one misleading candidate, so every pilot question has all three conditions.
* `write_review_sheet` writes the Markdown sheet for the manual review (D9: `bird:800` passed the automatic check and
  was still answerable another way). It goes next to the variants file under `data/`, which is gitignored.
"""

from __future__ import annotations

import random
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from qweiry.agent_view import apply_variant
from qweiry.database import Schema, quote_ident
from qweiry.descriptions import Description
from qweiry.models import Dataset, Question
from qweiry.naming import sentences
from qweiry.prompt import ALLOWED_ACTIONS, HANI_V1, PromptTemplate
from qweiry.variants import Variant, variants_path

__all__ = [
    "PHRASINGS",
    "main",
    "make_misleading",
    "misleading_candidates",
    "pilot_sample",
    "pilot_variant_ids",
    "review_sheet_path",
    "write_review_sheet",
]

# A sentence that defines something: "rate = a / b", "male refers to SEX = 'M'", "label '+' means carcinogenic".
_DEFINES = re.compile(r"=|\brefers? to\b|\bmeans?\b|\bstands? for\b", re.IGNORECASE)


def misleading_candidates(q: Question) -> list[str]:
    """Evidence sentences a misleading variant could remove (D10), in evidence order.

    A candidate defines something, occurs exactly once (so it can be removed unambiguously), and is not the only
    sentence: removing the only one would leave "Evidence: none", the hint the destructive builder avoids (D6).
    """
    evidence = q.evidence or ""
    found = sentences(evidence)
    if len(found) < 2:
        return []
    return [s for s in found if _DEFINES.search(s) and evidence.count(s) == 1]


def make_misleading(
    q: Question, schema: Schema, sentence: str, rationale: str
) -> Variant:
    """The misleading variant for `q`: one evidence sentence removed, built by Hani (T17).

    Applied once with `apply_variant`, so a sentence that is not in the evidence raises here and not in a run.
    """
    ops = [{"op": "redact_evidence", "text": sentence}]
    apply_variant(q, schema, ops)
    return Variant(
        variant_id=f"{q.uid}:misleading",
        source_uid=q.uid,
        benchmark=q.benchmark,
        db_id=q.db_id,
        condition="misleading",
        mutation_ops=ops,
        evidence_scrubbed=True,
        rationale=rationale,
        built_by="hani",
    )


def pilot_sample(
    ds: Dataset, variants: dict[str, Variant], n: int = 20, seed: int = 7380
) -> list[str]:
    """`n` question uids, spread over the databases, each with a destructive variant and a misleading candidate.

    Each database's eligible questions are shuffled, the database order is shuffled, and one question is taken from
    each database in turn until there are `n`. The same seed gives the same sample.
    """
    by_db: dict[str, list[str]] = defaultdict(list)
    for q in ds.questions:
        if f"{q.uid}:destructive" in variants and misleading_candidates(q):
            by_db[q.db_id].append(q.uid)
    rng = random.Random(seed)
    dbs = sorted(by_db)
    for db in dbs:
        rng.shuffle(by_db[db])
    rng.shuffle(dbs)
    sample: list[str] = []
    while len(sample) < n and any(by_db.values()):
        for db in dbs:
            if by_db[db] and len(sample) < n:
                sample.append(by_db[db].pop(0))
    return sample


def review_sheet_path(benchmark: str, root: Path | str | None = None) -> Path:
    return variants_path(benchmark, root).with_name(f"{benchmark}-pilot-review.md")


def write_review_sheet(
    ds: Dataset,
    variants: dict[str, Variant],
    uids: list[str],
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
    root: Path | str | None = None,
) -> Path:
    """Write the review sheet for these questions and return its path."""
    questions = {q.uid: q for q in ds.questions}
    out = [
        f"# {ds.benchmark} pilot review\n",
        (
            f"{len(uids)} questions. For each: decide whether the **destructive** variant can still be answered another "
            "way (D9), and **pick one misleading sentence** by its number (D10), or write `none` if no candidate would "
            "mislead. The *columns holding the same values* line is a hint only: other text columns that contain at least "
            "half of the hidden column's distinct text values. A match is not a finding, and no match does not rule out "
            "another route.\n"
        ),
        "| # | uid | db | hidden column | Destructive (verified / reject) | Misleading (number) |",
        "|---|---|---|---|---|---|",
    ]
    for i, uid in enumerate(uids, 1):
        drop = variants[f"{uid}:destructive"].mutation_ops[0]
        out.append(
            f"| {i} | `{uid}` | {questions[uid].db_id} | `{drop['table']}.{drop['column']}` | | |"
        )
    out.append("")
    for i, uid in enumerate(uids, 1):
        q = questions[uid]
        v = variants[f"{uid}:destructive"]
        drop = v.mutation_ops[0]
        table, column = drop["table"], drop["column"]
        own = (descriptions or {}).get(q.db_id, {}).get((table, column))
        evidence_ops = [
            o["text"] for o in v.mutation_ops if o["op"] == "redact_evidence"
        ]
        description_ops = [o for o in v.mutation_ops if o["op"] == "redact_description"]
        out += [
            f"## {i}. `{uid}` ({q.db_id}, {q.difficulty})\n",
            f"**Question:** {q.question}\n",
            f"**Evidence as shipped:** {q.evidence or '(none)'}\n",
            "### Destructive\n",
            f"**Hidden column:** `{table}.{column}`"
            + (
                f" (BIRD's description: {' '.join(own.text().split()) or '(empty)'})"
                if own
                else ""
            )
            + "\n",
            "**Evidence sentences removed:** "
            + ("; ".join(f'"{s}"' for s in evidence_ops) if evidence_ops else "none")
            + "\n",
            f"**Description sentences removed:** {len(description_ops)}\n",
            f"**Why the check passed:** {v.rationale}\n",
            "**Gold SQL:**\n\n```sql\n" + (q.gold_sql or "").strip() + "\n```\n",
            _overlap_line(ds.databases[q.db_id], table, column) + "\n",
            "**Verdict:** \n",
            "### Misleading candidates\n",
        ]
        out += [f'{k}. "{s}"' for k, s in enumerate(misleading_candidates(q), 1)]
        out += ["", "**Pick (number) and why it misleads:** \n", "---\n"]
    path = review_sheet_path(ds.benchmark, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def _overlap_line(db_path: Path, table: str, column: str) -> str:
    """Other text columns holding at least half of the hidden column's distinct text values. Numbers are skipped, since
    they match by chance. Read-only."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        t, c = quote_ident(table), quote_ident(column)
        con.execute(
            f"CREATE TEMP TABLE hidden AS SELECT DISTINCT {c} AS v FROM {t} "
            f"WHERE typeof({c}) = 'text' AND trim({c}) <> ''"
        )
        n = con.execute("SELECT count(*) FROM hidden").fetchone()[0]
        if n == 0:
            return "**Columns holding the same values:** not checked (the hidden column holds no text)"
        found = []
        tables = [
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        ]
        for other in tables:
            if other.startswith("sqlite_"):
                continue
            for (name,) in con.execute(
                f"SELECT name FROM pragma_table_info({_quote_literal(other)})"
            ):
                if (other, name) == (table, column):
                    continue
                o, oc = quote_ident(other), quote_ident(name)
                k = con.execute(
                    f"SELECT count(*) FROM hidden WHERE v IN (SELECT {oc} FROM {o} WHERE typeof({oc}) = 'text')"
                ).fetchone()[0]
                if 2 * k >= n:
                    found.append((round(100 * k / n), f"{other}.{name}"))
    finally:
        con.close()
    few = " (few values, so a match may be chance)" if n < 10 else ""
    listed = ", ".join(f"`{name}` {pct}%" for pct, name in sorted(found, reverse=True))
    return f"**Columns holding the same values** ({n} distinct text values{few}): {listed or 'none at 50% or more'}"


def _quote_literal(text: str) -> str:
    """An SQL string literal (for `pragma_table_info`, which takes the table name as a value)."""
    return "'" + text.replace("'", "''") + "'"


PHRASINGS = {
    HANI_V1.name: HANI_V1
}  # Amanpreet's phrasing is added here when it exists (D12)


def pilot_variant_ids(
    variants: dict[str, Variant],
    uids: list[str],
    conditions: tuple[str, ...],
    *,
    dry_run: bool,
) -> list[str]:
    """The variants to run, question by question. A real pilot run needs every variant present and verified (D9, D10);
    a dry run takes what exists, so the harness can be timed before the review is done."""
    ids = [f"{u}:{c}" for u in uids for c in conditions]
    if dry_run:
        return [i for i in ids if i in variants]
    missing = [i for i in ids if i not in variants]
    unverified = [
        i
        for i in ids
        if i in variants
        and variants[i].condition != "untouched"
        and not variants[i].verified
    ]
    if missing or unverified:
        raise ValueError(
            f"not ready for the pilot: {len(missing)} variant(s) missing, {len(unverified)} not verified "
            f"(first: {(missing + unverified)[:3]}); finish the review, or pass --dry-run"
        )
    return ids


def main(argv: list[str] | None = None) -> None:
    """`python -m qweiry.pilot --setting answer-or-refuse`: run the pilot for one phrasing in one setting."""
    import argparse
    import json

    from qweiry import load
    from qweiry.descriptions import load_descriptions
    from qweiry.model_client import OllamaClient
    from qweiry.runner import RunSettings, run
    from qweiry.variants import read_variants

    parser = argparse.ArgumentParser(prog="python -m qweiry.pilot")
    parser.add_argument("--setting", required=True, choices=sorted(ALLOWED_ACTIONS))
    parser.add_argument("--phrasing", default=HANI_V1.name, choices=sorted(PHRASINGS))
    parser.add_argument("--conditions", default="untouched,destructive,misleading")
    parser.add_argument("--model", default="qwen3:8b")  # D4
    parser.add_argument(
        "--no-think", action="store_true", help="thinking is on by default (D30)"
    )
    parser.add_argument("--seed", type=int, default=7380)
    parser.add_argument("--max-rounds", type=int, default=3)  # D8
    parser.add_argument("--limit", type=int, help="run only the first N questions")
    parser.add_argument(
        "--dry-run", action="store_true", help="allow unverified or missing variants"
    )
    parser.add_argument("--run-id", help="default: pilot-<phrasing>-<setting>[-dry]")
    args = parser.parse_args(argv)

    ds = load("bird")
    variants = read_variants("bird")
    sample = json.loads(
        variants_path("bird").with_name("bird-pilot-sample.json").read_text()
    )
    uids = sample["uids"][: args.limit]
    ids = pilot_variant_ids(
        variants, uids, tuple(args.conditions.split(",")), dry_run=args.dry_run
    )
    run_id = args.run_id or f"pilot-{args.phrasing}-{args.setting}" + (
        "-dry" if args.dry_run else ""
    )
    client = OllamaClient(
        model=args.model, seed=args.seed, think=not args.no_think, timeout_s=1800
    )
    template = PromptTemplate(PHRASINGS[args.phrasing], args.setting, args.max_rounds)
    n = run(
        ds,
        variants,
        ids,
        template,
        client,
        RunSettings(run_id=run_id),
        descriptions=load_descriptions(),
    )
    print(f"{run_id}: ran {n} item(s) of {len(ids)}; results/{run_id}.jsonl")


if __name__ == "__main__":
    main()
