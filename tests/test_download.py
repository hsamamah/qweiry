import hashlib
import zipfile

import pytest

from qweiry.download import (
    ChecksumMismatch,
    extract_all,
    is_macos_cruft,
    sha256_of,
    verify_sha256,
)


def test_sha256_of(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"abc" * 1000)
    assert sha256_of(f, chunk=7) == hashlib.sha256(b"abc" * 1000).hexdigest()


def test_verify_sha256_raises_on_mismatch(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"abc")
    verify_sha256(f, hashlib.sha256(b"abc").hexdigest())
    with pytest.raises(ChecksumMismatch, match="mismatch"):
        verify_sha256(f, "0" * 64)


@pytest.mark.parametrize(
    "name, expected",
    [
        ("__MACOSX/dev/._x.csv", True),
        ("dev/database_description/._x.csv", True),
        ("dev/.DS_Store", True),
        ("dev/x/x.sqlite", False),
        ("dev/a._b.csv", False),
    ],
)
def test_is_macos_cruft(name, expected):
    assert is_macos_cruft(name) is expected


def test_extract_all_skips_cruft(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("d/real.txt", "x")
        zf.writestr("d/.DS_Store", "x")
        zf.writestr("__MACOSX/d/._real.txt", "x")
    out = tmp_path / "out"
    skipped = extract_all(z, out)
    assert sorted(skipped) == ["__MACOSX/d/._real.txt", "d/.DS_Store"]
    assert [p.name for p in out.rglob("*") if p.is_file()] == ["real.txt"]
