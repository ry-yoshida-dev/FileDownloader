import argparse
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from ..errors import PolicyViolationError, SourceUnavailableError
from ..file_verifier import FileVerifier
from ..identifiers import HttpUrlValidator
from ..transfer import HttpDownloader, SilentProgress


class CommandLine:
    """
    ``file-downloader`` command: prints the sha256 digest and size of a URL or local file, for declaring a remote file.
    """

    @staticmethod
    def run(arguments: Sequence[str], output: TextIO = sys.stdout) -> int:
        """
        Parse the arguments and run the command.

        Parameters
        ----------
        arguments : Sequence[str]
            Command-line arguments without the program name.
        output : TextIO
            Stream the result is written to.

        Returns
        -------
        int
            Exit status: 0 on success, 1 if the file cannot be read or downloaded.
        """
        parser: argparse.ArgumentParser = argparse.ArgumentParser(
            prog="file-downloader",
            description="Print the sha256 digest and size of files, to declare them as remote files.",
        )
        digest: argparse.ArgumentParser = parser.add_subparsers(dest="command", required=True).add_parser(
            "digest", help="Print the sha256 digest and size in bytes of a URL or file."
        )
        digest.add_argument("location", help="HTTP(S) URL to download into a temporary file, or a local file path.")
        digest.add_argument(
            "--timeout", type=CommandLine._positive_seconds, default=60.0, help="Timeout of each network read."
        )
        parsed: argparse.Namespace = parser.parse_args(list(arguments))
        location: str = parsed.location
        timeout: float = parsed.timeout
        try:
            file_digest, size = CommandLine._digest(location, timeout)
        except (SourceUnavailableError, PolicyViolationError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        print(f"sha256={file_digest}", file=output)
        print(f"size_bytes={size}", file=output)
        return 0

    @staticmethod
    def _positive_seconds(text: str) -> float:
        try:
            seconds: float = float(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number of seconds.") from error
        if seconds <= 0:
            raise argparse.ArgumentTypeError(f"the timeout must be positive. got {text}")
        return seconds

    @staticmethod
    def _digest(location: str, timeout: float) -> tuple[str, int]:
        if HttpUrlValidator.is_valid(location):
            with tempfile.TemporaryDirectory() as directory:
                path: Path = Path(directory) / "download"
                HttpDownloader(timeout_seconds=timeout).download(location, path, path.name, SilentProgress)
                return FileVerifier.sha256(path), path.stat().st_size
        local: Path = Path(location).expanduser()
        if not local.is_file():
            raise FileNotFoundError(f"{location} is neither an HTTP(S) URL nor an existing file.")
        return FileVerifier.sha256(local), local.stat().st_size


def main() -> None:
    """
    Entry point of the ``file-downloader`` command.
    """
    raise SystemExit(CommandLine.run(sys.argv[1:]))
