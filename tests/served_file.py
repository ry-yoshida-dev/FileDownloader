import hashlib
from dataclasses import dataclass


@dataclass
class ServedFile:
    """A file of the test server, with how the server misbehaves when serving it."""

    content: bytes
    content_type: str = "application/octet-stream"
    is_range_supported: bool = True
    is_etag_sent: bool = True
    is_length_sent: bool = True
    fail_after_bytes: int | None = None
    redirect_to: str | None = None

    @property
    def etag(self) -> str:
        return '"' + hashlib.sha256(self.content).hexdigest()[:16] + '"'
