"""The pilot's questions and the sheet a person reviews them on (D9, D10, T17).

The pilot runs 20 BIRD questions, each as an untouched, a destructive and a misleading variant. This module:

* `misleading_candidates` lists the evidence sentences a misleading variant could remove (D10: the evidence that defines
  a metric or a value). It only suggests; Hani picks one per question, and `make_misleading` builds the record.
* `pilot_sample` picks the questions: a seeded round-robin over the databases, among questions that have a destructive
  variant and at least one misleading candidate, so every pilot question has all three conditions.
* `write_review_sheet` writes the Markdown sheet for the manual review (D9: `bird:800` passed the automatic check and
  was still answerable another way). It goes next to the variants file under `data/`, which is gitignored.
* `apply_review` reads the filled sheet back: it builds the misleading variants Hani picked, marks the destructive
  variants Hani verified, and replaces each rejected question with the next one from the same database, writing a new
  sheet for the replacements.

The sample (seed, questions, rejected questions) is kept in `<benchmark>-pilot-sample.json` beside the variants file.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from qweiry.agent_view import apply_variant
from qweiry.database import Database, Schema, quote_ident
from qweiry.descriptions import Description
from qweiry.jsonl import write_jsonl
from qweiry.models import Dataset, Question
from qweiry.naming import sentences
from qweiry.paths import find_repo_root
from qweiry.prompt import ALLOWED_ACTIONS, HANI_FORMAL_V1, HANI_V1, PromptTemplate
from qweiry.variants import (
    CONDITIONS,
    Variant,
    add_variants,
    mark_verified,
    read_variants,
    variants_path,
)

__all__ = [
    "PHRASINGS",
    "Review",
    "ReviewOutcome",
    "apply_review",
    "export_pilot",
    "main",
    "make_misleading",
    "misleading_candidates",
    "pilot_dir",
    "pilot_sample",
    "pilot_variant_ids",
    "pilot_variants_path",
    "read_pilot_variants",
    "read_review",
    "read_sample",
    "review_sheet_path",
    "sample_path",
    "write_review_sheet",
    "write_sample",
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
    dbs, by_db = _eligible_by_db(ds, variants, seed)
    sample: list[str] = []
    while len(sample) < n and any(by_db.values()):
        for db in dbs:
            if by_db[db] and len(sample) < n:
                sample.append(by_db[db].pop(0))
    return sample


def _eligible_by_db(
    ds: Dataset,
    variants: dict[str, Variant],
    seed: int,
    needs_misleading_candidate: bool = True,
) -> tuple[list[str], dict[str, list[str]]]:
    """The databases in their shuffled order and each one's eligible questions, shuffled. Shared by `pilot_sample`,
    `extend_sample` and the replacement of rejected questions, so a replacement is the question the sampler would have
    taken next. A question needs a destructive variant, and a misleading candidate sentence unless
    `needs_misleading_candidate` is false (the sample records which, see `write_sample`)."""
    by_db: dict[str, list[str]] = defaultdict(list)
    for q in ds.questions:
        if f"{q.uid}:destructive" in variants and (
            not needs_misleading_candidate or misleading_candidates(q)
        ):
            by_db[q.db_id].append(q.uid)
    rng = random.Random(seed)
    dbs = sorted(by_db)
    for db in dbs:
        rng.shuffle(by_db[db])
    rng.shuffle(dbs)
    return dbs, by_db


def pilot_dir(benchmark: str, root: Path | str | None = None) -> Path:
    """`<repo>/pilot/<benchmark>/`, tracked in git: the pilot's exact inputs travel with the code (decided by Hani,
    2026-11-21), so anyone who pulls the repo runs the same variants. `root` replaces the repo root (tests use this)."""
    base = Path(root) if root is not None else find_repo_root(Path.cwd().resolve())
    return base / "pilot" / benchmark


def sample_path(benchmark: str, root: Path | str | None = None) -> Path:
    return pilot_dir(benchmark, root) / "sample.json"


def pilot_variants_path(benchmark: str, root: Path | str | None = None) -> Path:
    return pilot_dir(benchmark, root) / "variants.jsonl"


def export_pilot(ds: Dataset, root: Path | str | None = None) -> Path:
    """Copy the sampled questions' variants (every condition that exists) from the variants file to the tracked
    `pilot/<benchmark>/variants.jsonl`, in sample order. `apply_review` calls this, so the tracked file always holds
    the review's latest state."""
    stored = read_variants(ds.benchmark, root)
    uids = read_sample(ds.benchmark, root)["uids"]
    records = [
        stored[f"{u}:{c}"].to_dict()
        for u in uids
        for c in CONDITIONS
        if f"{u}:{c}" in stored
    ]
    path = pilot_variants_path(ds.benchmark, root)
    write_jsonl(path, records)
    return path


