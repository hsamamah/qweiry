from pathlib import Path

from qweiry import bird, spider1, spider2_lite
from qweiry.models import Dataset

_MODULES = {"bird": bird, "spider1": spider1, "spider2_lite": spider2_lite}
BENCHMARKS = tuple(_MODULES)


def load(benchmark: str, root: Path | None = None) -> Dataset:
    """Load a benchmark by name from what its download() left on disk. No network.

    `root` is the benchmark's root directory; the default is `<data_dir>/<benchmark>`.
    """
    try:
        module = _MODULES[benchmark]
    except KeyError:
        raise ValueError(
            f"unknown benchmark {benchmark!r}; expected one of {BENCHMARKS}"
        ) from None
    return module.load(root)
