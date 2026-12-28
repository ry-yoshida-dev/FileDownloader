import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from ..errors import SourceUnavailableError
from ..identifiers import HttpUrlValidator
from ..retrieval_context import RetrievalContext
from ..retrieved_file import RetrievedFile
from ..source import Source


@dataclass(frozen=True)
class UrlSource(Source):
    """
    A file served at an HTTP or HTTPS URL, such as a release asset or a file on a project server.

    Attributes
    ----------
    url : str
        Absolute ``http://`` or ``https://`` URL of the file, in ASCII (percent-encoded).

    Raises
    ------
    ValueError
        If ``url`` is not an absolute HTTP(S) URL in ASCII.
    """

    url: str

    def __post_init__(self) -> None:
        HttpUrlValidator.validate(self.url)

    @property
    def description(self) -> str:
        """
        The URL.

        Returns
        -------
        str
            ``url``.
        """
        return self.url

    def host(self, context: RetrievalContext) -> str:
        """
        Host serving the file.

        Parameters
        ----------
        context : RetrievalContext
            Unused; the host is fixed.

        Returns
        -------
        str
            Lowercase host name of ``url``.
        """
        del context
        return urllib.parse.urlsplit(self.url).hostname or ""

    @property
    def is_transport_authenticated(self) -> bool:
        """
        Whether the URL uses HTTPS.

        Returns
        -------
        bool
            ``True`` for ``https://`` URLs.
        """
        return urllib.parse.urlsplit(self.url).scheme == "https"

    def retrieve(self, staging_path: Path, context: RetrievalContext) -> RetrievedFile:
        """
        Download the URL into ``staging_path``, continuing a partial file of the same content there.

        Parameters
        ----------
        staging_path : Path
            File the body is written to.
        context : RetrievalContext
            Whether the network may be used, progress, and the HTTP transfer.

        Returns
        -------
        RetrievedFile
            The staged file.

        Raises
        ------
        SourceUnavailableError
            If offline, or if the transfer fails.
        PolicyViolationError
            If the file is larger than ``context.max_size_bytes``.
        """
        if context.is_offline:
            raise SourceUnavailableError(f"{self.url} is not cached and the downloader is offline.")
        staging_path.parent.mkdir(parents=True, exist_ok=True)
        context.http_downloader.download(
            self.url, staging_path, context.filename, context.progress_factory, context.max_size_bytes
        )
        return RetrievedFile(path=staging_path, is_staged=True)
