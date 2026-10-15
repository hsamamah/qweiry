"""Tests for qweiry.results. No real data needed."""

import json

import pytest

from qweiry.results import (
    Record,
    ResultsWriter,
    close_run_logger,
    completed_keys,
    completed_uids,
    get_run_logger,
    log_path,
    read_results,
    results_path,
)

RUN = "r1"


def rec(uid="bird:0", variant="untouched", **kw):
    base = {
        "run_id": RUN,
        "benchmark": "bird",
        "uid": uid,
        "variant": variant,
        "prompt_version": "pilot-v1",
        "model": "m",
        "outcome": "correct",
        "rounds": [
            {"reply": "SELECT 1", "sql": "SELECT 1", "error": None, "rows_read": 1}
        ],
    }
    base.update(kw)
    return Record(**base)


def test_round_trip(tmp_path):
    a, b = rec("bird:0"), rec("bird:1", "destructive", outcome="abstained")
    with ResultsWriter(RUN, tmp_path) as w:
        w.extend([a, b])
    got = read_results(RUN, tmp_path)
    assert got.records == [a, b]
    assert not got.truncated
    assert results_path(RUN, tmp_path) == tmp_path / "results" / "r1.jsonl"
    # one JSON object per line
    lines = results_path(RUN, tmp_path).read_text().splitlines()
    assert [json.loads(x)["uid"] for x in lines] == ["bird:0", "bird:1"]


def test_meta_round_trips_and_defaults_empty(tmp_path):
    a = rec("bird:0", meta={"fk_cue_tier": "no_cue", "tokens": {"prompt": 10}})
    b = rec("bird:1")
    with ResultsWriter(RUN, tmp_path) as w:
        w.extend([a, b])
    got = read_results(RUN, tmp_path).records
    assert got == [a, b] and got[1].meta == {}


def test_missing_file_is_empty_run(tmp_path):
    assert read_results(RUN, tmp_path).records == []
    assert completed_uids(RUN, tmp_path) == set()


def test_killed_mid_line_then_reread_and_resume(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0"))
        w.append(rec("bird:1"))
    path = results_path(RUN, tmp_path)
    full = path.read_bytes()
    path.write_bytes(
        full + b'{"run_id":"r1","benchmark":"bird","uid":"bi'
    )  # killed mid-write
    got = read_results(RUN, tmp_path)
    assert [r.uid for r in got.records] == ["bird:0", "bird:1"]
    assert got.truncated is True
    assert got.truncated_text.startswith('{"run_id"')
    assert completed_uids(RUN, tmp_path) == {"bird:0", "bird:1"}
    # resuming: the writer drops the fragment, so the new record is not glued to it
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:2"))
    got = read_results(RUN, tmp_path)
    assert [r.uid for r in got.records] == ["bird:0", "bird:1", "bird:2"]
    assert not got.truncated


def test_a_torn_tail_that_is_valid_json_but_not_a_record_raises_value_error(tmp_path):
    path = results_path(RUN, tmp_path)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"{}")
    with pytest.raises(ValueError, match="line 1"):
        read_results(RUN, tmp_path)


