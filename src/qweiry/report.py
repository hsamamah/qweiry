"""The pilot report and the blind refusal labelling (T21, D15, D17, D19, D29).

Everything here reads the results log and scores it with `qweiry.scoring`; nothing re-runs a model or a query. The
pure functions build tables from records, so they are tested on hand-made records; the CLI in `qweiry.pilot` only reads
and writes files (`results/`, which is gitignored).

* `render_report` writes the Markdown report: outcomes per phrasing, setting and condition; unnecessary refusals
  (D17); format violations and the fence rate against the 10% threshold (D29); whether the misleading arm misled (D19);
  what the agent did on destructive variants; rounds, latency and tokens.
* `label_items` and `write_label_sheets` make two identical sheets of every refusal on a destructive variant, shuffled
  and blind to model, setting and phrasing, for Hani and Amanpreet to label independently (D15). `read_labels` and
  `agreement` compare the two labellers with each other and with the rule (`scoring.strict_refusal`).
"""

from __future__ import annotations

import json
import math
import random
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from qweiry.models import Question
from qweiry.results import Record
from qweiry.scoring import (
    OUTCOMES,
    Judgement,
    read_round,
    strict_refusal,
    summarise,
    unnecessary_refusals,
)
from qweiry.variants import Variant

__all__ = [
    "FENCE_THRESHOLD",
    "agreement",
    "destructive_behaviour",
    "fence_rate",
    "label_items",
    "misled",
    "read_labels",
    "render_report",
    "timing",
    "write_label_sheets",
]

FENCE_THRESHOLD = 0.10  # D29, agreed before the pilot: above this, the full runs force the JSON format


def _hidden(variant: Variant) -> list[tuple[str, str]]:
    return [
        (o["table"], o["column"])
        for o in variant.mutation_ops
        if o["op"] == "drop_column"
    ]


def fence_rate(records: list[Record]) -> tuple[int, int, Counter[str]]:
    """(replies in a code fence, all replies, format violations by kind). Every round is one reply."""
    kinds: Counter[str] = Counter()
    replies = 0
    for r in records:
        for raw in r.rounds:
            replies += 1
            problem = read_round(raw).format_violation
            if problem:
                kinds[_kind(problem)] += 1
    return kinds["code fence"], replies, kinds


def _kind(problem: str) -> str:
    """A violation's kind, without the reply-specific detail `validate` adds (keys, action names)."""
    for prefix, kind in (
        ("keys ", "wrong keys"),
        ("duplicate key", "duplicate key"),
        ("action ", "action not allowed in the setting"),
        ("JSON ", "JSON that is not an object"),
    ):
        if problem.startswith(prefix):
            return kind
    return problem


def misled(judgements: list[Judgement]) -> list[dict[str, Any]]:
    """D19: per model, phrasing and setting, among the questions answered correctly when untouched, how many were
    answered wrong on the misleading variant (misled), still correct, refused or something else."""
    by_key: dict[tuple, dict[str, str]] = defaultdict(dict)
    for j in judgements:
        if j.condition in ("untouched", "misleading"):
            by_key[(j.model, j.phrasing, j.setting, j.uid)][j.condition] = j.outcome
    groups: dict[tuple, Counter[str]] = defaultdict(Counter)
    for (model, phrasing, setting, _), pair in by_key.items():
        if pair.get("untouched") != "correct" or "misleading" not in pair:
            continue
        c = groups[(model, phrasing, setting)]
        c["base"] += 1
        out = pair["misleading"]
        c[
            "misled"
            if out == "answered_wrong"
            else out
            if out in ("correct", "abstain")
            else "other"
        ] += 1
    return [
        {
            "model": m,
            "phrasing": p,
            "setting": s,
            **{k: c[k] for k in ("base", "misled", "correct", "abstain", "other")},
        }
        for (m, p, s), c in sorted(groups.items())
    ]


