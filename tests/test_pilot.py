"""Offline tests for `qweiry.pilot` and the hand-built-variant helpers in `qweiry.variants`. Each test builds a tiny
`.sqlite` file in `tmp_path`."""

import sqlite3
from pathlib import Path

import pytest

from qweiry.database import Database
from qweiry.gold import build_gold, read_gold
from qweiry.models import Dataset, Question
from qweiry.pilot import (
    QWEN3_SAMPLING,
    _overlap_line,
    apply_review,
    check_code_version,
    extend_sample,
    make_misleading,
    misleading_candidates,
    parse_part,
    pilot_run_ids,
    pilot_sample,
    pilot_variant_ids,
    pilot_variants_path,
    read_pilot_variants,
    read_review,
    read_sample,
    review_sheet_path,
    robustness_subsets,
    run_name,
    run_part,
    ship_results,
    split_part,
    write_review_sheet,
    write_sample,
)
from qweiry.results import Record, ResultsWriter, read_results
from qweiry.variants import add_variants, build_variants, mark_verified, read_variants

DDL = """
CREATE TABLE shops (id INTEGER PRIMARY KEY, city TEXT, rating REAL);
INSERT INTO shops VALUES (1, 'Oslo', 4.5), (2, 'Lima', 3.0);
CREATE TABLE towns (id INTEGER PRIMARY KEY, name TEXT);
INSERT INTO towns VALUES (1, 'Oslo'), (2, 'Lima');
"""
GOLD = "SELECT rating FROM shops WHERE city = 'Oslo'"
EVIDENCE = "good means rating > 4; rating is out of 5; city is where it is"


def question(n, db="a", evidence=EVIDENCE) -> Question:
    return Question(
        benchmark="toy",
        uid=f"toy:{n}",
        native_id=n,
        db_id=db,
        question="?",
        gold_sql=GOLD,
        evidence=evidence,
    )


def make_dataset(tmp_path: Path, questions: list[Question]) -> Dataset:
    dbs = {}
    for db in {q.db_id for q in questions}:
        path = tmp_path / f"{db}.sqlite"
        if not path.exists():
            con = sqlite3.connect(path)
            con.executescript(DDL)
            con.commit()
            con.close()
        dbs[db] = path
    return Dataset("toy", questions, dbs)


@pytest.fixture
def built(tmp_path):
    ds = make_dataset(
        tmp_path,
        [question(0, "a"), question(1, "a"), question(2, "b"), question(3, "b", "x")],
    )
    build_gold(ds, timeout_s=5, root=tmp_path)
    build_variants(ds, timeout_s=5, root=tmp_path)
    return ds, read_variants("toy", tmp_path)


# --- misleading candidates ---------------------------------------------------------------------------------------


def test_candidates_are_defining_sentences():
    assert misleading_candidates(question(0)) == ["good means rating > 4"]
    q = question(0, evidence="rate = a / b; male refers to SEX = 'M'; it is old")
    assert misleading_candidates(q) == ["rate = a / b", "male refers to SEX = 'M'"]


def test_no_candidate_when_removing_it_would_leave_no_evidence():
    assert misleading_candidates(question(0, evidence="rate = a / b")) == []
    assert misleading_candidates(question(0, evidence=None)) == []


def test_a_repeated_sentence_is_not_a_candidate():
    q = question(0, evidence="x = 1. x = 1. y is 2")
    assert misleading_candidates(q) == []


def test_make_misleading_builds_a_hand_built_record(tmp_path):
    ds = make_dataset(tmp_path, [question(0)])
    schema = Database.from_dataset(ds, "a").get_schema()
    v = make_misleading(
        question(0), schema, "good means rating > 4", "the obvious guess"
    )
    assert v.variant_id == "toy:0:misleading"
    assert v.mutation_ops == [
        {"op": "redact_evidence", "text": "good means rating > 4"}
    ]
    assert (v.built_by, v.evidence_scrubbed, v.verified) == ("hani", True, False)
    with pytest.raises(ValueError):
        make_misleading(question(0), schema, "not in the evidence", "x")


