import socket
from pathlib import Path

import pytest
from file_server import FileServer
from recording_progress import RecordingProgress
from served_file import ServedFile

from file_downloader import HttpDownloader, PolicyViolationError, SilentProgress, SourceUnavailableError

CONTENT: bytes = b"0123456789"
LAST_MODIFIED: str = "Thu, 01 Jan 2026 00:00:00 GMT"


@pytest.fixture
def http() -> HttpDownloader:
    return HttpDownloader(timeout_seconds=5.0)


@pytest.fixture
def destination(tmp_path: Path) -> Path:
    return tmp_path / "a.bin"


def leave_partial(http: HttpDownloader, destination: Path, content: bytes, validator: str) -> None:
    destination.write_bytes(content)
    http.validator_path(destination).write_text(validator)


def fetch(http: HttpDownloader, server: FileServer, destination: Path, max_size_bytes: int | None = None) -> str:
    return http.download(server.url("a.bin"), destination, "a.bin", SilentProgress, max_size_bytes)


def test_settings_must_be_positive() -> None:
    with pytest.raises(ValueError, match="timeout_seconds"):
        HttpDownloader(timeout_seconds=0.0)
    with pytest.raises(ValueError, match="chunk_bytes"):
        HttpDownloader(chunk_bytes=0)


def test_content_type_is_returned_and_the_user_agent_sent(file_server: FileServer, destination: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, content_type="model/onnx")
    assert fetch(HttpDownloader(user_agent="tests", chunk_bytes=3), file_server, destination) == "model/onnx"
    assert destination.read_bytes() == CONTENT
    assert file_server.last_headers("a.bin")["User-Agent"] == "tests"


def test_progress_of_a_resumed_transfer_begins_at_the_partial_file(
    file_server: FileServer, http: HttpDownloader, destination: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(RecordingProgress, "finished", [])
    file_server.files["a.bin"] = ServedFile(CONTENT)
    leave_partial(http, destination, CONTENT[:1], ServedFile(CONTENT).etag)
    http.download(file_server.url("a.bin"), destination, "a.bin", RecordingProgress)
    assert destination.read_bytes() == CONTENT
    assert RecordingProgress.finished == [(10, "a.bin", 10)]
    assert file_server.last_headers("a.bin")["Range"] == "bytes=1-"


def test_partial_file_longer_than_the_file_is_replaced(
    file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    leave_partial(http, destination, CONTENT + b"!", ServedFile(CONTENT).etag)
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT
    assert [headers.get("Range") for _, headers in file_server.requests] == ["bytes=11-", None]


def test_empty_partial_file_is_not_resumed(file_server: FileServer, http: HttpDownloader, destination: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    leave_partial(http, destination, b"", ServedFile(CONTENT).etag)
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT
    assert "Range" not in file_server.last_headers("a.bin")


def test_validator_without_a_partial_file_is_not_sent(
    file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT)
    http.validator_path(destination).write_text(ServedFile(CONTENT).etag)
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT
    assert "If-Range" not in file_server.last_headers("a.bin")


def test_date_of_change_replaces_a_missing_etag(
    file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(
        CONTENT, is_etag_sent=False, last_modified=LAST_MODIFIED, fail_after_bytes=4
    )
    with pytest.raises(SourceUnavailableError, match="4 of 10 bytes"):
        fetch(http, file_server, destination)
    file_server.files["a.bin"] = ServedFile(CONTENT, is_etag_sent=False, last_modified=LAST_MODIFIED)
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT
    headers: dict[str, str] = file_server.last_headers("a.bin")
    assert (headers["Range"], headers["If-Range"]) == ("bytes=4-", LAST_MODIFIED)


def test_weak_etag_never_resumes(file_server: FileServer, http: HttpDownloader, destination: Path) -> None:
    # Equal weak tags do not promise equal bytes (RFC 9110, 13.1.5).
    file_server.files["a.bin"] = ServedFile(CONTENT, is_etag_weak=True, fail_after_bytes=4)
    with pytest.raises(SourceUnavailableError):
        fetch(http, file_server, destination)
    assert not http.validator_path(destination).exists()


def test_validator_of_an_earlier_file_is_forgotten(
    file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_etag_sent=False)
    leave_partial(http, destination, b"old", '"old"')
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT
    assert not http.validator_path(destination).exists()


@pytest.mark.parametrize("content_range", ["bytes 4-9/10", "bytes 4-9/*"])
def test_range_that_continues_the_partial_file(
    content_range: str, file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT[4:], content_range=content_range)
    leave_partial(http, destination, CONTENT[:4], '"tag"')
    fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT


@pytest.mark.parametrize(
    "content_range",
    [
        "bytes 5-10/11",  # begins elsewhere
        "bytes 4-9/11",  # stops before the end
        "bytes 4-8/9",  # is shorter than the content sent
        "items 4-9/10",
        "",
    ],
)
def test_range_that_does_not_fit_leaves_the_partial_file(
    content_range: str, file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT[4:], content_range=content_range)
    leave_partial(http, destination, CONTENT[:4], '"tag"')
    with pytest.raises(SourceUnavailableError):
        fetch(http, file_server, destination)
    assert destination.read_bytes() == CONTENT[:4]


def test_partial_content_nobody_asked_for(file_server: FileServer, http: HttpDownloader, destination: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT[:4], content_range="bytes 0-3/10")
    with pytest.raises(SourceUnavailableError, match="without range"):
        fetch(http, file_server, destination)
    assert not destination.exists()


@pytest.mark.parametrize("is_length_sent", [True, False])
def test_size_limit_is_inclusive(
    is_length_sent: bool, file_server: FileServer, http: HttpDownloader, destination: Path
) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_length_sent=is_length_sent)
    fetch(http, file_server, destination, max_size_bytes=10)
    assert destination.read_bytes() == CONTENT
    http.discard(destination)
    with pytest.raises(PolicyViolationError):
        fetch(http, file_server, destination, max_size_bytes=9)
    assert not destination.exists()
    assert not http.validator_path(destination).exists()


def test_size_limit_counts_the_partial_file(file_server: FileServer, http: HttpDownloader, destination: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT[4:], content_range="bytes 4-9/*")
    leave_partial(http, destination, CONTENT[:4], '"tag"')
    with pytest.raises(PolicyViolationError):
        fetch(http, file_server, destination, max_size_bytes=9)
    leave_partial(http, destination, CONTENT[:4], '"tag"')
    fetch(http, file_server, destination, max_size_bytes=10)
    assert destination.read_bytes() == CONTENT


def test_broken_transfer(file_server: FileServer, http: HttpDownloader, destination: Path) -> None:
    file_server.files["a.bin"] = ServedFile(CONTENT, is_chunking_broken=True)
    with pytest.raises(SourceUnavailableError, match="broke"):
        fetch(http, file_server, destination)


def test_server_that_does_not_answer(http: HttpDownloader, destination: Path) -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port: int = unused.getsockname()[1]
    with pytest.raises(SourceUnavailableError, match="failed"):
        http.download(f"http://127.0.0.1:{port}/a.bin", destination, "a.bin", SilentProgress)


def test_discarding_nothing(http: HttpDownloader, destination: Path) -> None:
    http.discard(destination)
    leave_partial(http, destination, CONTENT, '"tag"')
    http.discard(destination)
    assert not any(destination.parent.glob("a.bin*"))