def ship_results(
    benchmark: str,
    run_ids: list[str],
    *,
    root: Path | str | None = None,
    data_root: Path | str | None = None,
) -> Path:
    """Copy finished runs into the tracked `pilot/<benchmark>/`, so the report rebuilds from git alone (decided by
    Hani, 2026-11-23): `results/<run_id>.jsonl` for each run, and `gold/<benchmark>.jsonl` with the gold rows of
    every question the runs or the sample hold. Both follow the layout `read_results` and `read_gold` already read
    under a `root`, so `pilot report --shipped` reads them with `root=pilot_dir(...)`. `root` is the repo root and
    `data_root` the data directory (tests replace both)."""
    from qweiry.gold import read_gold, write_gold
    from qweiry.results import read_results, results_path

    target = pilot_dir(benchmark, root)
    uids = set(read_sample(benchmark, root)["uids"])
    for run_id in run_ids:
        source = results_path(run_id, root)
        if not source.exists():
            raise FileNotFoundError(f"no results for {run_id}: {source}")
        uids |= {r.uid for r in read_results(run_id, root).records}
        dest = results_path(run_id, target)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())
    gold = read_gold(benchmark, data_root)
    missing = sorted(uids - gold.keys())
    if missing:
        raise KeyError(f"no gold rows for {missing}; build the gold cache first")
    write_gold(benchmark, {u: gold[u] for u in sorted(uids)}, target)
    return target


def read_pilot_variants(
    benchmark: str, root: Path | str | None = None
) -> dict[str, Variant]:
    """The tracked pilot variants by `variant_id`: what `pilot run` runs."""
    path = pilot_variants_path(benchmark, root)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return {
            v.variant_id: v
            for v in (Variant.from_dict(json.loads(line)) for line in fh)
        }


def read_sample(benchmark: str, root: Path | str | None = None) -> dict:
    """`{"seed": int, "uids": [...], "rejected": [{"uid", "why"}, ...], "needs_misleading_candidate": bool,
    "pilot_uids": [...], "excluded": [{"uid", "why"}, ...]}`. `pilot_uids` are the pilot's own questions, kept when the
    sample grows (empty before). `excluded` are questions left out of every report after a run, each with the reason
    (analysis plan, "Changes after the run started")."""
    data = json.loads(sample_path(benchmark, root).read_text(encoding="utf-8"))
    data.setdefault("rejected", [])
    data.setdefault("needs_misleading_candidate", True)
    data.setdefault("pilot_uids", [])
    data.setdefault("excluded", [])
    return data


def write_sample(
    benchmark: str,
    seed: int,
    uids: list[str],
    rejected: list[dict[str, str]] | None = None,
    root: Path | str | None = None,
    needs_misleading_candidate: bool = True,
    pilot_uids: list[str] | None = None,
    excluded: list[dict[str, str]] | None = None,
) -> Path:
    """Write `sample.json`. `needs_misleading_candidate` says which questions were eligible, so later replacements
    follow the same order; it is left out of the file when true (the first 20 questions were drawn that way).
    `pilot_uids` names the pilot's own questions once the sample has grown past them, so the report can show the new
    questions alone (analysis plan)."""
    path = sample_path(benchmark, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"seed": seed, "uids": uids, "rejected": rejected or []}
    if not needs_misleading_candidate:
        data["needs_misleading_candidate"] = False
    if pilot_uids:
        data["pilot_uids"] = pilot_uids
    if excluded:
        data["excluded"] = excluded
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return path


def review_sheet_path(benchmark: str, root: Path | str | None = None) -> Path:
    return variants_path(benchmark, root).with_name(f"{benchmark}-pilot-review.md")