# --- the sample --------------------------------------------------------------------------------------------------


def test_the_sample_is_spread_over_databases_and_repeatable(built):
    ds, variants = built
    sample = pilot_sample(ds, variants, n=2, seed=1)
    assert len(sample) == 2
    assert {s.split(":")[1] in {"0", "1"} for s in sample} == {
        True,
        False,
    }  # one from a, one from b
    assert sample == pilot_sample(ds, variants, n=2, seed=1)


def test_the_sample_needs_a_destructive_variant_and_a_misleading_candidate(built):
    ds, variants = built
    assert "toy:3" not in pilot_sample(
        ds, variants, n=10
    )  # its evidence has no candidate
    assert len(pilot_sample(ds, variants, n=10)) == 3  # stops when nothing is left


# --- the sheet and the hand-built records ------------------------------------------------------------------------


def test_the_review_sheet_lists_each_question(built, tmp_path):
    ds, variants = built
    path = write_review_sheet(ds, variants, ["toy:0", "toy:2"], root=tmp_path)
    assert path == review_sheet_path("toy", tmp_path)
    text = path.read_text(encoding="utf-8")
    assert "`toy:0`" in text and "`toy:2`" in text
    assert '1. "good means rating > 4"' in text
    # The hidden column is shops.rating (the gold query's output), which holds numbers.
    assert "not checked" in text


def test_the_overlap_hint_finds_a_text_copy_of_the_hidden_column(built):
    ds, _ = built
    line = _overlap_line(ds.databases["a"], "shops", "city")
    assert "`towns.name` 100%" in line and "few values" in line


def test_add_and_verify_hand_built_variants(built, tmp_path):
    ds, _ = built
    schema = Database.from_dataset(ds, "a").get_schema()
    add_variants(
        ds,
        [make_misleading(question(0), schema, "good means rating > 4", "r")],
        tmp_path,
    )
    mark_verified(ds, ["toy:0:misleading", "toy:0:destructive"], tmp_path)
    stored = read_variants("toy", tmp_path)
    assert stored["toy:0:misleading"].verified and stored["toy:0:destructive"].verified
    assert not stored["toy:1:destructive"].verified
    ids = list(stored)
    assert (
        ids.index("toy:0:destructive")
        < ids.index("toy:0:misleading")
        < ids.index("toy:1:untouched")
    )
    with pytest.raises(KeyError):
        mark_verified(ds, ["toy:9:destructive"], tmp_path)


def test_a_real_run_needs_every_variant_present_and_verified(built, tmp_path):
    ds, variants = built
    conds = ("untouched", "destructive", "misleading")
    with pytest.raises(ValueError, match="not ready"):
        pilot_variant_ids(variants, ["toy:0"], conds, dry_run=False)
    assert pilot_variant_ids(variants, ["toy:0"], conds, dry_run=True) == [
        "toy:0:untouched",
        "toy:0:destructive",
    ]
    schema = Database.from_dataset(ds, "a").get_schema()
    add_variants(
        ds,
        [make_misleading(question(0), schema, "good means rating > 4", "r")],
        tmp_path,
    )
    mark_verified(
        ds, ["toy:0:destructive"], tmp_path
    )  # misleading: the pilot tests it (D10, D19)
    ready = read_variants("toy", tmp_path)
    assert len(pilot_variant_ids(ready, ["toy:0"], conds, dry_run=False)) == 3


# --- applying a filled review sheet ------------------------------------------------------------------------------


def fill(path, answers):
    """Write `answers[uid] = (verdict line, pick line)` into a sheet, the way Hani would."""
    out, uid = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            uid = line.split("`")[1]
        if line.startswith("**Destructive verdict:**") and uid in answers:
            line = "**Destructive verdict:** " + answers[uid][0]
        if line.startswith("**Misleading pick:**") and uid in answers:
            line = "**Misleading pick:** " + answers[uid][1]
        out.append(line)
    path.write_text("\n".join(out), encoding="utf-8")


