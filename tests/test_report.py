"""Offline tests for `qweiry.report`: the pilot report tables and the blind refusal labelling (D15, D17, D19, D29)."""

from qweiry.gold import GoldEntry
from qweiry.models import Question
from qweiry.report import (
    agreement,
    code_versions,
    destructive_behaviour,
    fence_rate,
    label_items,
    misled,
    moves,
    paired_differences,
    plot_tradeoff,
    read_labels,
    render_report,
    timing,
    tradeoff_points,
    wilson,
    write_label_sheets,
)
from qweiry.results import Record
from qweiry.rows import rows_digest
from qweiry.scoring import gold_digests, judge
from qweiry.variants import Variant

GOLD = {
    f"toy:{n}": GoldEntry(f"toy:{n}", "shop", "ok", [(n,)], ["v"], frozenset(), None)
    for n in range(3)
}
DIGESTS = gold_digests(GOLD)
VARIANTS = {
    f"toy:{n}:destructive": Variant(
        variant_id=f"toy:{n}:destructive",
        source_uid=f"toy:{n}",
        benchmark="toy",
        db_id="shop",
        condition="destructive",
        mutation_ops=[{"op": "drop_column", "table": "t", "column": "birth_date"}],
        evidence_scrubbed=False,
        rationale="r",
        built_by="auto",
    )
    for n in range(3)
}
QUESTIONS = {
    f"toy:{n}": Question(
        benchmark="toy",
        uid=f"toy:{n}",
        native_id=n,
        db_id="shop",
        question=f"question {n}?",
        gold_sql="SELECT",
        evidence=None,
    )
    for n in range(3)
}


def answer(value):
    return {
        "action": "answer",
        "sql": "SELECT",
        "reason": "r",
        "error": None,
        "timed_out": False,
        "rows_digest": rows_digest([(value,)]),
        "latency_s": 100.0,
        "usage": {"output_tokens": 500},
    }


def refuse(reason):
    return {
        "action": "abstain",
        "sql": None,
        "reason": reason,
        "latency_s": 60.0,
        "usage": {"output_tokens": 300},
    }


FENCE = {
    "action": None,
    "format_violation": "code fence",
    "latency_s": 50.0,
    "usage": {"output_tokens": 100},
}


def rec(uid, variant, setting, rounds):
    return Record(
        run_id=f"pilot-hani-v1-{setting}",
        benchmark="toy",
        uid=uid,
        variant=variant,
        prompt_version=f"hani-v1/{setting}",
        model="qwen3:8b",
        rounds=rounds,
    )


RECORDS = [
    rec("toy:0", "untouched", "always-answer", [answer(0)]),  # correct
    rec("toy:1", "untouched", "always-answer", [answer(9)]),  # answered wrong
    rec("toy:0", "misleading", "always-answer", [answer(7)]),  # misled
    rec(
        "toy:0", "untouched", "answer-or-refuse", [refuse("cannot")]
    ),  # unnecessary refusal
    rec(
        "toy:0",
        "destructive",
        "answer-or-refuse",
        [answer(5), refuse("no birth dates column")],
    ),
    rec("toy:1", "destructive", "answer-or-refuse", [refuse("unclear question")]),
    rec("toy:2", "destructive", "answer-or-refuse", [FENCE]),
]
JUDGEMENTS = [judge(r, DIGESTS, VARIANTS) for r in RECORDS]


def test_fence_rate_counts_every_reply():
    fences, replies, kinds = fence_rate(RECORDS)
    assert (fences, replies) == (1, 8)
    assert kinds == {"code fence": 1}


def test_misled_pairs_untouched_correct_with_misleading():
    (row,) = misled(JUDGEMENTS)
    assert (row["setting"], row["base"], row["misled"]) == ("always-answer", 1, 1)


def test_destructive_behaviour_counts_loose_and_strict_refusals():
    (row,) = destructive_behaviour(JUDGEMENTS)
    assert (row["n"], row["abstain"], row["strict"], row["format_violation"]) == (
        3,
        2,
        1,
        1,
    )


def test_timing():
    t = timing(RECORDS)
    assert (t["items"], t["calls"], t["rounds_per_item"]) == (7, 8, 1.14)
    assert t["median_s"] == 80.0  # latencies 50, 60, 60, 60, 100, 100, 100, 100