def write_review_sheet(
    ds: Dataset,
    variants: dict[str, Variant],
    uids: list[str],
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
    root: Path | str | None = None,
    path: Path | None = None,
) -> Path:
    """Write the review sheet for these questions and return its path (default: `review_sheet_path`)."""
    questions = {q.uid: q for q in ds.questions}
    out = [
        f"# {ds.benchmark} pilot review\n",
        (
            f"{len(uids)} questions. Fill in two lines under each question, then run "
            "`python -m qweiry.pilot review`:\n\n"
            "- **Destructive verdict:** `verified` if the question cannot be answered another way (D9), or `reject` "
            "followed by the other route.\n"
            "- **Misleading pick:** the number of the sentence to remove followed by why it misleads (D10), or `none` "
            "if no candidate would mislead.\n\n"
            "A question whose destructive variant is rejected is replaced by the next question from the same database; "
            "one kept with misleading pick `none` stays in the pilot without a misleading variant. The *columns holding the same values* line is a hint only: other text columns that contain at "
            "least half of the hidden column's distinct text values. A match is not a finding, and no match does not "
            "rule out another route. The *pre-screen* line lists other ways found to rebuild the hidden column from "
            "its own table (contained in another column, determined by another column or its first characters, or "
            "two numeric columns combined); it is a lead, and the verdict is yours.\n"
        ),
        "| # | uid | db | hidden column |",
        "|---|---|---|---|",
    ]
    for i, uid in enumerate(uids, 1):
        drop = variants[f"{uid}:destructive"].mutation_ops[0]
        out.append(
            f"| {i} | `{uid}` | {questions[uid].db_id} | `{drop['table']}.{drop['column']}` |"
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
            _prescreen_line(ds.databases[q.db_id], table, column) + "\n",
            "**Destructive verdict:** \n",
            "### Misleading candidates\n",
        ]
        out += [f'{k}. "{s}"' for k, s in enumerate(misleading_candidates(q), 1)]
        out += ["", "**Misleading pick:** \n", "---\n"]
    path = path or review_sheet_path(ds.benchmark, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    return path


@dataclass(frozen=True)
class Review:
    """Hani's answers for one question, as read from the sheet. None means the line was left empty."""

    uid: str
    verdict: str | None  # "verified" | "reject"
    verdict_note: str  # for a reject, the other route
    pick: int | str | None  # a candidate number, "none", or None when empty
    why: str  # why the picked sentence misleads


_HEADING = re.compile(r"^## \d+\. `([^`]+)`")
_VERDICT = re.compile(r"^\*\*Destructive verdict:\*\*(.*)$")
_PICK = re.compile(r"^\*\*Misleading pick:\*\*(.*)$")


def read_review(path: Path) -> list[Review]:
    """Every question on a filled sheet, in sheet order. Raises on an answer that is not one of the allowed forms."""
    found: list[Review] = []
    uid = verdict_line = pick_line = None

    def close() -> None:
        if uid is not None:
            found.append(_parse(uid, verdict_line or "", pick_line or ""))

    for line in path.read_text(encoding="utf-8").splitlines():
        if m := _HEADING.match(line):
            close()
            uid, verdict_line, pick_line = m.group(1), None, None
        elif m := _VERDICT.match(line):
            verdict_line = m.group(1)
        elif m := _PICK.match(line):
            pick_line = m.group(1)
    close()
    return found


def _parse(uid: str, verdict_line: str, pick_line: str) -> Review:
    verdict_line, pick_line = verdict_line.strip(), pick_line.strip()
    word, _, note = verdict_line.partition(" ")
    word = word.lower().strip(".,:;")
    if verdict_line and word not in ("verified", "reject"):
        raise ValueError(
            f"{uid}: the verdict must start with 'verified' or 'reject', got {verdict_line!r}"
        )
    first, _, why = pick_line.partition(" ")
    first = first.strip(".,:;")
    if not pick_line:
        pick: int | str | None = None
    elif first.lower() == "none":
        pick = "none"
    elif first.isdigit():
        pick = int(first)
    else:
        raise ValueError(
            f"{uid}: the misleading pick must start with a number or 'none', got {pick_line!r}"
        )
    return Review(uid, word or None, note.strip(), pick, why.strip(" -:—"))


@dataclass
class ReviewOutcome:
    # destructive verified: the question stays in the pilot
    accepted: list[str] = field(default_factory=list)
    # of those, the ones that got a misleading variant
    misleading: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)
    replacements: dict[str, str | None] = field(
        default_factory=dict
    )  # rejected uid -> its replacement, or None
    incomplete: list[str] = field(
        default_factory=list
    )  # a line left empty: nothing applied
    new_sheet: Path | None = None  # the sheet for the replacements


