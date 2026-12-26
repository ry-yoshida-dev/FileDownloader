import hashlib
import io
from pathlib import Path

import pytest
from file_server import FileServer
from served_file import ServedFile

from file_downloader.cli import CommandLine


def test_digest_of_local_file(tmp_path: Path) -> None:
    path: Path = tmp_path / "a.bin"
    path.write_bytes(b"content")
    output: io.StringIO = io.StringIO()
    assert CommandLine.run(["digest", str(path)], output) == 0
    assert output.getvalue().splitlines() == [f"sha256={hashlib.sha256(b'content').hexdigest()}", "size_bytes=7"]


def test_digest_of_url(file_server: FileServer) -> None:
    file_server.files["a.bin"] = ServedFile(b"remote content")
    output: io.StringIO = io.StringIO()
    assert CommandLine.run(["digest", file_server.url("a.bin")], output) == 0
    assert f"sha256={hashlib.sha256(b'remote content').hexdigest()}" in output.getvalue()


def test_digest_failure_returns_one(file_server: FileServer, tmp_path: Path) -> None:
    assert CommandLine.run(["digest", str(tmp_path / "missing")], io.StringIO()) == 1
    assert CommandLine.run(["digest", file_server.url("missing")], io.StringIO()) == 1


def test_timeout_must_be_positive() -> None:
    with pytest.raises(SystemExit):
        CommandLine.run(["digest", "https://example.com/a", "--timeout", "0"], io.StringIO())
