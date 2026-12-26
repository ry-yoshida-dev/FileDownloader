from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class RetrievedFile:
    """
    A file a source delivered, before it is verified.

    Attributes
    ----------
    path : Path
        Local file.
    is_staged : bool
        Whether ``path`` is the staging file the downloader handed to the source, to be moved into the cache, rather
        than a file in a cache the source manages itself, which stays where it is.
    """

    path: Path
    is_staged: bool