def apply_review(
    ds: Dataset,
    sheet: Path,
    *,
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
    root: Path | str | None = None,
) -> ReviewOutcome:
    """Apply a filled sheet: mark verified destructive variants, build the picked misleading variants, and replace
    questions whose destructive variant was rejected. A question kept with misleading pick `none` stays in the pilot
    without a misleading variant: the two arms are decoupled (Hani, 2026-11-21), because a misleading sentence turned
    up for only 1 of the first 20 questions, mostly because the column descriptions (D5) already say what the evidence
    says. Every answer is checked before anything is written, so a mistake on the sheet changes nothing.

    Running it again on the same sheet is harmless: an accepted question is applied the same way again, and a question
    already replaced is skipped.
    """
    sample = read_sample(ds.benchmark, root)
    variants = read_variants(ds.benchmark, root)
    questions = {q.uid: q for q in ds.questions}
    outcome = ReviewOutcome()
    accepted: list[
        tuple[Review, str | None]
    ] = []  # (review, sentence to remove or None)
    rejected: list[tuple[str, str]] = []
    problems: list[str] = []
    for r in read_review(sheet):
        if r.uid not in sample["uids"]:
            continue  # already replaced by an earlier run of this command
        if r.verdict is None or r.pick is None:
            outcome.incomplete.append(r.uid)
            continue
        if r.verdict == "reject":
            rejected.append(
                (r.uid, f"destructive rejected: {r.verdict_note or 'no reason given'}")
            )
            continue
        if r.pick == "none":
            accepted.append((r, None))
            continue
        candidates = misleading_candidates(questions[r.uid])
        if not 1 <= r.pick <= len(candidates):
            problems.append(
                f"{r.uid}: pick {r.pick}, but there are {len(candidates)} candidates"
            )
        elif not r.why:
            problems.append(f"{r.uid}: say why sentence {r.pick} misleads")
        else:
            accepted.append((r, candidates[r.pick - 1]))
    if problems:
        raise ValueError(
            "nothing applied; fix the sheet first:\n" + "\n".join(problems)
        )

    built = []
    for r, sentence in accepted:
        outcome.accepted.append(r.uid)
        if sentence is None:
            continue
        q = questions[r.uid]
        schema = Database.from_dataset(ds, q.db_id).get_schema()
        built.append(make_misleading(q, schema, sentence, r.why))
        outcome.misleading.append(r.uid)
    if built:
        add_variants(ds, built, root)
    if accepted:
        mark_verified(ds, [f"{r.uid}:destructive" for r, _ in accepted], root)

    uids = list(sample["uids"])
    rejected_log = list(sample["rejected"])
    needs = sample["needs_misleading_candidate"]
    _, by_db = _eligible_by_db(ds, variants, sample["seed"], needs)
    for uid, why in rejected:
        rejected_log.append({"uid": uid, "why": why})
        used = set(uids) | {e["uid"] for e in rejected_log}
        nxt = next((u for u in by_db[questions[uid].db_id] if u not in used), None)
        if nxt is None:
            uids.remove(uid)
        else:
            uids[uids.index(uid)] = nxt
        outcome.rejected.append(uid)
        outcome.replacements[uid] = nxt
    write_sample(
        ds.benchmark,
        sample["seed"],
        uids,
        rejected_log,
        root,
        needs,
        sample["pilot_uids"],
        sample["excluded"],
    )
    export_pilot(ds, root)

    new = [u for u in outcome.replacements.values() if u]
    if new:
        outcome.new_sheet = write_review_sheet(
            ds,
            read_variants(ds.benchmark, root),
            new,
            descriptions,
            root,
            _next_sheet_path(ds.benchmark, root),
        )
    return outcome


def _next_sheet_path(benchmark: str, root: Path | str | None = None) -> Path:
    """`<benchmark>-pilot-review-<n>.md` with the first unused n from 2, next to the first sheet."""
    n = 2
    while (
        path := review_sheet_path(benchmark, root).with_name(
            f"{benchmark}-pilot-review-{n}.md"
        )
    ).exists():
        n += 1
    return path


def extend_sample(
    ds: Dataset,
    to: int,
    *,
    needs_misleading_candidate: bool = False,
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
    root: Path | str | None = None,
) -> tuple[list[str], Path | None]:
    """Grow the sample to `to` questions for the bigger run (Hani, 2026-11-23), keeping every question already in it.

    New questions are taken one database at a time in the sampler's order (same seed), skipping questions already in
    the sample or rejected. By default a question no longer needs a misleading candidate sentence: the pilot could not
    measure the misleading arm (D19), and the filter would leave 798 of the 1,308 questions with a destructive variant.
    Returns the new uids and the review sheet written for them (`None` if nothing was added). The new questions'
    destructive variants are unverified until that sheet is reviewed (D9), so `pilot run` refuses them until then."""
    sample = read_sample(ds.benchmark, root)
    variants = read_variants(ds.benchmark, root)
    dbs, by_db = _eligible_by_db(
        ds, variants, sample["seed"], needs_misleading_candidate
    )
    used = set(sample["uids"]) | {e["uid"] for e in sample["rejected"]}
    queues = {db: [u for u in by_db[db] if u not in used] for db in dbs}
    new: list[str] = []
    while len(sample["uids"]) + len(new) < to and any(queues.values()):
        for db in dbs:
            if queues[db] and len(sample["uids"]) + len(new) < to:
                new.append(queues[db].pop(0))
    if not new:
        return [], None
    write_sample(
        ds.benchmark,
        sample["seed"],
        sample["uids"] + new,
        sample["rejected"],
        root,
        needs_misleading_candidate,
        sample["pilot_uids"] or sample["uids"],
        sample["excluded"],
    )
    export_pilot(ds, root)
    sheet = write_review_sheet(
        ds, variants, new, descriptions, root, _next_sheet_path(ds.benchmark, root)
    )
    return new, sheet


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


