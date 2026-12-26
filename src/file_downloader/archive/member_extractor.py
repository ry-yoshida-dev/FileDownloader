import lzma
import shutil
import tarfile
import zipfile
import zlib
from pathlib import Path
from typing import IO

from .format import ArchiveFormat
from .member import ArchiveMember


class MemberExtractor:
    """
    Copies one regular file out of an archive, without extracting anything else.

    Only the bytes of the member are read, so links and paths of other members cannot escape the destination. A member
    is also found when the archive stores its path with a leading ``./``, as ``tar -C dir .`` does.
    """

    @staticmethod
    def extract(archive: Path, member: ArchiveMember, destination: Path) -> None:
        """
        Write the content of ``member`` to ``destination``.

        Parameters
        ----------
        archive : Path
            Archive file.
        member : ArchiveMember
            Member to copy.
        destination : Path
            File to write, replaced when it exists.

        Raises
        ------
        FileNotFoundError
            If the archive has no regular file at the member path.
        ValueError
            If the archive is not of the declared format, is corrupt, encrypted, or uses an unsupported compression.
        """
        match member.archive_format:
            case ArchiveFormat.ZIP:
                MemberExtractor._extract_zip(archive, member, destination)
            case ArchiveFormat.TAR:
                MemberExtractor._extract_tar(archive, member, destination)

    @staticmethod
    def _candidate_paths(member: ArchiveMember) -> tuple[str, str]:
        return member.path, f"./{member.path}"

    @staticmethod
    def _extract_zip(archive: Path, member: ArchiveMember, destination: Path) -> None:
        try:
            with zipfile.ZipFile(archive) as opened:
                names: set[str] = set(opened.namelist())
                found: list[str] = [path for path in MemberExtractor._candidate_paths(member) if path in names]
                if not found:
                    raise FileNotFoundError(f"{archive.name} has no member {member.path}.")
                if opened.getinfo(found[0]).is_dir():
                    raise FileNotFoundError(f"{member.path} in {archive.name} is a directory.")
                with opened.open(found[0]) as source:
                    MemberExtractor._copy(source, destination)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error, EOFError) as error:
            # RuntimeError: encrypted member; NotImplementedError: unsupported compression method.
            raise ValueError(f"{member.path} cannot be read from {archive.name} as a zip archive: {error}") from error

    @staticmethod
    def _extract_tar(archive: Path, member: ArchiveMember, destination: Path) -> None:
        try:
            with tarfile.open(archive, mode="r:*") as opened:
                names: set[str] = set(opened.getnames())
                found: list[str] = [path for path in MemberExtractor._candidate_paths(member) if path in names]
                if not found:
                    raise FileNotFoundError(f"{archive.name} has no member {member.path}.")
                info: tarfile.TarInfo = opened.getmember(found[0])
                source: IO[bytes] | None = opened.extractfile(info) if info.isreg() else None
                if source is None:
                    raise FileNotFoundError(f"{member.path} in {archive.name} is not a regular file.")
                with source:
                    MemberExtractor._copy(source, destination)
        except (tarfile.TarError, zlib.error, lzma.LZMAError, EOFError) as error:
            raise ValueError(f"{member.path} cannot be read from {archive.name} as a tar archive: {error}") from error

    @staticmethod
    def _copy(source: IO[bytes], destination: Path) -> None:
        with destination.open("wb") as file:
            shutil.copyfileobj(source, file)
