from dataclasses import dataclass
from pathlib import PurePosixPath

from .format import ArchiveFormat


@dataclass(frozen=True, kw_only=True)
class ArchiveMember:
    """
    One file inside a downloaded archive, for files published only within a zip or tar file.

    Attributes
    ----------
    path : str
        Path of the member inside the archive, with ``/`` separators.
    archive_format : ArchiveFormat
        Format of the archive.

    Raises
    ------
    ValueError
        If ``path`` is empty, absolute, or contains ``..``.
    """

    path: str
    archive_format: ArchiveFormat

    def __post_init__(self) -> None:
        member: PurePosixPath = PurePosixPath(self.path)
        if (
            not self.path
            or self.path.endswith("/")
            or member.is_absolute()
            or ".." in member.parts
            or member.name in {"", "."}
        ):
            raise ValueError(f"path must be a relative file path inside the archive. got {self.path!r}")

    @property
    def name(self) -> str:
        """
        File name of the member, without its folders.

        Returns
        -------
        str
            Last component of ``path``.
        """
        return PurePosixPath(self.path).name
