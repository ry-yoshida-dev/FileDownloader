import hashlib
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

import huggingface_hub
import pytest
from fake_hub import FakeHub
from file_server import FileServer
from hugging_face_account import AccessToken, CredentialSource, HubSettings, RepositoryType
from huggingface_hub.errors import LocalEntryNotFoundError
from recording_progress import RecordingProgress
from served_file import ServedFile

from file_downloader import (
    CacheDirectory,
    DownloadError,
    DownloadPolicy,
    FileDownloader,
    GoogleDriveSource,
    HuggingFaceSource,
    IntegrityError,
    RemoteFile,
    RetrievalContext,
    UrlSource,
)
from file_downloader.transfer import SecureRedirectHandler

CONTENT: bytes = b"model weights" * 1000
DIGEST: str = hashlib.sha256(CONTENT).hexdigest()


@pytest.mark.parametrize(
    "url", ["ftp://example.com/a", "file:///etc/passwd", "example.com/a", "https://", "https://例え.jp/a"]
)
def test_url_source_accepts_only_ascii_http_urls(url: str) -> None:
    with pytest.raises(ValueError, match="HTTP or HTTPS"):
        UrlSource(url)


def test_url_source_transport_and_host(context: RetrievalContext) -> None:
    assert UrlSource("https://Example.com/a").is_transport_authenticated
    assert UrlSource("https://Example.com/a").host(context) == "example.com"
    assert not UrlSource("http://example.com/a").is_transport_authenticated


@pytest.mark.parametrize(
    ("origin", "target"), [("https://a.org/x", "http://a.org/x"), ("http://a.org/x", "file:///etc/passwd")]
)
def test_redirect_handler_refuses_downgrades_and_other_schemes(origin: str, target: str) -> None:
    import http.client
    import io

    with pytest.raises(urllib.error.URLError, match="refused"):
        SecureRedirectHandler().redirect_request(
            urllib.request.Request(origin), io.BytesIO(), 302, "Found", http.client.HTTPMessage(), target
        )


def test_google_drive_source_validates_id(context: RetrievalContext) -> None:
    with pytest.raises(ValueError, match="file_id"):
        GoogleDriveSource("a/b?c")
    source: GoogleDriveSource = GoogleDriveSource("1AbC_d-E")
    assert source.description == "https://drive.google.com/file/d/1AbC_d-E"
    assert "id=1AbC_d-E" in source.download_url
    assert source.host(context) == "drive.usercontent.google.com"


def test_google_drive_page_instead_of_file_is_unavailable(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    file_server.files["download"] = ServedFile(b"<html>quota exceeded</html>", content_type="Text/HTML; charset=utf-8")
    remote_file: RemoteFile = RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST)
    with pytest.raises(DownloadError, match="page instead of the file"):
        downloader.download(remote_file)
    assert not downloader.cache.staging_path(remote_file, GoogleDriveSource("abc").description).exists()
    file_server.files["download"] = ServedFile(CONTENT)
    assert downloader.download(remote_file).read_bytes() == CONTENT


def test_google_drive_page_without_content_type_is_detected(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    file_server.files["download"] = ServedFile(b"  <!DOCTYPE html><p>no</p>", content_type="")
    with pytest.raises(DownloadError, match="page instead"):
        downloader.download(RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST))


def test_google_drive_virus_scan_form_is_confirmed(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    action: str = file_server.url("confirmed")
    form: bytes = (
        f'<html><form id="download-form" action="{action}" method="get">'
        + '<input type="hidden" name="id" value="abc"><input type="hidden" name="uuid" value="u-1">'
        + "</form></html>"
    ).encode()
    file_server.files["download"] = ServedFile(form, content_type="text/html")
    file_server.files["confirmed"] = ServedFile(CONTENT)
    path: Path = downloader.download(RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST))
    assert path.read_bytes() == CONTENT
    assert any(path_ == "/confirmed" for path_, _ in file_server.requests)


@pytest.mark.parametrize(
    ("host", "file_id"), [("http://localhost:1", "abc"), ("", "another")], ids=["other-host", "other-file"]
)
def test_google_drive_form_leading_elsewhere_is_not_followed(
    host: str, file_id: str, file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    action: str = f"{host or file_server.base_url}/confirmed"
    form: str = f'<form action="{action}"><input type="hidden" name="id" value="{file_id}"></form>'
    file_server.files["download"] = ServedFile(form.encode(), content_type="text/html")
    file_server.files["confirmed"] = ServedFile(CONTENT)
    with pytest.raises(DownloadError, match="page instead"):
        downloader.download(RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST))
    assert [path for path, _ in file_server.requests] == ["/download"]


