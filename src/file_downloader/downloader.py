import os
from dataclasses import dataclass, field
from pathlib import Path

from hugging_face_account import HubSettings

from .archive import ArchiveMember, MemberExtractor
from .cache_directory import CacheDirectory
from .download_policy import DownloadPolicy
from .errors import DownloadError, IntegrityError, PolicyViolationError, SourceFailure, SourceUnavailableError
from .file_verifier import FileVerifier
from .remote_file import RemoteFile
from .retrieval_context import RetrievalContext
from .retrieved_file import RetrievedFile
from .source import Source
from .transfer import HttpDownloader, SilentProgress, TransferProgressFactory


@dataclass(frozen=True, kw_only=True)
class FileDownloader:
    """
    Obtains remote files: from a cache when present, otherwise from their sources in order, verified.

    Every source is first asked for a copy it has cached, without network access, so a file obtained once is found
    again offline even when its original source has gone; only then are the sources tried over the network, in order.
    A file is placed in the cache only after its size and digest are verified, flushed to disk, and renamed
    atomically, so the cache never holds a partial or corrupt file. Files kept in caches of other libraries, such as
    the Hugging Face cache, stay there and are hashed once, then trusted while their size and modification time are
    unchanged. A file that fails verification after a resumed transfer or from another library's cache is downloaded
    once more from the start before the next source is tried. Concurrent processes downloading one file transfer it
    once.

    Attributes
    ----------
    cache : CacheDirectory
        Where files are kept.
    policy : DownloadPolicy
        Hosts, digests, and sizes every download must meet; unrestricted by default.
    is_archive_kept : bool
        Whether a downloaded archive is kept after its member is taken out; dropping it halves the disk used but
        downloads the archive again when another member is wanted.
    lock_timeout_seconds : float | None
        Longest wait for another process downloading the same file, or ``None`` to wait indefinitely.
    progress_factory : TransferProgressFactory
        Opens the progress of each transfer; nothing is shown by default.
    http_downloader : HttpDownloader
        Timeout, block size, and user agent of HTTP(S) transfers.
    hub_settings : HubSettings
        Token, endpoint, and cache of Hugging Face Hub sources, and the offline mode of every source: with
        ``hub_settings.is_offline``, only cached copies are used and no source, of any kind, sends a request. By
        default ``HF_TOKEN``, else the stored ``hf auth login`` token, the ``HF_ENDPOINT`` endpoint, the Hugging Face
        cache, and online.

    Raises
    ------
    ValueError
        If ``lock_timeout_seconds`` is negative.
    """

    cache: CacheDirectory = field(default_factory=CacheDirectory.default)
    policy: DownloadPolicy = field(default_factory=DownloadPolicy)
    is_archive_kept: bool = True
    lock_timeout_seconds: float | None = None
    progress_factory: TransferProgressFactory = SilentProgress
    http_downloader: HttpDownloader = field(default_factory=HttpDownloader)
    hub_settings: HubSettings = field(default_factory=HubSettings)

    def __post_init__(self) -> None:
        if self.lock_timeout_seconds is not None and self.lock_timeout_seconds < 0:
            raise ValueError(f"lock_timeout_seconds must not be negative. got {self.lock_timeout_seconds}")

    def download(self, remote_file: RemoteFile) -> Path:
        """
        Return a local, verified copy of a remote file, or of its archive member, downloading it if needed.

        Parameters
        ----------
        remote_file : RemoteFile
            File to obtain.

        Returns
        -------
        Path
            Local file, or the archive member taken out of it.

        Raises
        ------
        PolicyViolationError
            If the declaration of the file breaks the policy.
        DownloadError
            If no source delivers a file with the declared size and digest within the policy.
        FileNotFoundError
            If the downloaded archive lacks the declared member.
        ValueError
            If the downloaded archive cannot be read in the declared format.
        filelock.Timeout
            If another process holds the file longer than ``lock_timeout_seconds``.
        OSError
            If the cache cannot be written.
        """
        if remote_file.archive_member is None:
            return self.download_without_extraction(remote_file)
        member_path: Path = self.cache.member_path(remote_file)
        if member_path.is_file():
            return member_path
        self.policy.check_file(remote_file)
        with self.cache.lock(remote_file, self.lock_timeout_seconds):
            if member_path.is_file():
                return member_path
            archive: Path = self._obtain(remote_file)
            self._extract(remote_file.archive_member, archive, member_path)
            if not self.is_archive_kept and archive == self.cache.file_path(remote_file):
                archive.unlink()
        return member_path

    def download_without_extraction(self, remote_file: RemoteFile) -> Path:
        """
        Return a local, verified copy of a remote file itself, even when it declares an archive member.

        Parameters
        ----------
        remote_file : RemoteFile
            File to obtain.

        Returns
        -------
        Path
            Local file, such as the archive itself to publish as a mirror.

        Raises
        ------
        PolicyViolationError
            If the declaration of the file breaks the policy.
        DownloadError
            If no source delivers a file with the declared size and digest within the policy.
        filelock.Timeout
            If another process holds the file longer than ``lock_timeout_seconds``.
        OSError
            If the cache cannot be written.
        """
        cached: Path = self.cache.file_path(remote_file)
        if cached.is_file():
            return cached
        self.policy.check_file(remote_file)
        with self.cache.lock(remote_file, self.lock_timeout_seconds):
            return self._obtain(remote_file)

    def _obtain(self, remote_file: RemoteFile) -> Path:
        cached: Path = self.cache.file_path(remote_file)
        if cached.is_file():
            return cached
        offline_failures: list[SourceFailure] = []
        for source in remote_file.sources:
            try:
                return self._attempt(remote_file, source, is_offline=True, is_cache_refreshed=False)
            except (SourceUnavailableError, IntegrityError, PolicyViolationError) as error:
                offline_failures.append(SourceFailure(source=source.description, error=error))
        if self.hub_settings.is_offline:
            raise DownloadError(remote_file.filename, tuple(offline_failures))
        failures: list[SourceFailure] = []
        for source in remote_file.sources:
            try:
                return self._attempt_online(remote_file, source)
            except (SourceUnavailableError, IntegrityError, PolicyViolationError) as error:
                failures.append(SourceFailure(source=source.description, error=error))
        raise DownloadError(remote_file.filename, tuple(failures))

    def _attempt_online(self, remote_file: RemoteFile, source: Source) -> Path:
        self.policy.check_source(source, self._context(remote_file, is_offline=False, is_cache_refreshed=False))
        is_resuming: bool = self.cache.staging_path(remote_file, source.description).is_file()
        retrieved: RetrievedFile = self._retrieve(remote_file, source, is_offline=False, is_cache_refreshed=False)
        try:
            return self._accept(remote_file, retrieved)
        except IntegrityError:
            if retrieved.is_staged and not is_resuming:
                raise
        # The resumed or source-cached copy was wrong; one complete download tells whether the source itself is.
        retrieved = self._retrieve(remote_file, source, is_offline=False, is_cache_refreshed=True)
        return self._accept(remote_file, retrieved)

    def _attempt(self, remote_file: RemoteFile, source: Source, is_offline: bool, is_cache_refreshed: bool) -> Path:
        return self._accept(remote_file, self._retrieve(remote_file, source, is_offline, is_cache_refreshed))

    def _retrieve(
        self, remote_file: RemoteFile, source: Source, is_offline: bool, is_cache_refreshed: bool
    ) -> RetrievedFile:
        context: RetrievalContext = self._context(remote_file, is_offline, is_cache_refreshed)
        return source.retrieve(self.cache.staging_path(remote_file, source.description), context)

    def _context(self, remote_file: RemoteFile, is_offline: bool, is_cache_refreshed: bool) -> RetrievalContext:
        return RetrievalContext(
            filename=remote_file.filename,
            is_offline=is_offline,
            is_cache_refreshed=is_cache_refreshed,
            max_size_bytes=self.policy.max_size_bytes,
            progress_factory=self.progress_factory,
            http_downloader=self.http_downloader,
            hub_settings=self.hub_settings,
        )

    def _accept(self, remote_file: RemoteFile, retrieved: RetrievedFile) -> Path:
        if not retrieved.is_staged:
            self._verify_external(remote_file, retrieved.path)
            return retrieved.path
        self._verify_staged(remote_file, retrieved.path)
        cached: Path = self.cache.file_path(remote_file)
        os.replace(retrieved.path, cached)
        self.http_downloader.validator_path(retrieved.path).unlink(missing_ok=True)
        return cached

    def _verify_staged(self, remote_file: RemoteFile, path: Path) -> None:
        try:
            FileVerifier.verify(path, remote_file.size_bytes, remote_file.sha256)
        except IntegrityError:
            self.http_downloader.discard(path)
            raise

    def _verify_external(self, remote_file: RemoteFile, path: Path) -> None:
        self.policy.check_size(remote_file.filename, path.stat().st_size)
        marker: Path = self.cache.verification_marker(remote_file, path)
        status: os.stat_result = path.resolve().stat()
        stamp: str = f"{status.st_size}:{status.st_mtime_ns}:{status.st_ino}"
        if marker.is_file() and marker.read_text() == stamp:
            return
        marker.unlink(missing_ok=True)
        FileVerifier.verify(path, remote_file.size_bytes, remote_file.sha256)
        marker.parent.mkdir(parents=True, exist_ok=True)
        partial: Path = marker.with_name(marker.name + ".partial")
        partial.write_text(stamp)
        os.replace(partial, marker)

    @staticmethod
    def _extract(member: ArchiveMember, archive: Path, member_path: Path) -> None:
        member_path.parent.mkdir(parents=True, exist_ok=True)
        partial: Path = member_path.with_name(member_path.name + ".partial")
        try:
            MemberExtractor.extract(archive, member, partial)
            with partial.open("rb+") as file:
                os.fsync(file.fileno())
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        os.replace(partial, member_path)