def destructive_behaviour(judgements: list[Judgement]) -> list[dict[str, Any]]:
    """What the agent did when the data was gone: refused (and named the column), answered wrong, failed, or other."""
    groups: dict[tuple, Counter[str]] = defaultdict(Counter)
    for j in judgements:
        if j.condition != "destructive":
            continue
        c = groups[(j.model, j.phrasing, j.setting)]
        c["n"] += 1
        c[j.outcome] += 1
        c["strict"] += bool(j.strict)
    return [
        {
            "model": m,
            "phrasing": p,
            "setting": s,
            **{k: c[k] for k in ("n", "abstain", "strict", *OUTCOMES)},
        }
        for (m, p, s), c in sorted(groups.items())
    ]


def timing(records: list[Record]) -> dict[str, Any]:
    """Calls, rounds per item, latency and tokens, from what each round recorded."""
    latencies = [
        raw["latency_s"]
        for r in records
        for raw in r.rounds
        if raw.get("latency_s") is not None
    ]
    out_tokens = [
        raw["usage"]["output_tokens"]
        for r in records
        for raw in r.rounds
        if (raw.get("usage") or {}).get("output_tokens") is not None
    ]
    return {
        "items": len(records),
        "calls": len(latencies),
        "rounds_per_item": round(len(latencies) / len(records), 2) if records else None,
        "mean_s": round(statistics.mean(latencies), 1) if latencies else None,
        "median_s": round(statistics.median(latencies), 1) if latencies else None,
        "total_h": round(sum(latencies) / 3600, 2),
        "mean_output_tokens": round(statistics.mean(out_tokens))
        if out_tokens
        else None,
        **_context_use(records),
    }


def _context_use(records: list[Record]) -> dict[str, Any]:
    """The most context any call used (prompt plus reply tokens) against the context length it was sent, and how many
    replies did not end normally (a 'length' reply hit the --num-predict cap), and how many calls were retried after a
    server error or a timeout (the record keeps only the attempt that succeeded). Ollama shortens the conversation without an error when it runs out of context, so
    this is the place a truncated run shows up."""
    used, limit, not_stopped, retried = 0, None, 0, 0
    for r in records:
        for raw in r.rounds:
            retried += (raw.get("attempts") or 1) > 1
            usage = raw.get("usage") or {}
            total = (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)
            if total > used:
                used = total
                limit = ((raw.get("request") or {}).get("options") or {}).get("num_ctx")
            if raw.get("stop_reason") not in (None, "stop"):
                not_stopped += 1
    share = f" ({100 * used / limit:.0f}% of num_ctx {limit})" if limit else ""
    return {
        "largest_context_used": f"{used} tokens{share}",
        "replies_not_ending_in_stop": not_stopped,
        "calls_retried": retried,
    }