def test_google_drive_form_is_confirmed_once_only(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    form: str = f'<form action="{file_server.url("download")}"><input type="hidden" name="id" value="abc"></form>'
    file_server.files["download"] = ServedFile(form.encode(), content_type="text/html")
    with pytest.raises(DownloadError, match="page instead"):
        downloader.download(RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST))
    assert file_server.request_count("download") == 2


def test_file_of_google_drive_without_content_type(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    file_server.files["download"] = ServedFile(CONTENT, content_type="")
    remote_file: RemoteFile = RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST)
    assert downloader.download(remote_file).read_bytes() == CONTENT


def test_google_drive_and_hugging_face_need_no_digest() -> None:
    hub: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a")
    assert RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"), hub)).sha256 is None


def test_google_drive_progress_receives_the_file_name(
    file_server: FileServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GoogleDriveSource, "DOWNLOAD_URL", file_server.url("download"))
    monkeypatch.setattr(RecordingProgress, "finished", [])
    file_server.files["download"] = ServedFile(CONTENT)
    downloader: FileDownloader = FileDownloader(cache=CacheDirectory(tmp_path), progress_factory=RecordingProgress)
    downloader.download(RemoteFile(filename="a.bin", sources=(GoogleDriveSource("abc"),), sha256=DIGEST))
    assert RecordingProgress.finished == [(len(CONTENT), "a.bin", len(CONTENT))]


@pytest.mark.parametrize("repository_id", ["a--b/c", "../x", "a/b/c", "-a/b", "a/b."])
def test_hugging_face_repository_rules(repository_id: str) -> None:
    with pytest.raises(ValueError, match="repository id"):
        HuggingFaceSource(repository_id=repository_id, filename="a")


def test_hugging_face_source_validates_fields() -> None:
    with pytest.raises(ValueError, match="filename"):
        HuggingFaceSource(repository_id="o/r", filename="/a")
    with pytest.raises(ValueError, match="revision"):
        HuggingFaceSource(repository_id="o/r", filename="a", revision="")


def test_hugging_face_description_names_kind() -> None:
    model: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="w/a.onnx", revision="v1")
    dataset: HuggingFaceSource = HuggingFaceSource(
        repository_id="o/r", filename="a", repository_type=RepositoryType.DATASET
    )
    assert model.description == "hf://o/r/w/a.onnx@v1"
    assert dataset.description == "hf://datasets/o/r/a@main"


def hub_file(tmp_path: Path, content: bytes) -> Path:
    path: Path = tmp_path / "hub" / "a.onnx"
    path.parent.mkdir(parents=True)
    path.write_bytes(content)
    return path


