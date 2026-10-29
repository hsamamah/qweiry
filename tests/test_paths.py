import pytest

from qweiry.paths import data_dir, find_repo_root

QWEIRY_PYPROJECT = '[project]\nname = "qweiry"\n'


def test_data_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("QWEIRY_DATA_DIR", str(tmp_path))
    assert data_dir() == tmp_path.resolve()


def test_data_dir_env_is_absolute_and_expands_home(monkeypatch, tmp_path):
    monkeypatch.setenv("QWEIRY_DATA_DIR", "relative/data")
    monkeypatch.chdir(tmp_path)
    assert data_dir() == (tmp_path / "relative" / "data").resolve()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("QWEIRY_DATA_DIR", "~/benchmarks")
    assert data_dir() == (tmp_path / "benchmarks").resolve()


def test_data_dir_walks_up_from_cwd(monkeypatch, tmp_path):
    monkeypatch.delenv("QWEIRY_DATA_DIR", raising=False)
    (tmp_path / "pyproject.toml").write_text(QWEIRY_PYPROJECT)
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    monkeypatch.chdir(sub)
    assert data_dir() == tmp_path.resolve() / "data"


def test_another_projects_pyproject_is_not_our_repo(monkeypatch, tmp_path):
    # The package run from some other project's directory must not use that project's data/.
    monkeypatch.delenv("QWEIRY_DATA_DIR", raising=False)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "something-else"\n')
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="QWEIRY_DATA_DIR"):
        data_dir()


def test_a_broken_pyproject_is_skipped_and_the_search_goes_on(tmp_path):
    (tmp_path / "pyproject.toml").write_text(QWEIRY_PYPROJECT)
    inner = tmp_path / "inner"
    inner.mkdir()
    (inner / "pyproject.toml").write_text("not = [valid toml")
    assert find_repo_root(inner) == tmp_path


def test_data_dir_no_repo(monkeypatch, tmp_path):
    monkeypatch.delenv("QWEIRY_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    if any((p / "pyproject.toml").exists() for p in [tmp_path, *tmp_path.parents]):
        pytest.skip("a pyproject.toml exists above the temp dir")
    with pytest.raises(RuntimeError):
        data_dir()