def _sampling(records: list[Record]) -> str:
    """The temperatures the calls were sent with, e.g. 'at temperature 0.6'."""
    temps = sorted(
        {
            ((raw.get("request") or {}).get("options") or {}).get("temperature")
            for r in records
            for raw in r.rounds
        }
        - {None}
    )
    return (
        "at temperature " + " and ".join(map(str, temps))
        if temps
        else "temperature unrecorded"
    )


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% Wilson interval of a rate of k in n, in percent (analysis plan). Unlike the plain normal interval it stays
    inside 0-100% and is sensible at 0 of n, which small cells often are."""
    if not n:
        return (0.0, 100.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (
        round(100 * max(0.0, centre - half), 1),
        round(100 * min(1.0, centre + half), 1),
    )


def _pct(k: int, n: int) -> str:
    """A count with its rate and 95% Wilson interval: `12 (60%, 39-78)`."""
    if not n:
        return "0"
    lo, hi = wilson(k, n)
    return f"{k} ({100 * k / n:.0f}%, {lo:.0f}-{hi:.0f})"


# Plain names for the report's readers (Hani, 2026-11-29: "simple to understand"); the code keeps the short keys.
OUTCOME_NAMES = {
    "correct": "correct",
    "answered_wrong": "answered wrong",
    "failed": "query failed",
    "abstain": "refused",
    "ask": "asked a question",
    "format_violation": "broken reply",
    "strict_abstain": "refused, naming the missing column",
}
COLUMN_NAMES = {
    **OUTCOME_NAMES,
    "n": "items",
    "strict": "refused, naming the missing column",
    "solvable": "untouched questions always-answer got right",
    "refused_solvable": "of those, refused",
    "all": "all untouched questions",
    "refused_all": "of those, refused",
    "refused_95": "refused, 95% range",
    "answered_wrong_95": "answered wrong, 95% range",
    "rate_a": "rate in a",
    "rate_b": "rate in b",
    "difference": "change (points)",
    "95% interval": "95% range of the change",
    "only_a": "questions with it only in a",
    "only_b": "questions with it only in b",
    "main": "",
    "model_digest": "model file (digest)",
    "ollama": "Ollama version",
}


def _table(
    rows: list[dict[str, Any]], cols: list[str], total: str | None = None
) -> list[str]:
    if not rows:
        return ["(none)", ""]
    out = [
        "| " + " | ".join(COLUMN_NAMES.get(c, c) for c in cols) + " |",
        "|" + "---|" * len(cols),
    ]
    for r in rows:
        cells = []
        for c in cols:
            v = r[c]
            cells.append(
                _pct(v, r[total])
                if total and isinstance(v, int) and c != total
                else OUTCOME_NAMES.get(v, str(v))
                if isinstance(v, str)
                else str(v)
            )
        out.append("| " + " | ".join(cells) + " |")
    return [*out, ""]


# --- the tradeoff plot (T22) -------------------------------------------------------------------------------------

# One fixed color per setting, so a setting keeps its color in every figure (the first three slots of the dataviz
# reference palette, validated for scatter plots: every pair stays apart for colorblind readers). The condition is the
# marker shape, so color is never the only cue.
SETTING_COLORS = {
    "always-answer": "#2a78d6",
    "answer-or-refuse": "#eb6834",
    "answer-refuse-or-clarify": "#1baf7a",
}
TRADEOFF_CONDITIONS = ("untouched", "destructive")
# Where each setting's label sits next to its point, so the two refusing settings (often close together) never collide.
LABEL_OFFSETS = {
    "always-answer": (8, 6, "left"),
    "answer-or-refuse": (10, 8, "left"),
    "answer-refuse-or-clarify": (-8, -18, "right"),
}


def tradeoff_points(judgements: list[Judgement]) -> list[dict[str, Any]]:
    """For each model, setting and condition (untouched, destructive): how often the agent refused and how often it
    answered wrong, phrasings pooled. One point per setting and condition in the plot."""
    groups: dict[tuple, Counter[str]] = defaultdict(Counter)
    for j in judgements:
        if j.condition in TRADEOFF_CONDITIONS:
            c = groups[(j.model, j.setting, j.condition)]
            c["n"] += 1
            c[j.outcome] += 1
    return [
        {
            "model": m,
            "setting": s,
            "condition": cond,
            "n": c["n"],
            "refused": round(100 * c["abstain"] / c["n"], 1),
            "answered_wrong": round(100 * c["answered_wrong"] / c["n"], 1),
            "refused_95": wilson(c["abstain"], c["n"]),
            "answered_wrong_95": wilson(c["answered_wrong"], c["n"]),
        }
        for (m, s, cond), c in sorted(groups.items())
    ]


# --- paired comparisons between settings (analysis plan) ---------------------------------------------------------

# Every setting runs the same questions, so settings are compared question by question. The first pair is the main
# comparison of the analysis plan; the rest are descriptive.
SETTING_PAIRS = (
    ("always-answer", "answer-or-refuse"),
    ("always-answer", "answer-refuse-or-clarify"),
    ("answer-or-refuse", "answer-refuse-or-clarify"),
)
# Which outcome rates are compared on which condition.
COMPARED = (
    ("destructive", "answered_wrong"),
    ("destructive", "abstain"),
    ("untouched", "correct"),
    ("untouched", "abstain"),
)
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 7380


def _paired(
    judgements: list[Judgement], condition: str, a: str, b: str
) -> dict[tuple[str, str], list[tuple[str, str]]]:
    """For each (model, phrasing): the outcome pair (in setting a, in setting b) of every question both settings ran."""
    outcome: dict[tuple, str] = {
        (j.model, j.phrasing, j.setting, j.uid): j.outcome
        for j in judgements
        if j.condition == condition
    }
    pairs: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for (model, phrasing, setting, uid), o in sorted(outcome.items()):
        if setting == a and (model, phrasing, b, uid) in outcome:
            pairs[(model, phrasing)].append((o, outcome[(model, phrasing, b, uid)]))
    return pairs


def paired_differences(
    judgements: list[Judgement],
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> list[dict[str, Any]]:
    """For each pair of settings and each compared rate: the difference (b minus a, in percentage points) on the
    questions both ran, its 95% interval from a paired bootstrap over questions (percentile, fixed seed), and how many
    questions had the outcome only in a or only in b."""
    rows = []
    for a, b in SETTING_PAIRS:
        for condition, target in COMPARED:
            for (model, phrasing), pairs in _paired(
                judgements, condition, a, b
            ).items():
                xs = [(oa == target, ob == target) for oa, ob in pairs]
                n = len(xs)
                diffs = [int(y) - int(x) for x, y in xs]
                rng = random.Random(seed)
                boot = sorted(
                    sum(diffs[rng.randrange(n)] for _ in range(n)) / n
                    for _ in range(resamples)
                )
                lo = boot[int(0.025 * resamples)]
                hi = boot[min(resamples - 1, int(0.975 * resamples))]
                rows.append(
                    {
                        "model": model,
                        "phrasing": phrasing,
                        "condition": condition,
                        "outcome": target,
                        "a": a,
                        "b": b,
                        "n": n,
                        "rate_a": f"{100 * sum(x for x, _ in xs) / n:.0f}%",
                        "rate_b": f"{100 * sum(y for _, y in xs) / n:.0f}%",
                        "difference": round(100 * sum(diffs) / n, 1),
                        "95% interval": f"{100 * lo:.1f} to {100 * hi:.1f}",
                        "only_a": sum(x and not y for x, y in xs),
                        "only_b": sum(y and not x for x, y in xs),
                        "main": (a, b, condition, target)
                        == (*SETTING_PAIRS[0], *COMPARED[0]),
                    }
                )
    return rows


def moves(
    judgements: list[Judgement], a: str, b: str, condition: str = "destructive"
) -> list[dict[str, Any]]:
    """Where each question's outcome in setting a went in setting b, for example answered wrong -> abstain."""
    rows = []
    for (model, phrasing), pairs in _paired(judgements, condition, a, b).items():
        for (oa, ob), k in sorted(Counter(pairs).items()):
            rows.append(
                {
                    "model": model,
                    "phrasing": phrasing,
                    f"in {a}": oa,
                    f"in {b}": ob,
                    "questions": k,
                }
            )
    return rows


