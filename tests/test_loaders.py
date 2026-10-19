import pytest

from qweiry import loaders


def test_unknown_benchmark_names_the_valid_ones():
    with pytest.raises(ValueError, match="bird"):
        loaders.load("spider3")


@pytest.mark.parametrize("name", loaders.BENCHMARKS)
def test_every_benchmark_is_registered_under_its_own_name(name):
    assert loaders._BENCHMARKS[name].name == name


def test_dispatch_passes_the_root_through(monkeypatch, tmp_path):
    seen = []
    sentinel = object()
    monkeypatch.setitem(
        loaders._BENCHMARKS,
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
