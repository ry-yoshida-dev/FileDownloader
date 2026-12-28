from collections.abc import Iterator
from pathlib import Path

import pytest
from file_server import FileServer, running_file_server
from hugging_face_account import CredentialSource, HubSettings
from huggingface_hub import constants
from huggingface_hub.utils import _auth  # pyright: ignore[reportPrivateUsage]

from file_downloader import CacheDirectory, FileDownloader, HttpDownloader, RetrievalContext, SilentProgress

TOKEN_VARIABLES: tuple[str, ...] = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_OIDC_RESOURCE", "HF_OIDC_ID_TOKEN")


@pytest.fixture(autouse=True)
def isolated_login(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the stored login to a temporary folder and hide tokens of the environment, so no real token is read."""
    monkeypatch.setattr(constants, "HF_TOKEN_PATH", str(tmp_path / "login" / "token"))
    monkeypatch.setattr(constants, "HF_STORED_TOKENS_PATH", str(tmp_path / "login" / "stored_tokens"))
    monkeypatch.setattr(_auth, "_OAUTH_REFRESH_CACHE", None)
    for name in TOKEN_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def file_server() -> Iterator[FileServer]:
    yield from running_file_server()


@pytest.fixture
def downloader(tmp_path: Path) -> FileDownloader:
    return FileDownloader(cache=CacheDirectory(tmp_path / "cache"), http_downloader=HttpDownloader(timeout_seconds=5.0))


@pytest.fixture
def context() -> RetrievalContext:
    return RetrievalContext(
        filename="a.bin",
        is_offline=False,
        is_cache_refreshed=False,
        max_size_bytes=None,
        progress_factory=SilentProgress,
        http_downloader=HttpDownloader(),
        hub_settings=HubSettings(credential=CredentialSource.ANONYMOUS),
    )
