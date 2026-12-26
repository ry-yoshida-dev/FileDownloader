from dataclasses import dataclass

from .errors import PolicyViolationError
from .remote_file import RemoteFile
from .retrieval_context import RetrievalContext
from .source import Source


@dataclass(frozen=True, kw_only=True)
class DownloadPolicy:
    """
    Restrictions every download must meet, for applications that must control what reaches their machines.

    Attributes
    ----------
    allowed_hosts : frozenset[str] | None
        Lowercase host names sources may be requested from, or ``None`` to allow any host. Redirects, such as from a
        release page to its storage service, are followed wherever they lead; a sha256 digest guards their content.
    max_size_bytes : int | None
        Largest file accepted, checked against the declared size, the announced size, and the bytes received, or
        ``None`` for no limit. Files of the Hugging Face cache are checked once downloaded.
    is_digest_required : bool
        Whether every remote file must declare a sha256 digest, even when served over HTTPS.

    Raises
    ------
    ValueError
        If a host is empty or not lowercase, or ``max_size_bytes`` is not positive.
    """

    allowed_hosts: frozenset[str] | None = None
    max_size_bytes: int | None = None
    is_digest_required: bool = False

    def __post_init__(self) -> None:
        if self.allowed_hosts is not None and any(not h or h != h.lower() for h in self.allowed_hosts):
            raise ValueError(f"allowed_hosts must be non-empty lowercase host names. got {sorted(self.allowed_hosts)}")
        if self.max_size_bytes is not None and self.max_size_bytes <= 0:
            raise ValueError(f"max_size_bytes must be positive. got {self.max_size_bytes}")

    def check_file(self, remote_file: RemoteFile) -> None:
        """
        Raise if the declaration of a remote file breaks the policy, before any source is tried.

        Parameters
        ----------
        remote_file : RemoteFile
            File about to be downloaded.

        Raises
        ------
        PolicyViolationError
            If a digest is required but missing, or the declared size exceeds the limit.
        """
        if self.is_digest_required and remote_file.sha256 is None:
            raise PolicyViolationError(f"{remote_file.filename} declares no sha256 digest, which the policy requires.")
        self.check_size(remote_file.filename, remote_file.size_bytes)

    def check_source(self, source: Source, context: RetrievalContext) -> None:
        """
        Raise if a source is on a host the policy does not allow.

        Parameters
        ----------
        source : Source
            Source about to be tried.
        context : RetrievalContext
            Settings of the attempt, which decide the host of some sources.

        Raises
        ------
        PolicyViolationError
            If the host of the source is not allowed.
        """
        if self.allowed_hosts is None:
            return
        host: str = source.host(context)
        if host not in self.allowed_hosts:
            raise PolicyViolationError(f"host {host!r} of {source.description} is not allowed by the policy.")

    def check_size(self, filename: str, size_bytes: int | None) -> None:
        """
        Raise if a size exceeds the limit.

        Parameters
        ----------
        filename : str
            Name of the file, for the message.
        size_bytes : int | None
            Size to check, or ``None`` when unknown.

        Raises
        ------
        PolicyViolationError
            If ``size_bytes`` exceeds ``max_size_bytes``.
        """
        if self.max_size_bytes is not None and size_bytes is not None and size_bytes > self.max_size_bytes:
            raise PolicyViolationError(
                f"{filename} has {size_bytes} bytes, more than the {self.max_size_bytes} the policy allows."
            )
