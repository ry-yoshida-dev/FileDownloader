from abc import ABC, abstractmethod
from pathlib import Path

from .retrieval_context import RetrievalContext
from .retrieved_file import RetrievedFile


class Source(ABC):
    """
    A place a file can be retrieved from, such as a URL or a file of a Hugging Face repository.
    """

    @property
    @abstractmethod
    def description(self) -> str:
        """
        Text identifying the source in messages and cache keys, such as its URL.

        Returns
        -------
        str
            Stable description of the source.
        """

    @abstractmethod
    def host(self, context: RetrievalContext) -> str:
        """
        Host name the file is requested from, checked against the allowed hosts of a download policy.

        Parameters
        ----------
        context : RetrievalContext
            Settings of the attempt, which may decide the host, such as the endpoint of a hub.

        Returns
        -------
        str
            Lowercase host name.
        """

    @property
    @abstractmethod
    def is_transport_authenticated(self) -> bool:
        """
        Whether the transport authenticates the server, as HTTPS does, so nobody in between can alter the file.

        Returns
        -------
        bool
            ``False`` for plain HTTP, whose files are accepted only with a sha256 digest to check them against.
        """

    @abstractmethod
    def retrieve(self, staging_path: Path, context: RetrievalContext) -> RetrievedFile:
        """
        Deliver the file.

        Parameters
        ----------
        staging_path : Path
            File to write the content to, in a directory the source creates if needed; it may hold a partial content
            from an interrupted attempt. Sources whose library keeps its own cache leave it untouched and deliver the
            file of that cache instead.
        context : RetrievalContext
            Whether the network may be used, progress, and the HTTP transfer.

        Returns
        -------
        RetrievedFile
            Delivered file, verified afterwards by the downloader.

        Raises
        ------
        SourceUnavailableError
            If the file cannot be delivered, including when it is not cached and ``context.is_offline`` is set.
        """