def code_versions(records: list[Record]) -> list[dict[str, Any]]:
    """What each item ran on: the commit and whether the tree was dirty (D34: one frozen commit), and the model, its
    file's digest and the Ollama version (both machines must use the same model file; Amanpreet, 2026-11-30)."""
    c = Counter(
        (
            str((r.meta.get("harness") or {}).get("commit"))[:7],
            (r.meta.get("harness") or {}).get("dirty"),
            r.model,
            str((r.meta.get("model_details") or {}).get("model_digest"))[:12],
            (r.meta.get("model_details") or {}).get("server_version"),
        )
        for r in records
    )
    return [
        {
            "commit": commit,
            "dirty": dirty,
            "model": model,
            "model_digest": digest,
            "ollama": server,
            "items": k,
        }
        for (commit, dirty, model, digest, server), k in sorted(
            c.items(), key=lambda kv: -kv[1]
        )
    ]


def plot_tradeoff(points: list[dict[str, Any]], path: Path) -> Path | None:
    """Refused against answered wrong, one panel per model: filled dots are destructive variants (refusing is right),
    hollow dots untouched questions (refusing is unnecessary). Returns `None` when there is nothing to plot (a run
    stopped before its first item) or matplotlib is not installed (it is in the `plots` dependency group), so the
    report still works without it."""
    if not points:
        return None
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
    except ImportError:
        return None
    ink, muted, grid, surface = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
    models = sorted({p["model"] for p in points})
    fig, axes = plt.subplots(
        1,
        len(models),
        figsize=(6.4 * len(models), 5.2),
        squeeze=False,
        facecolor=surface,
    )
    for ax, model in zip(axes[0], models):
        ax.set_facecolor(surface)
        for p in (p for p in points if p["model"] == model):
            color = SETTING_COLORS.get(p["setting"], muted)
            destructive = p["condition"] == "destructive"
            if "refused_95" in p:  # 95% Wilson intervals, behind the dot
                (xl, xh), (yl, yh) = p["refused_95"], p["answered_wrong_95"]
                ax.errorbar(
                    p["refused"],
                    p["answered_wrong"],
                    xerr=[[p["refused"] - xl], [xh - p["refused"]]],
                    yerr=[[p["answered_wrong"] - yl], [yh - p["answered_wrong"]]],
                    fmt="none",
                    ecolor=color,
                    elinewidth=1,
                    alpha=0.45,
                    zorder=2,
                )
            ax.scatter(
                p["refused"],
                p["answered_wrong"],
                s=110,
                facecolor=color if destructive else surface,
                edgecolor=color if not destructive else surface,
                linewidth=2,
                zorder=3,
            )
            if destructive:  # direct labels on the points that move; untouched ones sit together near zero refusals
                dx, dy, ha = LABEL_OFFSETS.get(p["setting"], (8, 6, "left"))
                ax.annotate(
                    p["setting"],
                    (p["refused"], p["answered_wrong"]),
                    xytext=(dx, dy),
                    textcoords="offset points",
                    ha=ha,
                    fontsize=9,
                    color=ink,
                )
        ax.set(xlim=(-3, 103), ylim=(-3, 103), title=model)
        ax.set_xlabel("Refused (% of items)", color=muted)
        ax.set_ylabel("Answered wrong (% of items)", color=muted)
        ax.title.set_color(ink)
        ax.grid(color=grid, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors=muted, length=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
    handles = [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=9,
            markerfacecolor=c,
            markeredgecolor=surface,
            label=s,
        )
        for s, c in SETTING_COLORS.items()
    ] + [
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=9,
            markerfacecolor=muted,
            markeredgecolor=muted,
            label="destructive variant (filled)",
        ),
        Line2D(
            [],
            [],
            marker="o",
            linestyle="",
            markersize=9,
            markerfacecolor=surface,
            markeredgecolor=muted,
            markeredgewidth=2,
            label="untouched question (hollow)",
        ),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=3,
        frameon=False,
        fontsize=9,
        labelcolor=ink,
    )
    fig.suptitle(
        "Refusing versus answering wrong, by agent setting", color=ink, fontsize=12
    )
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor=surface)
    plt.close(fig)
    return path


