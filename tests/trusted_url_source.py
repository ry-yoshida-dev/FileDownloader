from dataclasses import dataclass
from pathlib import Path

from file_downloader import RetrievalContext, RetrievedFile, Source, UrlSource


@dataclass(frozen=True)
class TrustedUrlSource(Source):
    """A URL source that claims an authenticated transport, to test files declared without a digest."""

    url: str

    @property
    def description(self) -> str:
        return self.url

    def host(self, context: RetrievalContext) -> str:
        return UrlSource(self.url).host(context)

    @property
    def is_transport_authenticated(self) -> bool:
        return True

    def retrieve(self, staging_path: Path, context: RetrievalContext) -> RetrievedFile:
        return UrlSource(self.url).retrieve(staging_path, context)
