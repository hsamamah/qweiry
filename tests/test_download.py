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


def test_extract_all_reads_tar_gz_and_skips_cruft(tmp_path):
    import tarfile

    src = tmp_path / "src"
    (src / "d").mkdir(parents=True)
    (src / "d" / "real.txt").write_text("x")
    (src / "d" / ".DS_Store").write_text("x")
    tar = tmp_path / "a.tar.gz"
    with tarfile.open(tar, "w:gz") as tf:
        tf.add(src / "d", arcname="d")
    out = tmp_path / "out"
    skipped = extract_all(tar, out)
    assert (out / "d" / "real.txt").read_text() == "x"
    assert not (out / "d" / ".DS_Store").exists()
    assert skipped == ["d/.DS_Store"]


def test_fetch_leaves_no_part_file_on_failure(tmp_path, monkeypatch):
    from qweiry import download as dl

    def boom(url, **kw):
        raise OSError("down")

    monkeypatch.setattr(dl.urllib.request, "urlopen", boom)
    with pytest.raises(OSError):
        dl.fetch("http://x", tmp_path / "f.zip")
    assert list(tmp_path.iterdir()) == []


def test_fetch_publishes_only_a_complete_file(tmp_path, monkeypatch):
    import io

    from qweiry import download as dl

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(dl.urllib.request, "urlopen", lambda url, **k: Resp(b"abc"))
    dest = tmp_path / "out.bin"
    dl.fetch("http://x", dest)
    assert dest.read_bytes() == b"abc"
    assert not (tmp_path / "out.bin.part").exists()


def test_swap_in_replaces_the_old_tree(tmp_path):
    from qweiry import download as dl

    dest = tmp_path / "tree"
    dest.mkdir()
    (dest / "old").write_text("o")
    staged = tmp_path / "tree.partial"
    staged.mkdir()
    (staged / "new").write_text("n")
    dl.swap_in(staged, dest)
    assert [p.name for p in dest.iterdir()] == ["new"] and not staged.exists()


def test_drive_url_skips_the_virus_scan_page():
    from qweiry import download as dl

    assert dl.drive_url("ID").endswith("?id=ID&export=download&confirm=t")
