import hashlib
from dataclasses import dataclass


@dataclass
class ServedFile:
    """
    A file of the test server, with how the server misbehaves when serving it.

    With ``content_range``, every answer is partial content said to be that range.
    """

    content: bytes
    content_type: str = "application/octet-stream"
    is_range_supported: bool = True
    is_etag_sent: bool = True
    is_etag_weak: bool = False
    is_length_sent: bool = True
    is_chunking_broken: bool = False
    last_modified: str | None = None
    content_range: str | None = None
    fail_after_bytes: int | None = None
    redirect_to: str | None = None

    @property
    def etag(self) -> str:
        return '"' + hashlib.sha256(self.content).hexdigest()[:16] + '"'