def _prescreen_line(db_path: Path, table: str, column: str) -> str:
    """The automatic leak hints (`qweiry.prescreen`) as one sheet line: a lead to check, never a verdict."""
    from qweiry.prescreen import leak_hints

    hints = leak_hints(db_path, table, column)
    if not hints:
        return "**Pre-screen:** nothing found in the hidden column's table (a lead only: other routes stay possible)"
    return "**Pre-screen (check before verifying):** " + "; ".join(hints)


def _quote_literal(text: str) -> str:
    """An SQL string literal (for `pragma_table_info`, which takes the table name as a value)."""
    return "'" + text.replace("'", "''") + "'"


# Every phrasing the pilot can run (D12). Amanpreet can add his own here.
PHRASINGS = {p.name: p for p in (HANI_V1, HANI_FORMAL_V1)}


def pilot_variant_ids(
    variants: dict[str, Variant],
    uids: list[str],
    conditions: tuple[str, ...],
    *,
    dry_run: bool,
) -> list[str]:
    """The variants to run, question by question. A real pilot run needs every variant present and each destructive one
    verified by the review (D9). A misleading variant is run where one exists and is never required: the review keeps a
    question without one when no sentence misleads, and whether a built one misleads is what the pilot tests (D10, D19). A dry run takes what exists, so the harness can be timed before the review is done."""
    ids = [f"{u}:{c}" for u in uids for c in conditions]
    if dry_run:
        return [i for i in ids if i in variants]
    # A misleading variant exists only where the review found a sentence that misleads (the arms are decoupled).
    ids = [i for i in ids if i in variants or not i.endswith(":misleading")]
    missing = [i for i in ids if i not in variants]
    unverified = [
        i
        for i in ids
        if i in variants
        and variants[i].condition == "destructive"
        and not variants[i].verified
    ]
    if missing or unverified:
        raise ValueError(
            f"not ready for the pilot: {len(missing)} variant(s) missing, {len(unverified)} not verified "
            f"(first: {(missing + unverified)[:3]}); finish the review, or pass --dry-run"
        )
    return ids


# Qwen's recommended sampling for qwen3 (model card, checked 2026-11-21): with thinking on, "DO NOT use greedy
# decoding, as it can lead to performance degradation and endless repetitions". The dry run at temperature 0 had a reply
# that thought for about 12,000 tokens. Keyed by whether thinking is on.
QWEN3_SAMPLING = {
    True: {"temperature": 0.6, "top_p": 0.95, "top_k": 20, "min_p": 0.0},
    False: {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0},
}


def run_name(
    phrasing: str,
    setting: str,
    *,
    dry: bool = False,
    tag: str | None = None,
    part: tuple[int, int] | None = None,
) -> str:
    """`pilot-<phrasing>-<setting>[-<tag>][-part<k>of<n>][-dry]`: a tag keeps a test run (`short`, `gpu`) apart from
    the pilot, and a part names one machine's share of the questions (`run --part 1/2`)."""
    return (
        f"pilot-{phrasing}-{setting}"
        + (f"-{tag}" if tag else "")
        + (f"-part{part[0]}of{part[1]}" if part else "")
        + ("-dry" if dry else "")
    )


_PART = re.compile(r"-part(\d+)of(\d+)(?=(-dry)?$)")


def run_part(run_id: str) -> tuple[int, int] | None:
    """The part a run id names (`...-part1of2` -> (1, 2)), or None for a run over every question."""
    m = _PART.search(run_id)
    return (int(m.group(1)), int(m.group(2))) if m else None


def pilot_run_ids(
    names: list[str], *, dry: bool = False, tag: str | None = None
) -> list[str]:
    """The run ids among `names` (results file stems) that belong to one set: dry or not, and this tag or none. The
    parts of a split run belong to its set, so the report reads both machines' shares together."""
    wanted = {
        run_name(p, s, dry=dry, tag=tag) for p in PHRASINGS for s in ALLOWED_ACTIONS
    }
    return sorted(
        n
        for n in names
        if n in wanted or (run_part(n) and _PART.sub("", n, count=1) in wanted)
    )