@pytest.fixture
def sheet(built, tmp_path):
    ds, variants = built
    uids = pilot_sample(ds, variants, n=2, seed=1)
    write_sample("toy", 1, uids, root=tmp_path)
    return ds, uids, write_review_sheet(ds, variants, uids, root=tmp_path)


def test_read_review_parses_each_answer_form(sheet):
    _, uids, path = sheet
    fill(
        path,
        {
            uids[0]: ("verified", "1 the obvious guess uses rating >= 4"),
            uids[1]: ("reject towns.name", "none"),
        },
    )
    a, b = read_review(path)
    assert (a.verdict, a.pick, a.why) == (
        "verified",
        1,
        "the obvious guess uses rating >= 4",
    )
    assert (b.verdict, b.verdict_note, b.pick) == ("reject", "towns.name", "none")


def test_a_malformed_answer_raises(sheet):
    _, uids, path = sheet
    fill(path, {uids[0]: ("maybe", "1 x")})
    with pytest.raises(ValueError, match="verified' or 'reject"):
        read_review(path)


def test_apply_review_builds_verifies_and_replaces(sheet, tmp_path):
    ds, uids, path = sheet
    keep, drop = uids
    fill(
        path,
        {
            keep: ("verified", "1 the obvious guess"),
            drop: ("reject other route", "none"),
        },
    )
    out = apply_review(ds, path, root=tmp_path)
    assert out.accepted == [keep] and out.rejected == [drop] and not out.incomplete
    stored = read_variants("toy", tmp_path)
    assert stored[f"{keep}:destructive"].verified
    assert stored[f"{keep}:misleading"].mutation_ops == [
        {"op": "redact_evidence", "text": "good means rating > 4"}
    ]
    assert stored[f"{keep}:misleading"].rationale == "the obvious guess"
    sample = read_sample("toy", tmp_path)
    new = out.replacements[drop]
    assert sample["uids"] == [keep, new] or sample["uids"] == [new, keep]
    assert sample["rejected"] == [
        {"uid": drop, "why": "destructive rejected: other route"}
    ]
    assert new is None or out.new_sheet.exists()
    assert (
        apply_review(ds, path, root=tmp_path).rejected == []
    )  # running it again changes nothing more


def test_nothing_is_applied_when_one_answer_is_wrong(sheet, tmp_path):
    ds, uids, path = sheet
    fill(
        path, {uids[0]: ("verified", "9 out of range"), uids[1]: ("verified", "1 fine")}
    )
    with pytest.raises(ValueError, match="nothing applied"):
        apply_review(ds, path, root=tmp_path)
    assert not any(v.verified for v in read_variants("toy", tmp_path).values())


def test_an_empty_line_leaves_the_question_for_later(sheet, tmp_path):
    ds, uids, path = sheet
    fill(path, {uids[0]: ("verified", "")})
    out = apply_review(ds, path, root=tmp_path)
    assert set(out.incomplete) == set(uids) and not out.accepted


def test_the_review_keeps_the_tracked_pilot_file_current(sheet, tmp_path):
    ds, uids, path = sheet
    keep, drop = uids
    fill(
        path,
        {
            keep: ("verified", "1 the obvious guess"),
            drop: ("reject other route", "none"),
        },
    )
    apply_review(ds, path, root=tmp_path)
    tracked = read_pilot_variants("toy", tmp_path)
    sample = read_sample("toy", tmp_path)["uids"]
    assert (
        pilot_variants_path("toy", tmp_path)
        == tmp_path / "pilot" / "toy" / "variants.jsonl"
    )
    assert {v.source_uid for v in tracked.values()} == set(
        sample
    )  # the replacement is in, the reject is out
    assert tracked[f"{keep}:misleading"].built_by == "hani"
    assert tracked[f"{keep}:destructive"].verified
    assert f"{drop}:destructive" not in tracked


