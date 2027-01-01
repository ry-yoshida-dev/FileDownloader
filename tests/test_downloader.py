import hashlib
import threading
from pathlib import Path

import filelock
import pytest
from file_server import FileServer
from hugging_face_account import HubSettings
from recording_progress import RecordingProgress
from served_file import ServedFile
from trusted_url_source import TrustedUrlSource

from file_downloader import (
    CacheDirectory,
    DownloadError,
    FileDownloader,
    HttpDownloader,
    IntegrityError,
    RemoteFile,
    SourceUnavailableError,
    UrlSource,
)

CONTENT: bytes = bytes(range(256)) * 4096
DIGEST: str = hashlib.sha256(CONTENT).hexdigest()


def remote(server: FileServer, *paths: str, sha256: str | None = DIGEST, size_bytes: int | None = None) -> RemoteFile:
    return RemoteFile(
        filename="weights.bin",
        sources=tuple(UrlSource(server.url(path)) for path in paths),
        sha256=sha256,
        size_bytes=size_bytes,
    )


def staging(downloader: FileDownloader, server: FileServer, path: str, sha256: str = DIGEST) -> Path:
    return downloader.cache.staging_path(remote(server, path, sha256=sha256), server.url(path))


def test_downloads_verifies_and_caches(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    path: Path = downloader.download(remote(file_server, "a.bin", size_bytes=len(CONTENT)))
    assert path.read_bytes() == CONTENT
    assert path == downloader.cache.root / "sha256" / DIGEST / "weights.bin"
    assert downloader.download(remote(file_server, "a.bin")) == path
    assert file_server.request_count("a.bin") == 1
    assert not any((path.parent / "partial").iterdir())


def test_cached_file_is_returned_offline(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    path: Path = downloader.download(remote(file_server, "a.bin"))
    offline: FileDownloader = FileDownloader(cache=downloader.cache, hub_settings=HubSettings(is_offline=True))
    assert offline.download(remote(file_server, "missing.bin")) == path


def test_offline_cache_miss_fails_without_request(file_server: FileServer, tmp_path: Path) -> None:
    offline: FileDownloader = FileDownloader(cache=CacheDirectory(tmp_path), hub_settings=HubSettings(is_offline=True))
    with pytest.raises(DownloadError) as raised:
        offline.download(remote(file_server, "a.bin"))
    assert isinstance(raised.value.failures[0].error, SourceUnavailableError)
    assert file_server.requests == []


def test_offline_hub_settings_keep_url_sources_off_the_network(
    file_server: FileServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    opened: list[str] = []

    def refuse(downloader: HttpDownloader, url: str, *args: object, **kwargs: object) -> str:
        opened.append(url)
        raise AssertionError(f"{url} was requested while offline")

    monkeypatch.setattr(HttpDownloader, "download", refuse)
    offline: FileDownloader = FileDownloader(
        cache=CacheDirectory(tmp_path), hub_settings=HubSettings(cache_directory=str(tmp_path / "hub"), is_offline=True)
    )
    with pytest.raises(DownloadError) as raised:
        offline.download(remote(file_server, "a.bin", "mirror.bin"))
    assert all(isinstance(failure.error, SourceUnavailableError) for failure in raised.value.failures)
    assert len(raised.value.failures) == 2
    assert opened == []
    assert file_server.requests == []


def test_falls_back_to_mirror_after_missing_and_corrupt_sources(
    file_server: FileServer, downloader: FileDownloader
) -> None:
    file_server.files["corrupt.bin"] = ServedFile(b"x" + CONTENT[1:])
    file_server.files["mirror.bin"] = ServedFile(CONTENT)
    path: Path = downloader.download(remote(file_server, "gone.bin", "corrupt.bin", "mirror.bin"))
    assert path.read_bytes() == CONTENT
    assert not staging(downloader, file_server, "corrupt.bin").exists()
    assert file_server.request_count("corrupt.bin") == 1


def test_every_failure_is_reported(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["corrupt.bin"] = ServedFile(b"wrong")
    with pytest.raises(DownloadError) as raised:
        downloader.download(remote(file_server, "gone.bin", "corrupt.bin"))
    errors: list[Exception] = [failure.error for failure in raised.value.failures]
    assert isinstance(errors[0], SourceUnavailableError)
    assert "404" in str(errors[0])
    assert isinstance(errors[1], IntegrityError)
    assert not downloader.cache.file_path(remote(file_server, "gone.bin")).exists()


def test_size_mismatch_is_detected(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    with pytest.raises(DownloadError) as raised:
        downloader.download(remote(file_server, "a.bin", size_bytes=len(CONTENT) + 1))
    assert "bytes instead of" in str(raised.value.failures[0].error)


def test_interrupted_transfer_resumes_conditionally(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, fail_after_bytes=1000)
    with pytest.raises(DownloadError):
        downloader.download(remote(file_server, "a.bin"))
    assert staging(downloader, file_server, "a.bin").stat().st_size == 1000
    file_server.files["a.bin"] = ServedFile(CONTENT)
    assert downloader.download(remote(file_server, "a.bin")).read_bytes() == CONTENT
    headers: dict[str, str] = file_server.last_headers("a.bin")
    assert headers["Range"] == "bytes=1000-"
    assert headers["If-Range"] == ServedFile(CONTENT).etag


def test_changed_file_is_downloaded_whole_instead_of_resumed(
    file_server: FileServer, downloader: FileDownloader
) -> None:
    changed: bytes = CONTENT[::-1]
    file_server.files["a.bin"] = ServedFile(CONTENT, fail_after_bytes=1000)
    with pytest.raises(DownloadError):
        downloader.download(remote(file_server, "a.bin", sha256=hashlib.sha256(changed).hexdigest()))
    file_server.files["a.bin"] = ServedFile(changed)
    path: Path = downloader.download(remote(file_server, "a.bin", sha256=hashlib.sha256(changed).hexdigest()))
    assert path.read_bytes() == changed
    assert file_server.request_count("a.bin") == 2


def test_partial_file_without_validator_restarts(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_etag_sent=False, fail_after_bytes=1000)
    with pytest.raises(DownloadError):
        downloader.download(remote(file_server, "a.bin"))
    file_server.files["a.bin"] = ServedFile(CONTENT, is_etag_sent=False)
    assert downloader.download(remote(file_server, "a.bin")).read_bytes() == CONTENT
    assert "Range" not in file_server.last_headers("a.bin")


def test_complete_partial_file_is_accepted_on_unsatisfiable_range(
    file_server: FileServer, downloader: FileDownloader
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    partial: Path = staging(downloader, file_server, "a.bin")
    partial.parent.mkdir(parents=True)
    partial.write_bytes(CONTENT)
    downloader.http_downloader.validator_path(partial).write_text(ServedFile(CONTENT).etag)
    assert downloader.download(remote(file_server, "a.bin")).read_bytes() == CONTENT
    assert file_server.request_count("a.bin") == 1


def test_corrupt_resumed_file_is_downloaded_again_from_start(
    file_server: FileServer, downloader: FileDownloader
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    partial: Path = staging(downloader, file_server, "a.bin")
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"\xff" * 1000)
    downloader.http_downloader.validator_path(partial).write_text(ServedFile(CONTENT).etag)
    assert downloader.download(remote(file_server, "a.bin")).read_bytes() == CONTENT
    assert [headers.get("Range") for _, headers in file_server.requests] == ["bytes=1000-", None]


def test_server_ignoring_range_replaces_partial_file(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_range_supported=False)
    partial: Path = staging(downloader, file_server, "a.bin")
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"stale partial content")
    downloader.http_downloader.validator_path(partial).write_text(ServedFile(CONTENT).etag)
    assert downloader.download(remote(file_server, "a.bin")).read_bytes() == CONTENT


def test_concurrent_downloads_transfer_once(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    results: list[Path] = []

    def download() -> None:
        results.append(FileDownloader(cache=downloader.cache).download(remote(file_server, "a.bin")))

    threads: list[threading.Thread] = [threading.Thread(target=download) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(set(results)) == 1
    assert file_server.request_count("a.bin") == 1


def test_file_without_digest_is_kept_until_removed(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    remote_file: RemoteFile = RemoteFile(filename="a.bin", sources=(TrustedUrlSource(file_server.url("a.bin")),))
    path: Path = downloader.download(remote_file)
    assert path.parent.parent.name == "source"
    file_server.files["a.bin"] = ServedFile(b"changed")
    assert downloader.download(remote_file).read_bytes() == CONTENT
    downloader.cache.remove(remote_file)
    assert downloader.download(remote_file).read_bytes() == b"changed"


def test_progress_receives_the_file_name_and_every_byte(file_server: FileServer, tmp_path: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    RecordingProgress.finished = []
    downloader: FileDownloader = FileDownloader(cache=CacheDirectory(tmp_path), progress_factory=RecordingProgress)
    downloader.download(remote(file_server, "a.bin"))
    assert RecordingProgress.finished == [(len(CONTENT), "weights.bin", len(CONTENT))]


def test_redirects_are_followed_but_not_to_other_schemes(file_server: FileServer, downloader: FileDownloader) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    file_server.files["moved.bin"] = ServedFile(b"", redirect_to=file_server.url("a.bin"))
    file_server.files["escape.bin"] = ServedFile(b"", redirect_to="file:///etc/passwd")
    assert downloader.download(remote(file_server, "moved.bin")).read_bytes() == CONTENT
    with pytest.raises(DownloadError, match="file:///etc/passwd"):
        downloader.download(remote(file_server, "escape.bin", sha256="0" * 64))


def test_waiting_for_another_process_ends_after_the_lock_timeout(file_server: FileServer, tmp_path: Path) -> None:
    downloader: FileDownloader = FileDownloader(cache=CacheDirectory(tmp_path), lock_timeout_seconds=0.0)
    remote_file: RemoteFile = remote(file_server, "a.bin")
    file_server.files["a.bin"] = ServedFile(CONTENT)
    with downloader.cache.lock(remote_file, None), pytest.raises(filelock.Timeout):
        downloader.download(remote_file)
    assert file_server.requests == []
    assert downloader.download(remote_file).read_bytes() == CONTENT


def test_download_error_needs_a_failure() -> None:
    with pytest.raises(ValueError, match="at least one"):
        DownloadError("a.bin", ())


def test_lock_timeout_must_not_be_negative(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="lock_timeout_seconds"):
        FileDownloader(cache=CacheDirectory(tmp_path), lock_timeout_seconds=-1.0)
    with pytest.raises(ValueError, match="timeout_seconds"):
        HttpDownloader(timeout_seconds=0.0)
