from dataclasses import dataclass
from pathlib import PurePath

from .archive import ArchiveMember
from .identifiers import Sha256DigestValidator
from .source import Source


@dataclass(frozen=True, kw_only=True)
class RemoteFile:
    """
    A file to download: where it can be found, and how to recognize its content.

    The sources are tried in order, so the first is the original and the rest are mirrors. With ``sha256``, a file
    from any source is accepted only if its content matches, and the cached copy is shared by every source.

    Attributes
    ----------
    filename : str
        Name the file is cached under, without folders.
    sources : tuple[Source, ...]
        Places holding the file, tried in order.
    sha256 : str | None
        Lowercase hexadecimal sha256 digest of the file, or ``None`` when it is not known, in which case the first
        copy obtained is kept.
    size_bytes : int | None
        Size of the file in bytes, checked before hashing, or ``None`` when not known.
    archive_member : ArchiveMember | None
        File to take out of the downloaded archive, or ``None`` to use the downloaded file itself. ``sha256`` and
        ``size_bytes`` describe the archive.

    Raises
    ------
    ValueError
        If ``filename`` is not a plain file name, ``sources`` is empty, ``sha256`` is not 64 lowercase hexadecimal
        digits, ``size_bytes`` is negative, or a source over an unauthenticated transport has no ``sha256`` to be
        checked against.
    """

    filename: str
    sources: tuple[Source, ...]
    sha256: str | None = None
    size_bytes: int | None = None
    archive_member: ArchiveMember | None = None

    def __post_init__(self) -> None:
        if not self.filename or PurePath(self.filename).name != self.filename or self.filename in {".", ".."}:
            raise ValueError(f"filename must be a plain file name without folders. got {self.filename!r}")
        if "\\" in self.filename:
            raise ValueError(f"filename must not contain backslashes. got {self.filename!r}")
        if not self.sources:
            raise ValueError("sources must contain at least one source.")
        if self.sha256 is not None:
            Sha256DigestValidator.validate(self.sha256)
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError(f"size_bytes must not be negative. got {self.size_bytes}")
        unauthenticated: list[str] = [s.description for s in self.sources if not s.is_transport_authenticated]
        if unauthenticated and self.sha256 is None:
            raise ValueError(f"sources over unauthenticated transports need sha256 to be checked: {unauthenticated}")

    @property
    def result_name(self) -> str:
        """
        Name of the file a download yields: the archive member's name, or ``filename``.

        Returns
        -------
        str
            File name of the downloaded result.
        """
        return self.archive_member.name if self.archive_member is not None else self.filename