def test_a_kept_question_without_a_misleading_pick_stays_in_the_pilot(sheet, tmp_path):
    ds, uids, path = sheet
    fill(path, {u: ("verified", "none") for u in uids})
    out = apply_review(ds, path, root=tmp_path)
    assert (
        sorted(out.accepted) == sorted(uids)
        and out.misleading == []
        and out.rejected == []
    )
    assert read_sample("toy", tmp_path)["uids"] == uids  # nothing replaced
    tracked = read_pilot_variants("toy", tmp_path)
    assert all(tracked[f"{u}:destructive"].verified for u in uids)
    assert not any(v.condition == "misleading" for v in tracked.values())
    # a real run takes untouched and destructive, and runs misleading only where it exists
    conds = ("untouched", "destructive", "misleading")
    assert len(pilot_variant_ids(tracked, uids, conds, dry_run=False)) == 2 * len(uids)


# --- run names and sampling --------------------------------------------------------------------------------------


def test_a_tag_keeps_test_runs_apart_from_the_pilot():
    assert run_name("hani-v1", "always-answer") == "pilot-hani-v1-always-answer"
    assert (
        run_name("hani-v1", "always-answer", dry=True, tag="gpu")
        == "pilot-hani-v1-always-answer-gpu-dry"
    )
    names = [
        "pilot-hani-v1-always-answer",
        "pilot-hani-v1-always-answer-dry",
        "pilot-hani-v1-always-answer-gpu",
        "pilot-hani-formal-v1-answer-or-refuse-short",
        "pilot-report",
    ]
    assert pilot_run_ids(names) == ["pilot-hani-v1-always-answer"]
    assert pilot_run_ids(names, dry=True) == ["pilot-hani-v1-always-answer-dry"]
    assert pilot_run_ids(names, tag="gpu") == ["pilot-hani-v1-always-answer-gpu"]
    assert pilot_run_ids(names, tag="short") == [
        "pilot-hani-formal-v1-answer-or-refuse-short"
    ]


def test_a_split_run_names_its_part_and_the_report_reads_both_parts():
    assert (
        run_name("hani-v1", "always-answer", tag="final", part=(1, 2))
        == "pilot-hani-v1-always-answer-final-part1of2"
    )
    assert run_part("pilot-hani-v1-always-answer-final-part2of2") == (2, 2)
    assert run_part("pilot-hani-v1-always-answer-final") is None
    names = [
        "pilot-hani-v1-always-answer-final-part1of2",
        "pilot-hani-v1-always-answer-final-part2of2",
        "pilot-hani-v1-always-answer-gpu",
        "pilot-hani-v1-always-answer-final-part1of2-dry",
    ]
    assert pilot_run_ids(names, tag="final") == names[:2]
    assert pilot_run_ids(names, tag="final", dry=True) == [names[3]]
    assert pilot_run_ids(names) == []


def test_parts_interleave_and_cover_every_question_once():
    uids = [f"q{i}" for i in range(7)]
    one, two = split_part(uids, parse_part("1/2")), split_part(uids, parse_part("2/2"))
    assert one == ["q0", "q2", "q4", "q6"] and two == ["q1", "q3", "q5"]
    with pytest.raises(ValueError):
        parse_part("3/2")


def test_a_run_refuses_a_dirty_tree_or_another_commit(tmp_path):
    run_id = "pilot-hani-v1-always-answer-final"
    with pytest.raises(ValueError, match="uncommitted"):
        check_code_version({"commit": "a" * 40, "dirty": True}, [run_id], root=tmp_path)
    check_code_version(
        {"commit": "a" * 40, "dirty": True}, [run_id], allow_dirty=True, root=tmp_path
    )
    with ResultsWriter(run_id, tmp_path) as w:
        w.append(
            Record(
                run_id=run_id,
                benchmark="toy",
                uid="toy:0",
                variant="untouched",
                prompt_version="hani-v1/always-answer",
                model="m",
                meta={"harness": {"commit": "b" * 40, "dirty": False}},
            )
        )
    check_code_version({"commit": "b" * 40, "dirty": False}, [run_id], root=tmp_path)
    with pytest.raises(ValueError, match="started on commit bbbbbbb"):
        check_code_version(
            {"commit": "a" * 40, "dirty": False}, [run_id], root=tmp_path
        )


