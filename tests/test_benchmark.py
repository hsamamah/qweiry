"""The shared load rules, checked once on a fake benchmark."""

import pytest

from qweiry.benchmark import Benchmark
from qweiry.download import MissingDatabase


class Fake(Benchmark):
    name = "fake"

    def __init__(self, records, dbs):
        self.records, self.dbs = records, dbs

    def download(self, dest=None):
        return self.root(dest)

    def _records(self, root):
        return iter(self.records)

    def _fields(self, native_id, raw, root):
        return {"db_id": raw, "question": f"q{native_id}", "gold_sql": None}

    def _databases(self, root, questions):
        return {d: root / f"{d}.sqlite" for d in self.dbs}


def test_uid_is_name_and_native_id_and_zero_is_valid(tmp_path):
    ds = Fake([(0, "a"), ("x7", "a")], ["a"]).load(tmp_path)
    assert [q.uid for q in ds.questions] == ["fake:0", "fake:x7"]
    assert [q.native_id for q in ds.questions] == [0, "x7"]
    assert {q.benchmark for q in ds.questions} == {"fake"}
    assert ds.benchmark == "fake" and set(ds.databases) == {"a"}


def test_unset_optional_fields_are_none(tmp_path):
    q = Fake([(1, "a")], ["a"]).load(tmp_path).questions[0]
    assert q.evidence is None and q.difficulty is None and q.gold_sql is None


def test_duplicate_uid_raises(tmp_path):
    with pytest.raises(ValueError, match="duplicate uid fake:1"):
        Fake([(1, "a"), (1, "a")], ["a"]).load(tmp_path)


def test_every_missing_database_is_named_at_once(tmp_path):
    with pytest.raises(MissingDatabase, match=r"\['b', 'c'\]"):
        Fake([(1, "a"), (2, "c"), (3, "b")], ["a"]).load(tmp_path)


def test_a_database_no_question_uses_is_not_an_error(tmp_path):
    ds = Fake([(1, "a")], ["a", "spare"]).load(tmp_path)
    assert set(ds.databases) == {"a", "spare"}


def test_root_defaults_to_data_dir_slash_name(tmp_path, monkeypatch):
    monkeypatch.setenv("QWEIRY_DATA_DIR", str(tmp_path))
    assert Fake([], []).root() == tmp_path / "fake"
    assert Fake([], []).root(tmp_path / "elsewhere") == tmp_path / "elsewhere"


def test_cannot_instantiate_without_the_hooks():
    with pytest.raises(TypeError):
        Benchmark()


def test_dirname_overrides_the_default_root(tmp_path, monkeypatch):
    monkeypatch.setenv("QWEIRY_DATA_DIR", str(tmp_path))

    class Family(Fake):
        dirname = "shared"

    assert Family([], []).root() == tmp_path / "shared"