def test_hugging_face_file_stays_in_hub_cache_and_is_hashed_once(
    tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub: FakeHub = FakeHub(hub_file(tmp_path, CONTENT))
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    hashed: list[Path] = []

    def record_hashing(path: Path) -> str:
        hashed.append(path)
        return hashlib.sha256(path.read_bytes()).hexdigest()

    monkeypatch.setattr("file_downloader.file_verifier.FileVerifier.sha256", record_hashing)
    remote_file: RemoteFile = RemoteFile(
        filename="a.onnx", sources=(HuggingFaceSource(repository_id="o/r", filename="a.onnx"),), sha256=DIGEST
    )
    assert downloader.download(remote_file) == hub.path
    assert downloader.download(remote_file) == hub.path
    assert len(hashed) == 1
    assert [call["local_files_only"] for call in hub.calls] == [True, True]


def test_hugging_face_file_is_verified_again_after_a_change(
    tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub: FakeHub = FakeHub(hub_file(tmp_path, CONTENT))
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a.onnx")
    remote_file: RemoteFile = RemoteFile(filename="a.onnx", sources=(source,), sha256=DIGEST)
    assert downloader.download(remote_file) == hub.path
    hub.path.write_bytes(b"changed")
    with pytest.raises(DownloadError, match="sha256"):
        downloader.download(remote_file)
    # A later snapshot of the same file lies at another path of the cache.
    hub.path = tmp_path / "hub" / "later.onnx"
    hub.path.write_bytes(CONTENT)
    assert downloader.download(remote_file) == hub.path


def test_policy_limits_files_of_the_hub_cache(
    tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", FakeHub(hub_file(tmp_path, CONTENT)).download)
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a.onnx")
    remote_file: RemoteFile = RemoteFile(filename="a.onnx", sources=(source,), sha256=DIGEST)
    exact: DownloadPolicy = DownloadPolicy(max_size_bytes=len(CONTENT))
    with pytest.raises(DownloadError, match="policy allows"):
        replace(downloader, policy=DownloadPolicy(max_size_bytes=len(CONTENT) - 1)).download(remote_file)
    assert replace(downloader, policy=exact).download(remote_file).read_bytes() == CONTENT


def test_dead_original_is_not_contacted_once_the_mirror_is_cached(
    file_server: FileServer, tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    cached: list[bool] = []
    path: Path = hub_file(tmp_path, CONTENT)

    def download(**arguments: object) -> str:
        if arguments["local_files_only"] and not cached:
            raise LocalEntryNotFoundError("not cached")
        cached.append(True)
        return str(path)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", download)
    remote_file: RemoteFile = RemoteFile(
        filename="a.onnx",
        sources=(UrlSource(file_server.url("gone.onnx")), HuggingFaceSource(repository_id="o/r", filename="a.onnx")),
        sha256=DIGEST,
    )
    assert downloader.download(remote_file) == path
    assert downloader.download(remote_file) == path
    assert file_server.request_count("gone.onnx") == 1


def test_hugging_face_copy_failing_verification_is_downloaded_again(
    tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub: FakeHub = FakeHub(hub_file(tmp_path, b"corrupt"))
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a.onnx")
    with pytest.raises(DownloadError) as raised:
        downloader.download(RemoteFile(filename="a.onnx", sources=(source,), sha256=DIGEST))
    assert isinstance(raised.value.failures[0].error, IntegrityError)
    assert [call["force_download"] for call in hub.calls] == [False, False, True]


@pytest.mark.parametrize("error", [LocalEntryNotFoundError("not cached"), ValueError("bad id")])
def test_hugging_face_errors_fall_back_to_the_next_source(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def failing(**arguments: object) -> str:
        raise error

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", failing)
    file_server.files["a.onnx"] = ServedFile(CONTENT)
    sources = (HuggingFaceSource(repository_id="o/r", filename="a.onnx"), UrlSource(file_server.url("a.onnx")))
    path: Path = downloader.download(RemoteFile(filename="a.onnx", sources=sources, sha256=DIGEST))
    assert path.read_bytes() == CONTENT


def test_hugging_face_transport_errors_fall_back(
    file_server: FileServer, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    from huggingface_hub import errors

    transport_error: type[Exception] = getattr(errors, "HTTPError")

    def failing(**arguments: object) -> str:
        if arguments["local_files_only"]:
            raise LocalEntryNotFoundError("not cached")
        raise transport_error("proxy refused")

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", failing)
    file_server.files["a.onnx"] = ServedFile(CONTENT)
    sources = (HuggingFaceSource(repository_id="o/r", filename="a.onnx"), UrlSource(file_server.url("a.onnx")))
    assert downloader.download(RemoteFile(filename="a.onnx", sources=sources, sha256=DIGEST)).read_bytes() == CONTENT


def test_importing_package_does_not_import_hugging_face_hub() -> None:
    code: str = "import sys, file_downloader; print('huggingface_hub' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


def test_hugging_face_host_follows_the_settings(context: RetrievalContext) -> None:
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a")
    assert source.host(context) == "huggingface.co"
    mirrored: RetrievalContext = replace(context, hub_settings=HubSettings(endpoint="https://Hub.Example.com/"))
    assert source.host(mirrored) == "hub.example.com"


def test_hugging_face_download_uses_the_settings(
    tmp_path: Path, downloader: FileDownloader, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub: FakeHub = FakeHub(hub_file(tmp_path, CONTENT))
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", hub.download)
    settings: HubSettings = HubSettings(
        endpoint="https://hub.example.com", cache_directory=str(tmp_path / "hub")
    ).with_token(AccessToken.parse("hf_given"))
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a.onnx")
    replace(downloader, hub_settings=settings).download(RemoteFile(filename="a.onnx", sources=(source,), sha256=DIGEST))
    (call,) = hub.calls  # the offline pass finds the file in the Hub cache
    assert call["local_files_only"] is True
    assert call["token"] == "hf_given"
    assert call["endpoint"] == "https://hub.example.com"
    assert call["cache_dir"] == tmp_path / "hub"


def test_policy_checks_the_configured_hub_host(tmp_path: Path, downloader: FileDownloader) -> None:
    settings: HubSettings = HubSettings(credential=CredentialSource.ANONYMOUS, endpoint="https://hub.example.com")
    policy: DownloadPolicy = DownloadPolicy(allowed_hosts=frozenset({"huggingface.co"}))
    source: HuggingFaceSource = HuggingFaceSource(repository_id="o/r", filename="a.onnx")
    with pytest.raises(DownloadError, match="hub.example.com"):
        replace(downloader, hub_settings=settings, policy=policy, cache=CacheDirectory(tmp_path / "c")).download(
            RemoteFile(filename="a.onnx", sources=(source,), sha256=DIGEST)
        )