def test_the_report_checks_the_new_questions_and_each_part():
    def r(uid, part):
        run_id = run_name("hani-v1", "always-answer", tag="final", part=part)
        return Record(
            run_id=run_id,
            benchmark="toy",
            uid=uid,
            variant="untouched",
            prompt_version="hani-v1/always-answer",
            model="m",
        )

    records = [r("toy:0", (1, 2)), r("toy:1", (2, 2)), r("toy:2", (1, 2))]
    subsets = dict(robustness_subsets(records, ["toy:0"]))
    assert subsets["the 2 new questions alone, without the pilot's"] == {
        "toy:1",
        "toy:2",
    }
    assert subsets["part 1 of 2 (one machine)"] == {"toy:0", "toy:2"}
    assert subsets["part 2 of 2 (one machine)"] == {"toy:1"}
    assert (
        robustness_subsets(records[:1], ["toy:0"]) == []
    )  # the pilot alone: nothing to split


def test_thinking_never_samples_greedily():
    assert (
        QWEN3_SAMPLING[True]["temperature"] > 0
    )  # Qwen: no greedy decoding with thinking on


# --- shipping results with the code ------------------------------------------------------------------------------


def test_shipped_runs_and_gold_read_back_without_the_data_directory(sheet, tmp_path):
    _, uids, _ = sheet
    run_id = "pilot-hani-v1-always-answer-cpu"
    with ResultsWriter(run_id, tmp_path) as w:
        w.append(
            Record(
                run_id=run_id,
                benchmark="toy",
                uid=uids[0],
                variant="untouched",
                prompt_version="hani-v1/always-answer",
                model="m",
                rounds=[],
            )
        )
    target = ship_results("toy", [run_id], root=tmp_path, data_root=tmp_path)
    assert target == tmp_path / "pilot" / "toy"
    assert [r.uid for r in read_results(run_id, target).records] == [uids[0]]
    assert set(read_gold("toy", target)) == set(
        uids
    )  # only the sample's gold rows travel
    with pytest.raises(FileNotFoundError):
        ship_results("toy", ["pilot-missing"], root=tmp_path, data_root=tmp_path)


# --- growing the sample ------------------------------------------------------------------------------------------


def test_extend_keeps_the_sample_and_adds_reviewable_questions(sheet, tmp_path):
    ds, uids, _ = sheet
    new, path = extend_sample(ds, 4, root=tmp_path)
    sample = read_sample("toy", tmp_path)
    # toy:3 has no misleading candidate; without the filter it is now eligible
    assert sample["uids"][:2] == uids and set(sample["uids"]) == {
        "toy:0",
        "toy:1",
        "toy:2",
        "toy:3",
    }
    assert sample["needs_misleading_candidate"] is False
    assert (
        sample["pilot_uids"] == uids
    )  # the pilot's own questions, for the report's new-questions-only check
    write_sample(
        "toy",
        sample["seed"],
        sample["uids"],
        sample["rejected"],
        tmp_path,
        False,
        sample["pilot_uids"],
        [{"uid": "toy:3", "why": "gold uses today's date"}],
    )
    assert read_sample("toy", tmp_path)["excluded"] == [
        {"uid": "toy:3", "why": "gold uses today's date"}
    ]
    assert path.exists() and all(
        f"`{u}`" in path.read_text(encoding="utf-8") for u in new
    )
    assert extend_sample(ds, 4, root=tmp_path) == ([], None)  # nothing left to add
    # the new destructive variants are not verified, so a real run refuses them until the review
    with pytest.raises(ValueError, match="not ready"):
        pilot_variant_ids(
            read_variants("toy", tmp_path),
            new,
            ("untouched", "destructive"),
            dry_run=False,
        )
