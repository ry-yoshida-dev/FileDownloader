import http.client
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, ClassVar

from ..errors import PolicyViolationError, SourceUnavailableError
from .progress import TransferProgress
from .progress_factory import TransferProgressFactory
from .secure_redirect_handler import SecureRedirectHandler


@dataclass(frozen=True, kw_only=True)
class HttpDownloader:
    """
    Streams an HTTP(S) response body into a file, resuming a partial file only when it belongs to the same body.

    The validator of the response (a strong ``ETag``, else ``Last-Modified``) is stored next to the file. A partial file
    is resumed with a range request conditioned on it by ``If-Range``, so a server whose file changed sends the new
    file whole instead of its tail. Partial files without a validator are downloaded again from the start.

    Proxies configured by ``HTTP_PROXY``, ``HTTPS_PROXY`` and ``NO_PROXY`` are used. Redirects are followed only to
    HTTP(S) URLs and never from HTTPS down to plain HTTP.

    Attributes
    ----------
    timeout_seconds : float
        Timeout of connecting and of each read.
    chunk_bytes : int
        Size of the blocks read from the response and written to the file.
    user_agent : str
        ``User-Agent`` header sent with every request.

    Raises
    ------
    ValueError
        If ``timeout_seconds`` or ``chunk_bytes`` is not positive.
    """

    timeout_seconds: float = 60.0
    chunk_bytes: int = 1 << 20
    user_agent: str = "file-downloader"
    CONTENT_RANGE_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"bytes (\d+)-(\d+)/(\d+|\*)")
    UNSATISFIED_RANGE_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"bytes \*/(\d+)")
    VALIDATOR_SUFFIX: ClassVar[str] = ".validator"
    _opener: urllib.request.OpenerDirector = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.timeout_seconds <= 0:
            raise ValueError(f"timeout_seconds must be positive. got {self.timeout_seconds}")
        if self.chunk_bytes <= 0:
            raise ValueError(f"chunk_bytes must be positive. got {self.chunk_bytes}")
        # Only HTTP(S) handlers, so that no request or redirect can reach file:// or ftp:// URLs.
        opener: urllib.request.OpenerDirector = urllib.request.OpenerDirector()
        for handler in (
            urllib.request.ProxyHandler(),
            urllib.request.HTTPHandler(),
            urllib.request.HTTPSHandler(),
            SecureRedirectHandler(),
            urllib.request.HTTPErrorProcessor(),
            urllib.request.HTTPDefaultErrorHandler(),
        ):
            opener.add_handler(handler)
        object.__setattr__(self, "_opener", opener)

    def download(
        self,
        url: str,
        destination: Path,
        filename: str,
        progress_factory: TransferProgressFactory,
        max_size_bytes: int | None = None,
    ) -> str:
        """
        Download the body of ``url`` into ``destination``, continuing a partial file of the same body there.

        Parameters
        ----------
        url : str
            HTTP or HTTPS URL.
        destination : Path
            File to write, in an existing directory; when it exists, it is taken as the start of the body if its stored
            validator still matches.
        filename : str
            Name of the file, which describes the transfer to ``progress_factory``; ``destination`` may be named
            otherwise.
        progress_factory : TransferProgressFactory
            Opens the progress of the transfer.
        max_size_bytes : int | None
            Largest body accepted, or ``None`` for no limit; the transfer stops as soon as it is exceeded.

        Returns
        -------
        str
            ``Content-Type`` of the response, or an empty string when the server sends none or the partial file turned
            out to be complete already.

        Raises
        ------
        SourceUnavailableError
            If the request fails, the server answers with an error status or an inconsistent range, or the connection
            breaks. The bytes received so far stay in ``destination`` for the next attempt.
        PolicyViolationError
            If the body is larger than ``max_size_bytes``; the partial file is discarded.
        OSError
            If ``destination`` cannot be written, such as when the disk is full.
        """
        return self._download(url, destination, filename, progress_factory, max_size_bytes, is_retry=False)

    def validator_path(self, destination: Path) -> Path:
        """
        File storing the validator of a partial transfer.

        Parameters
        ----------
        destination : Path
            Partial file.

        Returns
        -------
        Path
            ``<destination>.validator``.
        """
        return destination.with_name(destination.name + self.VALIDATOR_SUFFIX)

    def discard(self, destination: Path) -> None:
        """
        Delete a partial file and its validator.

        Parameters
        ----------
        destination : Path
            Partial file.
        """
        destination.unlink(missing_ok=True)
        self.validator_path(destination).unlink(missing_ok=True)

    def _download(
        self,
        url: str,
        destination: Path,
        filename: str,
        progress_factory: TransferProgressFactory,
        max_size_bytes: int | None,
        is_retry: bool,
    ) -> str:
        validator_path: Path = self.validator_path(destination)
        validator: str | None = validator_path.read_text() if validator_path.is_file() else None
        offset: int = destination.stat().st_size if destination.is_file() and validator else 0
        headers: dict[str, str] = {"User-Agent": self.user_agent}
        if offset > 0 and validator is not None:
            headers |= {"Range": f"bytes={offset}-", "If-Range": validator}
        request: urllib.request.Request = urllib.request.Request(url, headers=headers)
        try:
            response: http.client.HTTPResponse = self._opener.open(request, timeout=self.timeout_seconds)
        except urllib.error.HTTPError as error:
            if error.code == http.client.REQUESTED_RANGE_NOT_SATISFIABLE and offset > 0:
                if self._total_of_unsatisfied_range(error) == offset:
                    return ""
                if not is_retry:
                    self.discard(destination)
                    return self._download(url, destination, filename, progress_factory, max_size_bytes, is_retry=True)
            raise SourceUnavailableError(f"HTTP {error.code} {error.reason} from {url}") from error
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            raise SourceUnavailableError(f"request to {url} failed: {error}") from error
        with response:
            return self._receive(url, response, destination, offset, filename, progress_factory, max_size_bytes)

    def _receive(
        self,
        url: str,
        response: http.client.HTTPResponse,
        destination: Path,
        offset: int,
        filename: str,
        progress_factory: TransferProgressFactory,
        max_size_bytes: int | None,
    ) -> str:
        is_resumed: bool = response.status == http.client.PARTIAL_CONTENT
        if is_resumed and offset == 0:
            raise SourceUnavailableError(f"{url} answered a request without range with partial content.")
        length_header: str | None = response.headers.get("Content-Length")
        length: int | None = int(length_header) if length_header is not None and length_header.isdigit() else None
        start: int = 0
        total: int | None = length
        if is_resumed:
            start, total = self._resumed_range(url, response.headers.get("Content-Range", ""), length)
            if start != offset:
                raise SourceUnavailableError(f"{url} resumed at byte {start} instead of {offset}.")
        else:
            self._store_validator(destination, response)
        if max_size_bytes is not None and total is not None and total > max_size_bytes:
            self.discard(destination)
            raise PolicyViolationError(f"{url} has {total} bytes, more than the {max_size_bytes} allowed.")
        with (
            destination.open("ab" if is_resumed else "wb") as file,
            progress_factory(total=total, description=filename) as progress,
        ):
            progress.advance(start)
            limit: int | None = None if max_size_bytes is None else max_size_bytes - start
            is_within_limit: bool = self._copy(url, response, file, progress, limit)
            file.flush()
            os.fsync(file.fileno())
        if not is_within_limit:
            self.discard(destination)
            raise PolicyViolationError(f"{url} sent more than the {max_size_bytes} bytes allowed.")
        size: int = destination.stat().st_size
        if total is not None and size != total:
            raise SourceUnavailableError(f"{url} ended after {size} of {total} bytes.")
        return response.headers.get("Content-Type", "")

    def _resumed_range(self, url: str, content_range: str, length: int | None) -> tuple[int, int | None]:
        match: re.Match[str] | None = self.CONTENT_RANGE_PATTERN.fullmatch(content_range.strip())
        if match is None:
            raise SourceUnavailableError(f"{url} answered a range request with Content-Range {content_range!r}.")
        start: int = int(match.group(1))
        end: int = int(match.group(2))
        total: int | None = None if match.group(3) == "*" else int(match.group(3))
        is_consistent: bool = (length is None or end - start + 1 == length) and (total is None or end + 1 == total)
        if not is_consistent:
            raise SourceUnavailableError(f"{url} sent Content-Range {content_range!r} with Content-Length {length}.")
        return start, total

    def _store_validator(self, destination: Path, response: http.client.HTTPResponse) -> None:
        etag: str | None = response.headers.get("ETag")
        validator: str | None = etag if etag is not None and not etag.startswith("W/") else None
        validator = validator or response.headers.get("Last-Modified")
        validator_path: Path = self.validator_path(destination)
        if validator is None:
            validator_path.unlink(missing_ok=True)
        else:
            validator_path.write_text(validator)

    def _total_of_unsatisfied_range(self, error: urllib.error.HTTPError) -> int | None:
        match: re.Match[str] | None = self.UNSATISFIED_RANGE_PATTERN.fullmatch(
            (error.headers.get("Content-Range") or "").strip()
        )
        return int(match.group(1)) if match is not None else None

    def _copy(
        self, url: str, response: BinaryIO, file: BinaryIO, progress: TransferProgress, limit: int | None
    ) -> bool:
        written: int = 0
        while True:
            try:
                chunk: bytes = response.read(self.chunk_bytes)
            except (http.client.HTTPException, OSError) as error:
                raise SourceUnavailableError(f"transfer from {url} broke: {error}") from error
            if not chunk:
                return True
            written += len(chunk)
            if limit is not None and written > limit:
                return False
            file.write(chunk)
            progress.advance(len(chunk))
