import html
import re
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from ..errors import SourceUnavailableError
from ..retrieval_context import RetrievalContext
from ..retrieved_file import RetrievedFile
from ..source import Source


@dataclass(frozen=True)
class GoogleDriveSource(Source):
    """
    A file shared on Google Drive with anyone who has the link, where many older checkpoints are published.

    The file is requested with the confirmation that skips the virus scan warning of large files. When Google still
    answers with its warning page, the confirmation form of that page is submitted once. Any other page, such as when
    the file is not public or its download quota is exhausted, makes the source unavailable.

    Attributes
    ----------
    file_id : str
        Identifier in the sharing link, as in ``https://drive.google.com/file/d/<file_id>/view``.

    Raises
    ------
    ValueError
        If ``file_id`` contains characters other than letters, digits, ``-`` and ``_``.
    """

    file_id: str
    DOWNLOAD_URL: ClassVar[str] = "https://drive.usercontent.google.com/download"
    FILE_ID_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_-]+")
    FORM_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r'<form[^>]*\baction="([^"]+)"[^>]*>(.*?)</form>', re.S)
    HIDDEN_INPUT_PATTERN: ClassVar[re.Pattern[str]] = re.compile(
        r'<input[^>]*\btype="hidden"[^>]*\bname="([^"]+)"[^>]*\bvalue="([^"]*)"', re.S
    )
    HTML_SIGNATURES: ClassVar[tuple[bytes, ...]] = (b"<!doctype html", b"<html")
    PAGE_PREFIX_BYTES: ClassVar[int] = 1 << 20

    def __post_init__(self) -> None:
        if self.FILE_ID_PATTERN.fullmatch(self.file_id) is None:
            raise ValueError(f"file_id must contain only letters, digits, '-' and '_'. got {self.file_id!r}")

    @property
    def description(self) -> str:
        """
        The sharing link of the file.

        Returns
        -------
        str
            ``https://drive.google.com/file/d/<file_id>``.
        """
        return f"https://drive.google.com/file/d/{self.file_id}"

    def host(self, context: RetrievalContext) -> str:
        """
        Host serving the content of Drive files.

        Parameters
        ----------
        context : RetrievalContext
            Unused; the host is fixed.

        Returns
        -------
        str
            Host of ``DOWNLOAD_URL``.
        """
        del context
        return urllib.parse.urlsplit(self.DOWNLOAD_URL).hostname or ""

    @property
    def is_transport_authenticated(self) -> bool:
        """
        Google Drive is served over HTTPS.

        Returns
        -------
        bool
            Always ``True``.
        """
        return True

    @property
    def download_url(self) -> str:
        """
        URL that serves the content of the file directly.

        Returns
        -------
        str
            Download URL with the confirmation parameter.
        """
        query: str = urllib.parse.urlencode({"id": self.file_id, "export": "download", "confirm": "t"})
        return f"{self.DOWNLOAD_URL}?{query}"

    def retrieve(self, staging_path: Path, context: RetrievalContext) -> RetrievedFile:
        """
        Download the file into ``staging_path``.

        Parameters
        ----------
        staging_path : Path
            File the content is written to.
        context : RetrievalContext
            Whether the network may be used, progress, and the HTTP transfer.

        Returns
        -------
        RetrievedFile
            The staged file.

        Raises
        ------
        SourceUnavailableError
            If offline, if the transfer fails, or if Google answers with a page instead of the file.
        PolicyViolationError
            If the file is larger than ``context.max_size_bytes``.
        """
        if context.is_offline:
            raise SourceUnavailableError(f"{self.description} is not cached and the downloader is offline.")
        staging_path.parent.mkdir(parents=True, exist_ok=True)
        url: str = self.download_url
        for _ in range(2):
            content_type: str = context.http_downloader.download(
                url, staging_path, context.filename, context.progress_factory, context.max_size_bytes
            )
            if not self._is_page(content_type, staging_path):
                return RetrievedFile(path=staging_path, is_staged=True)
            confirmation_url: str | None = self._confirmation_url(staging_path)
            context.http_downloader.discard(staging_path)
            if confirmation_url is None:
                break
            url = confirmation_url
        raise SourceUnavailableError(
            f"{self.description} answered with a page instead of the file; it may not be shared publicly or its "
            + "download quota may be exhausted."
        )

    def _is_page(self, content_type: str, path: Path) -> bool:
        if content_type.lower().startswith("text/html"):
            return True
        if content_type:
            return False
        with path.open("rb") as file:
            prefix: bytes = file.read(64).lstrip().lower()
        return prefix.startswith(self.HTML_SIGNATURES)

    def _confirmation_url(self, page_path: Path) -> str | None:
        with page_path.open("rb") as file:
            page: str = file.read(self.PAGE_PREFIX_BYTES).decode("utf-8", errors="replace")
        form: re.Match[str] | None = self.FORM_PATTERN.search(page)
        if form is None:
            return None
        action: str = html.unescape(form.group(1))
        if urllib.parse.urlsplit(action).hostname != urllib.parse.urlsplit(self.DOWNLOAD_URL).hostname:
            return None
        fields: dict[str, str] = {
            html.unescape(n): html.unescape(v) for n, v in self.HIDDEN_INPUT_PATTERN.findall(form.group(2))
        }
        if fields.get("id") != self.file_id:
            return None
        return f"{action}?{urllib.parse.urlencode(fields)}"
