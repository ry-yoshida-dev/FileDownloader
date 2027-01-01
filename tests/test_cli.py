import hashlib
import io
import sys
from pathlib import Path

import pytest
from file_server import FileServer
from served_file import ServedFile

from file_downloader.cli import CommandLine
from file_downloader.cli.command_line import main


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


def test_digest_of_folder_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    output: io.StringIO = io.StringIO()
    assert CommandLine.run(["digest", str(tmp_path)], output) == 1
    assert output.getvalue() == ""
    assert capsys.readouterr().err.startswith("error: ")


def test_home_folder_is_expanded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "a.bin").write_bytes(b"")
    output: io.StringIO = io.StringIO()
    assert CommandLine.run(["digest", "~/a.bin"], output) == 0
    assert output.getvalue().endswith("size_bytes=0\n")


@pytest.mark.parametrize("timeout", ["0", "-1", "soon"])
def test_timeout_must_be_a_positive_number(timeout: str) -> None:
    with pytest.raises(SystemExit) as raised:
        CommandLine.run(["digest", "https://example.com/a", "--timeout", timeout], io.StringIO())
    assert raised.value.code == 2


def test_exit_code_of_the_program(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["file-downloader", "digest", str(tmp_path / "missing")])
    with pytest.raises(SystemExit) as raised:
        main()
    assert raised.value.code == 1
