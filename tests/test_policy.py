import hashlib
from pathlib import Path

import pytest
from file_server import FileServer
from served_file import ServedFile

from file_downloader import (
    CacheDirectory,
    DownloadError,
    DownloadPolicy,
    FileDownloader,
    PolicyViolationError,
    RemoteFile,
    UrlSource,
)
from file_downloader.sources import HuggingFaceSource

CONTENT: bytes = b"weights" * 1000
DIGEST: str = hashlib.sha256(CONTENT).hexdigest()


def downloader_with(policy: DownloadPolicy, tmp_path: Path) -> FileDownloader:
    return FileDownloader(cache=CacheDirectory(tmp_path / "cache"), policy=policy)


def test_digest_can_be_required(tmp_path: Path) -> None:
    remote_file: RemoteFile = RemoteFile(filename="a.bin", sources=(UrlSource("https://example.com/a"),))
    with pytest.raises(PolicyViolationError, match="sha256"):
        downloader_with(DownloadPolicy(is_digest_required=True), tmp_path).download(remote_file)


def test_disallowed_host_is_skipped_for_an_allowed_mirror(
    file_server: FileServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    source: UrlSource = UrlSource(file_server.url("a.bin"))
    remote_file: RemoteFile = RemoteFile(
        filename="a.bin",
        sources=(HuggingFaceSource(repository_id="o/r", filename="a.bin"), source),
        sha256=DIGEST,
    )
    path: Path = downloader_with(DownloadPolicy(allowed_hosts=frozenset({"127.0.0.1"})), tmp_path).download(remote_file)
    assert path.read_bytes() == CONTENT


def test_no_allowed_source_reports_policy(file_server: FileServer, tmp_path: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    remote_file: RemoteFile = RemoteFile(
        filename="a.bin", sources=(UrlSource(file_server.url("a.bin")),), sha256=DIGEST
    )
    with pytest.raises(DownloadError) as raised:
        downloader_with(DownloadPolicy(allowed_hosts=frozenset({"example.com"})), tmp_path).download(remote_file)
    assert isinstance(raised.value.failures[0].error, PolicyViolationError)
    assert file_server.requests == []


def test_declared_size_over_limit_is_refused(tmp_path: Path) -> None:
    remote_file: RemoteFile = RemoteFile(
        filename="a.bin", sources=(UrlSource("https://example.com/a"),), size_bytes=101
    )
    with pytest.raises(PolicyViolationError, match="101 bytes"):
        downloader_with(DownloadPolicy(max_size_bytes=100), tmp_path).download(remote_file)


@pytest.mark.parametrize("is_length_sent", [True, False])
def test_transfer_over_limit_is_stopped(file_server: FileServer, tmp_path: Path, is_length_sent: bool) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_length_sent=is_length_sent)
    remote_file: RemoteFile = RemoteFile(
        filename="a.bin", sources=(UrlSource(file_server.url("a.bin")),), sha256=DIGEST
    )
    downloader: FileDownloader = downloader_with(DownloadPolicy(max_size_bytes=100), tmp_path)
    with pytest.raises(DownloadError) as raised:
        downloader.download(remote_file)
    assert isinstance(raised.value.failures[0].error, PolicyViolationError)
    assert not downloader.cache.staging_path(remote_file, file_server.url("a.bin")).exists()


@pytest.mark.parametrize("hosts", [frozenset({""}), frozenset({"Example.com"})])
def test_policy_validation(hosts: frozenset[str]) -> None:
    with pytest.raises(ValueError, match="allowed_hosts"):
        DownloadPolicy(allowed_hosts=hosts)
    with pytest.raises(ValueError, match="max_size_bytes"):
        DownloadPolicy(max_size_bytes=0)