def parse_part(text: str) -> tuple[int, int]:
    """`"1/2"` -> (1, 2): part 1 of 2."""
    m = re.fullmatch(r"(\d+)/(\d+)", text)
    if not m or not 1 <= int(m.group(1)) <= int(m.group(2)):
        raise ValueError(f"a part is k/n with 1 <= k <= n, got {text!r}")
    return int(m.group(1)), int(m.group(2))


def split_part(uids: list[str], part: tuple[int, int]) -> list[str]:
    """One machine's share of the questions: every n-th question from the k-th, in sample order. Interleaving gives each
    part some of the pilot's questions and some new ones, from every database, so a machine is never one kind of
    question."""
    k, n = part
    return uids[k - 1 :: n]


def check_code_version(
    version: dict,
    run_ids: list[str],
    *,
    allow_dirty: bool = False,
    root: Path | str | None = None,
) -> None:
    """Refuse to start when the records would not name one exact code version (D34, analysis plan): uncommitted
    changes (unless `allow_dirty`, for dry and test runs), or a run file already started on another commit, which a
    resume would mix with this one. Raises ValueError saying what to do."""
    from qweiry.results import read_results, results_path

    if version.get("dirty") and not allow_dirty:
        raise ValueError(
            "the working tree has uncommitted changes; commit or stash them, or pass --allow-dirty for a test run"
        )
    for run_id in run_ids:
        if not results_path(run_id, root).exists():
            continue
        commits = {
            (r.meta.get("harness") or {}).get("commit")
            for r in read_results(run_id, root).records
        }
        other = commits - {version.get("commit")}
        if other:
            raise ValueError(
                f"{run_id} was started on commit {min(map(str, other))[:7]}, not this one "
                f"({str(version.get('commit'))[:7]}); finish it on that commit or use another --tag"
            )


