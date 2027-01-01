from pathlib import Path

import pytest

from file_downloader import ArchiveFormat, ArchiveMember, CacheDirectory, RemoteFile, UrlSource

URL: str = "https://example.com/a"
MIRROR: str = "https://example.org/a"
DIGEST: str = "0" * 64


def remote(url: str = URL, sha256: str | None = None, member: str | None = None) -> RemoteFile:
    return RemoteFile(
        filename="a.zip",
        sources=(UrlSource(url),),
        sha256=sha256,
        archive_member=None if member is None else ArchiveMember(path=member, archive_format=ArchiveFormat.ZIP),
    )


def test_default_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    monkeypatch.delenv("FILE_DOWNLOADER_CACHE", raising=False)
    assert CacheDirectory.default().root == tmp_path / ".cache" / "file_downloader"
    monkeypatch.setenv("XDG_CACHE_HOME", "~/caches")
    assert CacheDirectory.default().root == tmp_path / "caches" / "file_downloader"
    monkeypatch.setenv("FILE_DOWNLOADER_CACHE", "~/models")
    assert CacheDirectory.default().root == tmp_path / "models"
    monkeypatch.setenv("FILE_DOWNLOADER_CACHE", "")
    assert CacheDirectory.default().root == tmp_path / "caches" / "file_downloader"


def test_files_are_shared_by_digest_and_otherwise_by_source(tmp_path: Path) -> None:
    cache: CacheDirectory = CacheDirectory(tmp_path)
    assert cache.file_path(remote(URL, DIGEST)) == cache.file_path(remote(MIRROR, DIGEST))
    assert cache.file_path(remote(URL)) == cache.file_path(remote(URL))
    assert cache.file_path(remote(URL)) != cache.file_path(remote(MIRROR))
    assert cache.file_path(remote(URL)) != cache.file_path(remote(URL, DIGEST))


def test_partial_files_are_kept_apart_by_source(tmp_path: Path) -> None:
    cache: CacheDirectory = CacheDirectory(tmp_path)
    remote_file: RemoteFile = remote(URL, DIGEST)
    assert cache.staging_path(remote_file, URL) != cache.staging_path(remote_file, MIRROR)


def test_members_of_the_same_name_are_kept_apart(tmp_path: Path) -> None:
    cache: CacheDirectory = CacheDirectory(tmp_path)
    first: Path = cache.member_path(remote(member="a/net.onnx"))
    second: Path = cache.member_path(remote(member="b/net.onnx"))
    assert first.name == second.name == "net.onnx"
    assert first != second
    with pytest.raises(ValueError, match="no archive member"):
        cache.member_path(remote())


def test_removal_leaves_other_files(tmp_path: Path) -> None:
    cache: CacheDirectory = CacheDirectory(tmp_path)
    removed: RemoteFile = remote(URL, member="a/net.onnx")
    kept: RemoteFile = remote(MIRROR)
    for path in (cache.file_path(removed), cache.member_path(removed), cache.file_path(kept)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"content")
    cache.remove(removed)
    assert not cache.file_path(removed).exists()
    assert not cache.member_path(removed).exists()
    assert cache.file_path(kept).read_bytes() == b"content"


def test_removal_of_what_was_never_downloaded(tmp_path: Path) -> None:
    cache: CacheDirectory = CacheDirectory(tmp_path / "cache")
    cache.remove(remote())
    assert not cache.root.exists()