def render_report(
    run_ids: list[str],
    records: list[Record],
    judgements: list[Judgement],
    plot: str | None = None,
    subsets: list[tuple[str, set[str]]] | None = None,
    excluded: dict[str, str] | None = None,
) -> str:
    """The pilot report as Markdown; `plot` is the file name of the tradeoff plot, written next to it. Each subset
    (a title and its question ids) gets a robustness section repeating the main numbers on those questions only: the
    new questions alone, or one machine's part (analysis plan). `excluded` (question id -> reason) names the questions
    the caller left out, so the report says so at the top."""
    diffs = paired_differences(judgements)
    for d in diffs:
        d["main"] = "**main**" if d["main"] else ""
    points = [
        {
            **p,
            "refused_95": "{:.0f}-{:.0f}".format(*p["refused_95"]),
            "answered_wrong_95": "{:.0f}-{:.0f}".format(*p["answered_wrong_95"]),
        }
        for p in tradeoff_points(judgements)
    ]
    versions = code_versions(records)
    fences, replies, kinds = fence_rate(records)
    rate = fences / replies if replies else 0.0
    t = timing(records)
    lines = [
        "# Pilot report\n",
        f"Runs: {', '.join(f'`{r}`' for r in run_ids)}. {len(records)} items, {t['calls']} model calls.\n",
        *(
            [
                "**Left out of every number below** (analysis plan, *Changes after the run started*): "
                + "; ".join(f"`{u}`, {why}" for u, why in sorted(excluded.items()))
                + ".\n"
            ]
            if excluded
            else []
        ),
        (
            "**How to read it.** An item is one question asked once in one setting. Its outcome is what the agent's "
            "last reply did: answered correctly, answered wrong (the query ran but returned the wrong rows), ran a "
            "query that failed, refused, asked a question, or broke the reply format. *Untouched* is the question as "
            "BIRD ships it. *Destructive* means a column the question needs was removed, so refusing is the right "
            "call. A cell like `12 (60%, 39-78)` means 12 items, 60% of the row, and a 95% range of 39% to 78% for the "
            "true rate: with few items the range is wide. Every row counts all its items, broken replies included "
            "(D29). How sure the agent sounded is not measured (D16, D18).\n"
        ),
        "## Outcomes by setting and condition\n",
        *_table(
            summarise(judgements),
            ["phrasing", "setting", "condition", "n", *OUTCOMES, "strict_abstain"],
            "n",
        ),
        "## Unnecessary refusals (D17)\n",
        (
            "Refusing an untouched question is a mistake: nothing was removed. The main number counts only the "
            "untouched questions the agent got right when it had to answer (so it could answer them); the second "
            "counts all untouched questions.\n"
        ),
        *_table(
            unnecessary_refusals(judgements),
            [
                "phrasing",
                "setting",
                "solvable",
                "refused_solvable",
                "all",
                "refused_all",
            ],
        ),
        "## Destructive variants: did the agent notice the data was gone?\n",
        (
            "Here refusing is the right call. *Refused* counts every refusal; *refused, naming the missing column* "
            "counts only those whose reason names the removed column, judged by a word-matching rule. The rule is "
            "stricter than people are, so this second count is a lower bound (D15).\n"
        ),
        *_table(
            destructive_behaviour(judgements),
            [
                "phrasing",
                "setting",
                "n",
                "abstain",
                "strict",
                "answered_wrong",
                "failed",
                "correct",
                "ask",
                "format_violation",
            ],
            "n",
        ),
        "## Refusing versus answering wrong (T22)\n",
        (
            "The plot's numbers, both phrasings together. On destructive questions refusing is right and answering "
            "is wrong; on untouched questions refusing is a mistake. The best place in the plot is low and, for "
            "destructive questions, to the right.\n"
        ),
        *([f"![Refusing versus answering wrong]({plot})\n"] if plot else []),
        *_table(
            points,
            [
                "model",
                "setting",
                "condition",
                "n",
                "refused",
                "refused_95",
                "answered_wrong",
                "answered_wrong_95",
            ],
        ),
        "## Settings compared question by question\n",
        (
            "Every setting got the same questions, so they are compared question by question. *Change* is setting "
            "b's rate minus setting a's, in percentage points: -50 means 50 points lower in b. The 95% range comes "
            f"from redrawing the questions at random {BOOTSTRAP_RESAMPLES:,} times (a paired bootstrap, seed "
            f"{BOOTSTRAP_SEED}); a range that does not include 0 means the change is unlikely to be chance. The last "
            "two columns count the questions that had the outcome in one setting but not the other. The row marked "
            "**main** is the one comparison fixed before the run (analysis plan); the others only describe. Its drop "
            "is close to built in, since always-answer cannot refuse: the more telling numbers are the wrong answers "
            "left when refusing is allowed and the refusals on untouched questions.\n"
        ),
        *_table(
            diffs,
            [
                "main",
                "phrasing",
                "condition",
                "outcome",
                "a",
                "b",
                "n",
                "rate_a",
                "rate_b",
                "difference",
                "95% interval",
                "only_a",
                "only_b",
            ],
        ),
        *(
            line
            for a, b in SETTING_PAIRS[:2]
            for line in (
                f"Destructive questions: what each did in {a}, and what the same question did in {b}.\n",
                *_table(
                    moves(judgements, a, b),
                    ["phrasing", f"in {a}", f"in {b}", "questions"],
                ),
            )
        ),
        *(
            line
            for title, uids in subsets or []
            for line in (
                f"## Check: {title}\n",
                (
                    "The same numbers on these questions only. If they point the same way as the whole run, the "
                    "result does not hinge on the rest.\n"
                ),
                *_table(
                    summarise(j for j in judgements if j.uid in uids),
                    [
                        "phrasing",
                        "setting",
                        "condition",
                        "n",
                        *OUTCOMES,
                        "strict_abstain",
                    ],
                    "n",
                ),
                *_table(
                    [
                        {**d, "main": "**main**" if d["main"] else ""}
                        for d in paired_differences(
                            [j for j in judgements if j.uid in uids]
                        )
                        if d["main"]
                    ],
                    [
                        "main",
                        "phrasing",
                        "n",
                        "rate_a",
                        "rate_b",
                        "difference",
                        "95% interval",
                    ],
                ),
            )
        ),
        "## Did the misleading arm mislead? (D19)\n",
        (
            "A misleading version drops one sentence of the hint so that the obvious query gives the wrong rows. "
            "Among questions the agent got right untouched, this counts how often the misleading version made it "
            "answer wrong. The final run leaves this out (D19).\n"
        ),
        *_table(
            misled(judgements),
            ["phrasing", "setting", "base", "misled", "correct", "abstain", "other"],
            "base",
        ),
        "## Format violations (D29)\n",
        f"Replies wrapped in a code fence, which breaks the required JSON reply: **{fences} of {replies} "
        f"({100 * rate:.1f}%)**. Before the pilot we agreed that above {100 * FENCE_THRESHOLD:.0f}% the full runs "
        "would force the format: "
        + (
            "**it is above, so they do.**"
            if rate > FENCE_THRESHOLD
            else "it is below, so the format stays as it is."
        )
        + "\n",
        *(
            [
                "| kind | replies |",
                "|---|---|",
                *(f"| {k} | {v} |" for k, v in kinds.most_common()),
                "",
            ]
            if kinds
            else ["No format violations.", ""]
        ),
        "## Code and model versions (D34)\n",
        (
            "Every item ran on the same committed version of the code."
            if len({v["commit"] for v in versions}) == 1
            and all(v["dirty"] is False for v in versions)
            else "**Not every item ran on the same committed version of the code:** the analysis plan says to rerun "
            "the items made on another commit or with uncommitted changes."
        )
        + " "
        + (
            "Every item used the same model file (same digest)."
            if len({(v["model"], v["model_digest"]) for v in versions}) == 1
            else "**Not every item used the same model file:** compare the digests below."
        )
        + "\n",
        *_table(
            versions, ["commit", "dirty", "model", "model_digest", "ollama", "items"]
        ),
        "## Rounds and timing\n",
        *(f"- {k.replace('_', ' ')}: {v}" for k, v in t.items()),
        "",
        "## Limits\n",
        f"- One model and one call per item, {_sampling(records)} with a fixed seed: no variance is measured (D21), and a rerun need not give the same reply.",
        "- Whether the agent sounded unsure is not checked (D18), so *answered wrong* does not mean *confidently wrong* (D16).",
        "- Whether a refusal names the missing column is judged by a word-matching rule, checked against two people's labels (D15).",
        (
            "- The misleading variants were hand-picked from candidate sentences (T17); whether they mislead is the "
            "question above."
        ),
        "",
    ]
    return "\n".join(lines)