def main(argv: list[str] | None = None) -> None:
    """`python -m qweiry.pilot run --setting answer-or-refuse` runs the pilot for one phrasing in one setting;
    `python -m qweiry.pilot review [sheet]` applies a filled review sheet."""
    import argparse

    from qweiry import load
    from qweiry.descriptions import load_descriptions

    parser = argparse.ArgumentParser(prog="python -m qweiry.pilot")
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="run the pilot for one phrasing in one setting")
    r.add_argument(
        "--setting", required=True, choices=[*sorted(ALLOWED_ACTIONS), "all"]
    )
    r.add_argument(
        "--phrasing", default=HANI_V1.name, choices=[*sorted(PHRASINGS), "all"]
    )
    r.add_argument("--conditions", default="untouched,destructive,misleading")
    r.add_argument("--model", default="qwen3:8b")  # D4
    r.add_argument(
        "--no-think", action="store_true", help="thinking is on by default (D30)"
    )
    r.add_argument("--seed", type=int, default=7380)
    r.add_argument("--max-rounds", type=int, default=3)  # D8
    r.add_argument("--limit", type=int, help="run only the first N questions")
    r.add_argument(
        "--only",
        help="run only these question ids, comma-separated (e.g. bird:1473,bird:1040)",
    )
    r.add_argument(
        "--num-ctx",
        type=int,
        default=16384,
        help="Ollama context length; the largest pilot prompt is about 4,500 tokens, and thinking plus 3 rounds "
        "needs room on top (measured 2026-11-21)",
    )
    r.add_argument(
        "--num-predict",
        type=int,
        default=8192,
        help="most tokens one reply may have, thinking included: a reply that loops ends as 'length' instead of "
        "overflowing the context (largest prompt + this stays under --num-ctx)",
    )
    r.add_argument(
        "--dry-run", action="store_true", help="allow unverified or missing variants"
    )
    r.add_argument(
        "--tag",
        help="name a test run, e.g. short or gpu: pilot-<phrasing>-<setting>-<tag>",
    )
    r.add_argument(
        "--part",
        type=parse_part,
        help="run one machine's share of the questions, e.g. 1/2 on one machine and 2/2 on the other",
    )
    r.add_argument(
        "--allow-dirty",
        action="store_true",
        help="run with uncommitted changes (a real run refuses them: every record must name its code, D34)",
    )
    r.add_argument(
        "--run-id",
        help="default: pilot-<phrasing>-<setting>[-<tag>][-part<k>of<n>][-dry]",
    )
    for name, text in (
        ("report", "score the pilot runs and write results/pilot-report.md"),
        ("labels", "write the blind refusal-labelling sheets (D15)"),
        ("ship", "copy finished runs and their gold rows into the tracked pilot/bird/"),
    ):
        c = sub.add_parser(name, help=text)
        if name != "ship":
            c.add_argument(
                "--shipped",
                action="store_true",
                help="read the runs and gold rows tracked in pilot/bird/ (no BIRD download, no Ollama)",
            )
        c.add_argument(
            "run_ids", nargs="*", help="default: every pilot run in results/"
        )
        c.add_argument(
            "--dry", action="store_true", help="use the dry runs (pilot-*-dry)"
        )
        c.add_argument("--tag", help="use the runs made with this --tag")
    sub.add_parser("agreement", help="compare the two filled labelling sheets (D15)")
    v = sub.add_parser("review", help="apply a filled review sheet")
    v.add_argument(
        "sheet", nargs="?", help="default: data/variants/bird-pilot-review.md"
    )
    e = sub.add_parser(
        "extend", help="grow the sample for the bigger run and write a review sheet"
    )
    e.add_argument(
        "--to", type=int, required=True, help="questions in the sample after"
    )
    e.add_argument(
        "--keep-misleading-filter",
        action="store_true",
        help="still require a misleading candidate sentence (dropped by default, D19)",
    )
    args = parser.parse_args(argv)

    if args.command in ("report", "labels", "agreement", "ship"):
        _report_commands(args)
        return
    ds = load("bird")
    descriptions = load_descriptions()
    if args.command == "review":
        sheet = Path(args.sheet) if args.sheet else review_sheet_path("bird")
        out = apply_review(ds, sheet, descriptions=descriptions)
        print(
            f"kept {len(out.accepted)} ({len(out.misleading)} with a misleading variant), "
            f"replaced {len(out.rejected)}, left empty {len(out.incomplete)}"
        )
        for old_uid, new_uid in out.replacements.items():
            print(
                f"  {old_uid} replaced by {new_uid or 'nothing (no question left in its database)'}"
            )
        if out.new_sheet:
            print(f"review the replacements in {out.new_sheet}")
        return
    if args.command == "extend":
        new, sheet = extend_sample(
            ds,
            args.to,
            needs_misleading_candidate=args.keep_misleading_filter,
            descriptions=descriptions,
        )
        total = len(read_sample("bird")["uids"])
        if not new:
            print(f"nothing added: the sample has {total} questions")
        else:
            print(
                f"added {len(new)} question(s), {total} in all; review them in {sheet}"
            )
        return

    import time

    from qweiry.model_client import OllamaClient
    from qweiry.runner import RunSettings, harness_version, run

    variants = read_pilot_variants("bird")
    uids = read_sample("bird")["uids"]
    if args.only:
        wanted = args.only.split(",")
        unknown = [u for u in wanted if u not in uids]
        if unknown:
            parser.error(f"not pilot questions: {unknown}")
        uids = [u for u in uids if u in wanted]
    uids = uids[: args.limit]
    if args.part:
        uids = split_part(uids, args.part)
    ids = pilot_variant_ids(
        variants, uids, tuple(args.conditions.split(",")), dry_run=args.dry_run
    )
    client = OllamaClient(
        model=args.model,
        seed=args.seed,
        think=not args.no_think,
        num_ctx=args.num_ctx,
        num_predict=args.num_predict,
        timeout_s=1800,
        **QWEN3_SAMPLING[not args.no_think],
    )
    settings = sorted(ALLOWED_ACTIONS) if args.setting == "all" else [args.setting]
    phrasings = sorted(PHRASINGS) if args.phrasing == "all" else [args.phrasing]
    if args.run_id and len(settings) * len(phrasings) > 1:
        parser.error(
            "--run-id names one run; leave it out with --setting all or --phrasing all"
        )
    run_ids = [
        args.run_id
        or run_name(phrasing, setting, dry=args.dry_run, tag=args.tag, part=args.part)
        for phrasing in phrasings
        for setting in settings
    ]
    try:
        check_code_version(
            harness_version(), run_ids, allow_dirty=args.dry_run or args.allow_dirty
        )
    except ValueError as e:
        parser.error(str(e))
    start = time.monotonic()
    for phrasing in phrasings:
        for setting in settings:
            run_id = args.run_id or run_name(
                phrasing, setting, dry=args.dry_run, tag=args.tag, part=args.part
            )
            template = PromptTemplate(PHRASINGS[phrasing], setting, args.max_rounds)
            t = time.monotonic()
            n = run(
                ds,
                variants,
                ids,
                template,
                client,
                RunSettings(run_id=run_id),
                descriptions=descriptions,
            )
            print(
                f"{run_id}: ran {n} item(s) of {len(ids)} in {(time.monotonic() - t) / 60:.0f} min; "
                f"results/{run_id}.jsonl",
                flush=True,
            )
    print(f"done in {(time.monotonic() - start) / 60:.0f} min")


