import hashlib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Self

from filelock import FileLock

from .remote_file import RemoteFile


@dataclass(frozen=True)
class CacheDirectory:
    """
    Where downloaded files are kept, and how one remote file maps to its place there.

    Files with a known sha256 digest are kept under ``sha256/<digest>/``, so remote files with the same content share
    one entry whatever their sources. Others are kept under ``source/<hash of the first source>/``. Each entry holds
    the file, partial transfers per source under ``partial/``, members taken out of archives under ``members/``, and
    markers of files verified in caches of other libraries under ``verified/``.

    Attributes
    ----------
    root : Path
        Directory holding the cache; created on first use.
    """

    root: Path
    ENVIRONMENT_VARIABLE: ClassVar[str] = "FILE_DOWNLOADER_CACHE"
    FOLDER_NAME: ClassVar[str] = "file_downloader"

    @classmethod
    def default(cls) -> Self:
        """
        Locate the default cache.

        It is the directory named by ``FILE_DOWNLOADER_CACHE``, else ``$XDG_CACHE_HOME/file_downloader``, else
        ``~/.cache/file_downloader``.

        Returns
        -------
        Self
            Default cache directory.
        """
        configured: str | None = os.environ.get(cls.ENVIRONMENT_VARIABLE)
        if configured:
            return cls(Path(configured).expanduser())
        cache_home: str | None = os.environ.get("XDG_CACHE_HOME")
        base: Path = Path(cache_home).expanduser() if cache_home else Path.home() / ".cache"
        return cls(base / cls.FOLDER_NAME)

    def entry(self, remote_file: RemoteFile) -> Path:
        """
        Directory of one remote file.

        Parameters
        ----------
        remote_file : RemoteFile
            File whose entry is wanted.

        Returns
        -------
        Path
            Entry directory, which may not exist yet.
        """
        if remote_file.sha256 is not None:
            return self.root / "sha256" / remote_file.sha256
        return self.root / "source" / self._hash(remote_file.sources[0].description)

    def file_path(self, remote_file: RemoteFile) -> Path:
        """
        Path the downloaded file is kept at.

        Parameters
        ----------
        remote_file : RemoteFile
            File to locate.

        Returns
        -------
        Path
            ``<entry>/<filename>``.
        """
        return self.entry(remote_file) / remote_file.filename

    def member_path(self, remote_file: RemoteFile) -> Path:
        """
        Path the archive member of a remote file is kept at.

        Parameters
        ----------
        remote_file : RemoteFile
            File with an archive member.

        Returns
        -------
        Path
            ``<entry>/members/<hash of member path>/<member name>``.

        Raises
        ------
        ValueError
            If the remote file has no archive member.
        """
        if remote_file.archive_member is None:
            raise ValueError(f"{remote_file.filename} has no archive member.")
        member_key: str = self._hash(remote_file.archive_member.path)
        return self.entry(remote_file) / "members" / member_key / remote_file.archive_member.name

    def staging_path(self, remote_file: RemoteFile, source_description: str) -> Path:
        """
        Path a source writes a partial transfer to, kept per source so partial contents of two sources never mix.

        Parameters
        ----------
        remote_file : RemoteFile
            File being downloaded.
        source_description : str
            Description of the source writing.

        Returns
        -------
        Path
            ``<entry>/partial/<hash of source>``.
        """
        return self.entry(remote_file) / "partial" / self._hash(source_description)

    def verification_marker(self, remote_file: RemoteFile, path: Path) -> Path:
        """
        Marker recording that a file kept in another library's cache was verified against a remote file.

        Parameters
        ----------
        remote_file : RemoteFile
            Declaration the file was verified against.
        path : Path
            Verified file.

        Returns
        -------
        Path
            ``<entry>/verified/<hash of resolved path>``, holding the size, modification time, and inode of the file.
        """
        return self.entry(remote_file) / "verified" / self._hash(str(path.resolve()))

    def lock(self, remote_file: RemoteFile, timeout_seconds: float | None) -> FileLock:
        """
        Inter-process lock of one entry, so that concurrent downloads of a file transfer it once.

        File locks are unreliable on network file systems such as NFS; keep the cache on a local disk.

        Parameters
        ----------
        remote_file : RemoteFile
            File to lock.
        timeout_seconds : float | None
            Longest wait for another process, or ``None`` to wait indefinitely.

        Returns
        -------
        FileLock
            Lock to hold while the entry is written, raising ``filelock.Timeout`` when the wait runs out; its
            directory is created.
        """
        entry: Path = self.entry(remote_file)
        entry.mkdir(parents=True, exist_ok=True)
        return FileLock(entry / ".lock", timeout=-1 if timeout_seconds is None else timeout_seconds)

    def remove(self, remote_file: RemoteFile) -> None:
        """
        Delete the entry of a remote file, such as to download again a file declared without a digest.

        Files kept in caches of other libraries, such as the Hugging Face cache, are left to those libraries.

        Parameters
        ----------
        remote_file : RemoteFile
            File whose entry is deleted.
        """
        entry: Path = self.entry(remote_file)
        if not entry.is_dir():
            return
        with self.lock(remote_file, timeout_seconds=None):
            for child in entry.iterdir():
                if child.name == ".lock":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()

    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()
