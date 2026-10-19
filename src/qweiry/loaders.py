from pathlib import Path

from qweiry import bird, spider1, spider2_lite
from qweiry.benchmark import Benchmark
from qweiry.models import Dataset

_BENCHMARKS: dict[str, Benchmark] = {
    b.name: b for b in (bird.Bird(), spider1.Spider1(), spider2_lite.Spider2Lite())
}
BENCHMARKS = tuple(_BENCHMARKS)


def load(benchmark: str, root: Path | None = None) -> Dataset:
    """Load a benchmark by name from what its download() left on disk. No network.

    `root` is the benchmark's root directory; the default is `<data_dir>/<dirname>`, which is
    the benchmark's name except for `spider2_lite` (`<data_dir>/spider2`).
    """
    try:
        found = _BENCHMARKS[benchmark]
    except KeyError:
        raise ValueError(
            f"unknown benchmark {benchmark!r}; expected one of {BENCHMARKS}"
        ) from None
    return found.load(root)