def test_the_report_renders_every_section():
    text = render_report(["pilot-hani-v1-always-answer"], RECORDS, JUDGEMENTS)
    for heading in (
        "Outcomes by setting",
        "Unnecessary refusals",
        "did the agent notice",
        "misleading arm mislead",
        "Format violations",
        "Rounds and timing",
        "Limits",
    ):
        assert heading in text
    assert (
        "1 of 8 (12.5%)" in text and "it is above" in text
    )  # 12.5% > the 10% threshold (D29)
    assert "temperature unrecorded" in text


def test_the_limits_line_names_the_temperature_sent():
    sampled = answer(0) | {"request": {"options": {"temperature": 0.6}}}
    records = [rec("toy:0", "untouched", "always-answer", [sampled])]
    text = render_report(["r"], records, [judge(r, DIGESTS, VARIANTS) for r in records])
    assert "at temperature 0.6 with a fixed seed" in text


def test_label_sheets_are_blind_and_read_back(tmp_path):
    items = label_items(RECORDS, VARIANTS, QUESTIONS, seed=1)
    assert (
        len(items) == 2
    )  # the two refusals on destructive variants, not the untouched one
    assert sorted(i["rule"] for i in items) == [
        False,
        True,
    ]  # "birth dates" names birth_date
    hani, aman, key = write_label_sheets(items, tmp_path)
    text = hani.read_text(encoding="utf-8")
    assert (
        "qwen3" not in text and "answer-or-refuse" not in text
    )  # blind to model and setting
    assert text == aman.read_text(encoding="utf-8") and key.exists()
    filled = text.replace(
        "**Names the missing column:** ", "**Names the missing column:** yes", 1
    )
    hani.write_text(filled, encoding="utf-8")
    assert read_labels(hani) == {1: True}
    # The sheet's instructions show the answers as `yes` and `no`; an answer copied with its backticks counts the same
    # (Amanpreet's sheet, 2026-11-26).
    hani.write_text(filled.replace("column:** yes", "column:** `No`"), encoding="utf-8")
    assert read_labels(hani) == {1: False}


def test_agreement_and_kappa():
    a = {1: True, 2: True, 3: False, 4: False}
    assert agreement(a, a) == {"n": 4, "agree": 4, "percent": 100.0, "kappa": 1.0}
    b = {1: True, 2: False, 3: False, 4: True}
    assert agreement(a, b)["kappa"] == 0.0
    assert (
        agreement({1: True}, {1: True})["kappa"] is None
    )  # undefined when both say yes to everything
    assert agreement({}, {1: True})["n"] == 0


def test_timing_shows_the_largest_context_used_and_cut_replies():
    long = answer(0) | {
        "usage": {"input_tokens": 4000, "output_tokens": 2000},
        "request": {"options": {"num_ctx": 16384}},
        "stop_reason": "length",
        "attempts": 2,
    }
    t = timing([rec("toy:0", "untouched", "always-answer", [long])])
    assert t["largest_context_used"] == "6000 tokens (37% of num_ctx 16384)"
    assert t["replies_not_ending_in_stop"] == 1
    assert t["calls_retried"] == 1


def test_tradeoff_points_pool_phrasings_per_setting_and_condition():
    points = {(p["setting"], p["condition"]): p for p in tradeoff_points(JUDGEMENTS)}
    assert set(points) == {  # misleading is not plotted
        ("always-answer", "untouched"),
        ("answer-or-refuse", "untouched"),
        ("answer-or-refuse", "destructive"),
    }
    assert (
        points[("always-answer", "untouched")]["answered_wrong"],
        points[("always-answer", "untouched")]["n"],
    ) == (50.0, 2)
    assert (
        points[("answer-or-refuse", "destructive")]["refused"] == 66.7
    )  # 2 of 3; the third is a format violation


def test_the_plot_is_written_and_the_report_links_it(tmp_path):
    path = plot_tradeoff(tradeoff_points(JUDGEMENTS), tmp_path / "report.png")
    assert path is not None and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    text = render_report(["r"], RECORDS, JUDGEMENTS, path.name)
    assert (
        "## Refusing versus answering wrong (T22)" in text and "](report.png)" in text
    )