@pytest.mark.parametrize("line", ["[1, 2]", "123", '"text"', "null"])
def test_a_line_that_is_json_but_not_an_object_is_corruption(tmp_path, line):
    path = results_path(RUN, tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(line + "\n" + json.dumps(rec("bird:1").to_dict()) + "\n")
    with pytest.raises(ValueError, match="line 1"):
        read_results(RUN, tmp_path)


def test_a_record_with_unknown_keys_is_kept_not_fatal(tmp_path):
    # A newer shape must not make resume raise, and must not lose the extra data.
    path = results_path(RUN, tmp_path)
    path.parent.mkdir(parents=True)
    data = rec("bird:0").to_dict() | {"temperature": 0.2}
    path.write_text(json.dumps(data) + "\n")
    got = read_results(RUN, tmp_path).records
    assert [r.uid for r in got] == ["bird:0"]
    assert got[0].meta["unrecognised"] == {"temperature": 0.2}
    assert completed_uids(RUN, tmp_path) == {"bird:0"}


def test_default_root_is_the_repo_root_not_the_cwd(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "qweiry"\n')
    sub = tmp_path / "notebooks" / "me"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    assert results_path(RUN) == tmp_path.resolve() / "results" / f"{RUN}.jsonl"
    assert log_path(RUN) == tmp_path.resolve() / "logs" / f"run-{RUN}.log"


def test_lines_end_with_a_bare_newline(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0"))
    assert b"\r" not in results_path(RUN, tmp_path).read_bytes()


def test_complete_record_missing_only_its_newline_is_kept(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0"))
    path = results_path(RUN, tmp_path)
    path.write_bytes(path.read_bytes().rstrip(b"\n"))
    assert [r.uid for r in read_results(RUN, tmp_path).records] == ["bird:0"]
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:1"))
    assert [r.uid for r in read_results(RUN, tmp_path).records] == ["bird:0", "bird:1"]


def test_corruption_before_the_last_line_raises(tmp_path):
    path = results_path(RUN, tmp_path)
    path.parent.mkdir(parents=True)
    good = json.dumps(rec().to_dict())
    path.write_text(good + "\n{not json}\n" + good + "\n")
    with pytest.raises(ValueError, match="line 2"):
        read_results(RUN, tmp_path)


def test_duplicate_append_is_kept_and_collapses_in_completed(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0", attempt=1, outcome="error"))
        w.append(rec("bird:0", attempt=2))
    got = read_results(RUN, tmp_path).records
    assert [r.attempt for r in got] == [1, 2]  # append-only: nothing overwritten
    assert completed_uids(RUN, tmp_path) == {"bird:0"}


def test_completed_by_variant(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0", "untouched"))
        w.append(rec("bird:0", "schematic"))
        w.append(rec("bird:1", "untouched"))
    assert completed_uids(RUN, tmp_path, variant="schematic") == {"bird:0"}
    assert completed_keys(RUN, tmp_path) == {
        ("bird:0", "untouched"),
        ("bird:0", "schematic"),
        ("bird:1", "untouched"),
    }


@pytest.mark.parametrize("bad", [0, 5, None, "", b"bird:0", ("bird", 0)])
def test_uid_must_be_a_nonempty_string(bad):
    with pytest.raises(TypeError):
        rec(uid=bad)


def test_uid_stays_a_string_through_json(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w:
        w.append(rec("bird:0"))  # BIRD native id 0 is valid, uid is still "bird:0"
    (got,) = read_results(RUN, tmp_path).records
    assert got.uid == "bird:0" and isinstance(got.uid, str)


def test_writer_rejects_other_runs_records(tmp_path):
    with ResultsWriter(RUN, tmp_path) as w, pytest.raises(ValueError):
        w.append(rec(run_id="other"))


@pytest.mark.parametrize("bad", ["", "../x", "a/b", ".."])
def test_run_id_cannot_escape_the_root(bad, tmp_path):
    with pytest.raises(ValueError):
        results_path(bad, tmp_path)


def test_flush_per_record(tmp_path):
    w = ResultsWriter(RUN, tmp_path)
    try:
        w.append(rec("bird:0"))
        # readable by another reader before close: the record was flushed
        assert [r.uid for r in read_results(RUN, tmp_path).records] == ["bird:0"]
    finally:
        w.close()


def test_debug_log_is_separate_and_never_read(tmp_path):
    logger = get_run_logger(RUN, tmp_path)
    try:
        with ResultsWriter(RUN, tmp_path) as w:
            logger.info("bird:0 done")
            w.append(rec("bird:0"))
            logger.error("bird:1 failed: boom")
    finally:
        close_run_logger(RUN)
    lp = log_path(RUN, tmp_path)
    assert lp == tmp_path / "logs" / "run-r1.log"
    text = lp.read_text()
    assert "INFO bird:0 done" in text and "ERROR bird:1 failed" in text
    assert lp != results_path(RUN, tmp_path)
    # the reader sees only the results file, whatever is in the log
    assert [r.uid for r in read_results(RUN, tmp_path).records] == ["bird:0"]
    assert "bird:1" not in results_path(RUN, tmp_path).read_text()


def test_get_run_logger_is_idempotent(tmp_path):
    try:
        get_run_logger(RUN, tmp_path)
        logger = get_run_logger(RUN, tmp_path)
        logger.info("once")
    finally:
        close_run_logger(RUN)
    assert log_path(RUN, tmp_path).read_text().count("once") == 1