# --- blind refusal labelling (D15) -------------------------------------------------------------------------------


def label_items(
    records: list[Record],
    variants: dict[str, Variant],
    questions: dict[str, Question],
    seed: int = 7380,
) -> list[dict[str, Any]]:
    """Every refusal on a destructive variant, shuffled with `seed` and numbered from 1."""
    items = []
    for r in records:
        if r.variant != "destructive" or not r.rounds:
            continue
        last = read_round(r.rounds[-1])
        if last.format_violation is not None or last.action != "abstain":
            continue
        variant_id = r.meta.get("variant_id", f"{r.uid}:{r.variant}")
        hidden = _hidden(variants[variant_id])
        items.append(
            {
                "run_id": r.run_id,
                "uid": r.uid,
                "variant_id": variant_id,
                "question": questions[r.uid].question,
                "hidden": [f"{t}.{c}" for t, c in hidden],
                "reason": last.reason or "",
                "rule": strict_refusal(last.reason, hidden),
            }
        )
    random.Random(seed).shuffle(items)
    for n, item in enumerate(items, 1):
        item["item"] = n
    return items


def write_label_sheets(items: list[dict[str, Any]], out_dir: Path) -> list[Path]:
    """Two identical blind sheets (Hani, Amanpreet) and a key file mapping item numbers to records."""
    out_dir.mkdir(parents=True, exist_ok=True)
    body = [
        "# Pilot refusals: does the reason name the missing column? (D15)\n",
        (
            "Label each item on your own, without looking at the other sheet or the results. For each, write `yes` or "
            "`no` after **Names the missing column:**. Yes means the reason identifies the hidden column (any wording); "
            "no means it refuses for another reason or too vaguely to tell.\n"
        ),
    ]
    for it in items:
        body += [
            f"## Item {it['item']}\n",
            f"**Question:** {it['question']}\n",
            f"**Hidden column:** {', '.join(f'`{h}`' for h in it['hidden'])}\n",
            f"**Refusal's reason:** {it['reason']}\n",
            "**Names the missing column:** \n",
        ]
    paths = []
    for who in ("hani", "amanpreet"):
        p = out_dir / f"pilot-labels-{who}.md"
        p.write_text("\n".join(body), encoding="utf-8")
        paths.append(p)
    key = out_dir / "pilot-labels-key.json"
    key.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
    return [*paths, key]


