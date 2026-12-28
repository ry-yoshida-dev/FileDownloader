from dataclasses import dataclass

from hugging_face_account import HubSettings

from .transfer import HttpDownloader, TransferProgressFactory


@dataclass(frozen=True, kw_only=True)
class RetrievalContext:
    """
    How sources retrieve their files during one attempt.

    Attributes
    ----------
    filename : str
        Name of the file retrieved, ``RemoteFile.filename``, shown by the progress of its transfers.
    is_offline : bool
        Whether sources must not use the network and deliver only what they have cached: set for the first pass over
        the caches of every source, and for every attempt while ``hub_settings.is_offline``.
    is_cache_refreshed : bool
        Whether sources managing a cache of their own must download the file again instead of using their copy,
        because that copy failed verification.
    max_size_bytes : int | None
        Largest file accepted, or ``None`` for no limit; HTTP(S) transfers stop as soon as it is exceeded.
    progress_factory : TransferProgressFactory
        Opens the progress of each transfer.
    http_downloader : HttpDownloader
        Transfers the bodies of HTTP(S) sources.
    hub_settings : HubSettings
        Token, endpoint, and cache of Hugging Face Hub sources; Hub sources follow ``is_offline`` of the attempt.
    """

    filename: str
    is_offline: bool
    is_cache_refreshed: bool
    max_size_bytes: int | None
    progress_factory: TransferProgressFactory
    http_downloader: HttpDownloader
    hub_settings: HubSettings
