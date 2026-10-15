from importlib import import_module

import pytest

from qweiry import loaders


def test_unknown_benchmark_names_the_valid_ones():
    with pytest.raises(ValueError, match="bird"):
        loaders.load("spider3")


@pytest.mark.parametrize("name", loaders.BENCHMARKS)
def test_every_benchmark_module_has_download_and_load(name):
    module = import_module(f"qweiry.{name}")
    assert callable(module.download) and callable(module.load)


def test_dispatch_passes_the_root_through(monkeypatch, tmp_path):
    seen = []
    sentinel = object()
    monkeypatch.setitem(
        loaders._MODULES,
        "bird",
        type(
            "Stub",
            (),
            {"load": staticmethod(lambda root: (seen.append(root), sentinel)[1])},
        ),
    )
    assert loaders.load("bird", tmp_path) is sentinel
    assert loaders.load("bird") is sentinel
    assert seen == [tmp_path, None]


def test_package_exports_the_shapes_load_returns():
    import qweiry

    assert {"load", "Question", "Dataset"} <= set(qweiry.__all__)