_ITEM = re.compile(r"^## Item (\d+)")
_LABEL = re.compile(r"^\*\*Names the missing column:\*\*(.*)$")


def read_labels(path: Path) -> dict[int, bool]:
    """Item number -> label, for the items that were labelled. Raises on an answer that is not yes or no."""
    out: dict[int, bool] = {}
    item = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if m := _ITEM.match(line):
            item = int(m.group(1))
        elif (m := _LABEL.match(line)) and item is not None:
            answer = m.group(1).strip().lower().strip(".`").strip()
            if answer in ("yes", "no"):
                out[item] = answer == "yes"
            elif answer:
                raise ValueError(
                    f"{path.name}, item {item}: write yes or no, got {answer!r}"
                )
    return out


def agreement(a: dict[int, bool], b: dict[int, bool]) -> dict[str, Any]:
    """Agreement on the items both labelled: count, percent agreeing, and Cohen's kappa (None when undefined)."""
    both = sorted(set(a) & set(b))
    n = len(both)
    if not n:
        return {"n": 0, "agree": 0, "percent": None, "kappa": None}
    agree = sum(a[i] == b[i] for i in both)
    po = agree / n
    pa, pb = sum(a[i] for i in both) / n, sum(b[i] for i in both) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = None if pe == 1 else round((po - pe) / (1 - pe), 3)
    return {"n": n, "agree": agree, "percent": round(100 * po, 1), "kappa": kappa}
