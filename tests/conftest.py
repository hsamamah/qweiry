import urllib.request
from pathlib import Path

import pytest

from qweiry.paths import data_dir


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No test reaches the network unless it installs its own fake `urlopen`."""

    def refuse(*args, **kwargs):
        raise AssertionError("test tried to use the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


@pytest.fixture
def real_root():
    """Locate a real downloaded benchmark, or skip the test.

    Resolved when the test runs, so collection never fails for want of a repo or data.
    """

    def locate(benchmark: str, marker: Path) -> Path:
        try:
            root = data_dir() / benchmark
        except RuntimeError as e:
            pytest.skip(str(e))
        if not (root / marker).exists():
            pytest.skip(f"{benchmark} data not present under {root}")
        return root

    return locate