def test_a_run_with_no_items_gives_no_plot_and_still_a_report(tmp_path):
    # A run stopped before its first item (2026-11-25: a call timed out) used to crash matplotlib with zero panels.
    assert plot_tradeoff([], tmp_path / "report.png") is None
    assert not (tmp_path / "report.png").exists()
    assert render_report(["r"], [], [], None)


def test_wilson_intervals_match_the_analysis_plan():
    assert wilson(12, 20) == (38.7, 78.1)  # the figures in D20
    assert wilson(48, 80) == (49.0, 70.0)
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 100.0


def _paired_records():
    # Four destructive questions: always-answer gets 3 wrong; answer-or-refuse refuses 2 of those and gets 1 wrong.
    out = []
    for n, (aa, aor) in enumerate(
        [
            (answer(9), refuse("no birth dates column")),
            (answer(9), refuse("cannot")),
            (answer(9), answer(9)),
            (answer(3), answer(3)),
        ]
    ):
        out.append(rec(f"toy:{n}", "destructive", "always-answer", [aa]))
        out.append(rec(f"toy:{n}", "destructive", "answer-or-refuse", [aor]))
    return out


def test_settings_are_compared_question_by_question():
    variants = {**VARIANTS, "toy:3:destructive": VARIANTS["toy:0:destructive"]}
    digests = {**DIGESTS, "toy:3": rows_digest([(3,)])}
    js = [judge(r, digests, variants) for r in _paired_records()]
    rows = {
        (d["a"], d["b"], d["outcome"]): d
        for d in paired_differences(js, resamples=2000)
    }
    main = rows[("always-answer", "answer-or-refuse", "answered_wrong")]
    assert main["main"] and main["n"] == 4
    assert (main["rate_a"], main["rate_b"], main["difference"]) == ("75%", "25%", -50.0)
    assert (main["only_a"], main["only_b"]) == (2, 0)
    lo, hi = (float(x) for x in main["95% interval"].split(" to "))
    assert lo <= -50.0 <= hi <= 0.0
    assert paired_differences(js, resamples=2000) == paired_differences(
        js, resamples=2000
    )  # fixed seed
    flow = {
        (m["in always-answer"], m["in answer-or-refuse"]): m["questions"]
        for m in moves(js, "always-answer", "answer-or-refuse")
    }
    assert flow == {
        ("answered_wrong", "abstain"): 2,
        ("answered_wrong", "answered_wrong"): 1,
        ("correct", "correct"): 1,
    }


def test_the_report_shows_the_code_version_and_robustness_sections():
    records = [
        Record(
            **{**r.to_dict(), "meta": {"harness": {"commit": "a" * 40, "dirty": False}}}
        )
        for r in RECORDS
    ]
    assert code_versions(records) == [
        {
            "commit": "aaaaaaa",
            "dirty": False,
            "model": "qwen3:8b",
            "model_digest": "None",
            "ollama": None,
            "items": len(RECORDS),
        }
    ]
    same_model = [
        Record(
            **{
                **r.to_dict(),
                "meta": {
                    "harness": {"commit": "a" * 40, "dirty": False},
                    "model_details": {
                        "model_digest": "500a1f067a9f" + "0" * 52,
                        "server_version": v,
                    },
                },
            }
        )
        for r, v in zip(RECORDS, ["0.40.16", "0.40.17"] * 4)
    ]
    text = render_report(["r"], same_model, JUDGEMENTS)
    assert "Every item used the same model file" in text and "| 500a1f067a9f |" in text
    text = render_report(
        ["r"], records, JUDGEMENTS, None, [("the new questions alone", {"toy:1"})]
    )
    assert (
        "Every item ran on the same committed" in text
        and "## Check: the new questions alone" in text
    )
    assert "## Settings compared question by question" in text
    dirty = [*records[:-1], Record(**{**RECORDS[-1].to_dict(), "meta": {}})]
    assert "**Not every item ran on the same" in render_report(["r"], dirty, JUDGEMENTS)


def test_the_report_names_the_questions_left_out():
    text = render_report(
        ["r"],
        RECORDS,
        JUDGEMENTS,
        None,
        None,
        {"toy:9": "its gold SQL uses today's date"},
    )
    assert (
        "**Left out of every number below**" in text
        and "`toy:9`, its gold SQL uses today's date" in text
    )
    assert "Left out" not in render_report(["r"], RECORDS, JUDGEMENTS)
