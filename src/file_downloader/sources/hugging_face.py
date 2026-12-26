from dataclasses import dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

from hugging_face_account import HubSettings, RepositoryId, RepositoryType

from ..errors import SourceUnavailableError
from ..retrieval_context import RetrievalContext
from ..retrieved_file import RetrievedFile
from ..source import Source


@dataclass(frozen=True, kw_only=True)
class HuggingFaceSource(Source):
    """
    A file of a Hugging Face Hub repository, kept in the Hugging Face cache that ``transformers`` shares.

    ``huggingface_hub`` downloads the file with the token, endpoint, and cache of the ``HubSettings`` in the retrieval
    context, never with settings it would read on its own, and shows its own progress, which
    ``HF_HUB_DISABLE_PROGRESS_BARS`` turns off.

    Attributes
    ----------
    repository_id : str
        ``<owner>/<name>`` of the repository.
    filename : str
        Path of the file in the repository, which may contain folders, without leading or trailing ``/``.
    revision : str
        Branch, tag, or commit hash; a commit hash pins the file for reproducible results.
    repository_type : RepositoryType
        Kind of repository.

    Raises
    ------
    ValueError
        If ``repository_id`` breaks the Hub's rules, ``filename`` is empty or starts or ends with ``/``, or
        ``revision`` is empty.
    """

    repository_id: str
    filename: str
    revision: str = "main"
    repository_type: RepositoryType = RepositoryType.MODEL

    def __post_init__(self) -> None:
        RepositoryId.validate(self.repository_id)
        if not self.filename or self.filename.startswith("/") or self.filename.endswith("/"):
            raise ValueError(f"filename must be a path without leading or trailing '/'. got {self.filename!r}")
        if not self.revision:
            raise ValueError("revision must not be empty.")

    @property
    def description(self) -> str:
        """
        The file as a Hub URI.

        Returns
        -------
        str
            ``hf://<repository_id>/<filename>@<revision>``, with ``datasets/`` or ``spaces/`` before the repository
            of those kinds.
        """
        prefix: str = "" if self.repository_type is RepositoryType.MODEL else f"{self.repository_type.value}s/"
        return f"hf://{prefix}{self.repository_id}/{self.filename}@{self.revision}"

    def host(self, context: RetrievalContext) -> str:
        """
        Host of the Hub the settings download from.

        Parameters
        ----------
        context : RetrievalContext
            Holds the Hub settings.

        Returns
        -------
        str
            Lowercase host name of the settings' endpoint, ``huggingface.co`` unless another is configured.
        """
        return urlsplit(context.hub_settings.resolved_endpoint).hostname or ""

    @property
    def is_transport_authenticated(self) -> bool:
        """
        The Hub is served over HTTPS.

        Returns
        -------
        bool
            Always ``True``.
        """
        return True

    def retrieve(self, staging_path: Path, context: RetrievalContext) -> RetrievedFile:
        """
        Find the file in the Hugging Face cache, downloading it there unless offline.

        Parameters
        ----------
        staging_path : Path
            Unused; the file stays in the Hugging Face cache.
        context : RetrievalContext
            Whether the network may be used, whether the cached copy must be downloaded again, and the Hub settings.

        Returns
        -------
        RetrievedFile
            The file in the Hugging Face cache.

        Raises
        ------
        SourceUnavailableError
            If the repository, revision, or file does not exist or is not accessible, the network or proxy fails, or
            the file is not cached while offline.
        """
        del staging_path
        import huggingface_hub
        from huggingface_hub import errors
        from huggingface_hub.errors import XetDownloadError

        # The base of the HTTP client's transport errors, which huggingface_hub re-exports without declaring it.
        transport_error: type[Exception] = cast(type[Exception], getattr(errors, "HTTPError"))

        settings: HubSettings = context.hub_settings.with_offline(True) if context.is_offline else context.hub_settings
        try:
            downloaded: str = huggingface_hub.hf_hub_download(
                repo_id=self.repository_id,
                filename=self.filename,
                revision=self.revision,
                repo_type=self.repository_type.value,
                force_download=context.is_cache_refreshed and not settings.is_offline,
                library_name="file-downloader",
                **settings.download_keywords(),
            )
        except (OSError, ValueError, transport_error, XetDownloadError) as error:
            # OSError covers the Hub's HTTP and cache-miss errors, ValueError its validation errors, and HTTPError the
            # transport errors (timeouts, proxies, broken streams) it re-raises after retrying.
            raise SourceUnavailableError(f"{self.description} could not be retrieved: {error}") from error
        return RetrievedFile(path=Path(downloaded), is_staged=False)