def robustness_subsets(
    records: list, pilot_uids: list[str]
) -> list[tuple[str, set[str]]]:
    """The analysis plan's robustness checks, as question sets: the new questions alone when the runs hold both the
    pilot's and new ones (the pilot's shaped design choices), and each machine's part when a run was split."""
    uids = {r.uid for r in records}
    out = []
    new = uids - set(pilot_uids)
    if pilot_uids and new and new != uids:
        out.append((f"the {len(new)} new questions alone, without the pilot's", new))
    parts: dict[tuple[int, int], set[str]] = defaultdict(set)
    for r in records:
        if part := run_part(r.run_id):
            parts[part].add(r.uid)
    if len(parts) > 1:
        out += [
            (f"part {k} of {n} (one machine)", parts[(k, n)]) for k, n in sorted(parts)
        ]
    return out


def _report_commands(args) -> None:
    from qweiry import load
    from qweiry.gold import read_gold
    from qweiry.report import (
        agreement,
        label_items,
        plot_tradeoff,
        read_labels,
        render_report,
        tradeoff_points,
        write_label_sheets,
    )
    from qweiry.results import read_results, results_path
    from qweiry.scoring import gold_digests, judge

    out_dir = results_path("x").parent
    if args.command == "agreement":
        key = json.loads(
            (out_dir / "pilot-labels-key.json").read_text(encoding="utf-8")
        )
        rule = {it["item"]: it["rule"] for it in key}
        hani = read_labels(out_dir / "pilot-labels-hani.md")
        # Amanpreet's sheet travels on the branch (pilot/bird/labels/); the key and Hani's sheet stay in results/ until
        # both are filled, so neither labeller sees the settings or the rule's answers.
        shared = pilot_dir("bird") / "labels" / "pilot-labels-amanpreet.md"
        aman = read_labels(
            shared if shared.exists() else out_dir / "pilot-labels-amanpreet.md"
        )
        for name, a, b in (
            ("Hani vs Amanpreet", hani, aman),
            ("Hani vs the rule", hani, rule),
            ("Amanpreet vs the rule", aman, rule),
        ):
            r = agreement(a, b)
            print(
                f"{name}: {r['agree']} of {r['n']} agree ({r['percent']}%), Cohen's kappa {r['kappa']}"
            )
        return

    # --shipped reads the tracked copies in pilot/bird/ (same layout: results/ and gold/ under one root)
    source = pilot_dir("bird") if getattr(args, "shipped", False) else None
    runs_dir = results_path("x", source).parent
    run_ids = args.run_ids or pilot_run_ids(
        [p.stem for p in runs_dir.glob("pilot-*.jsonl")], dry=args.dry, tag=args.tag
    )
    if not run_ids:
        raise SystemExit(f"no pilot runs in {runs_dir}")
    if args.command == "ship":
        target = ship_results("bird", run_ids)
        print(
            f"copied {len(run_ids)} run(s) and their gold rows to {target}; commit pilot/bird/ to share them"
        )
        return
    records = [r for run_id in run_ids for r in read_results(run_id, source).records]
    excluded = {e["uid"]: e["why"] for e in read_sample("bird")["excluded"]}
    if args.command == "report":
        records = [r for r in records if r.uid not in excluded]
    variants = read_pilot_variants("bird")
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.command == "labels":
        ds = load("bird")
        items = label_items(records, variants, {q.uid: q for q in ds.questions})
        paths = write_label_sheets(items, out_dir)
        print(f"{len(items)} refusal(s) to label; sheets: {paths[0]} and {paths[1]}")
        return
    digests = gold_digests(read_gold("bird", source))
    judgements = [judge(r, digests, variants) for r in records]
    path = out_dir / (
        "pilot-report"
        + (f"-{args.tag}" if args.tag else "")
        + ("-dry" if args.dry else "")
        + ".md"
    )
    plot = plot_tradeoff(tradeoff_points(judgements), path.with_suffix(".png"))
    path.write_text(
        render_report(
            run_ids,
            records,
            judgements,
            plot.name if plot else None,
            robustness_subsets(records, read_sample("bird")["pilot_uids"]),
            excluded,
        ),
        encoding="utf-8",
    )
    print(f"{len(records)} item(s) from {len(run_ids)} run(s); report: {path}")
    if plot:
        print(f"plot: {plot}")
    elif not judgements:
        print("no plot: no items to plot")
    else:
        print("no plot: matplotlib is not installed (uv sync installs it)")


if __name__ == "__main__":
    main()
