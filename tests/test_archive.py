import hashlib
import io
import random
import tarfile
import zipfile
from pathlib import Path

import pytest
from file_server import FileServer
from served_file import ServedFile

from file_downloader import ArchiveFormat, ArchiveMember, CacheDirectory, FileDownloader, RemoteFile, UrlSource


def zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer: io.BytesIO = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def tar_bytes(members: dict[str, bytes], symlink: str | None = None) -> bytes:
    buffer: io.BytesIO = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, content in members.items():
            info: tarfile.TarInfo = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
        if symlink is not None:
            link: tarfile.TarInfo = tarfile.TarInfo(symlink)
            link.type = tarfile.SYMTYPE
            link.linkname = "/etc/passwd"
            archive.addfile(link)
    return buffer.getvalue()


def archived(server: FileServer, content: bytes, member: str, archive_format: ArchiveFormat) -> RemoteFile:
    server.files["model.archive"] = ServedFile(content)
    return RemoteFile(
        filename="model.archive",
        sources=(UrlSource(server.url("model.archive")),),
        sha256=hashlib.sha256(content).hexdigest(),
        archive_member=ArchiveMember(path=member, archive_format=archive_format),
    )


@pytest.mark.parametrize(
    ("archive_format", "content"),
    [
        (ArchiveFormat.ZIP, zip_bytes({"model/net.onnx": b"onnx graph", "readme.txt": b"x"})),
        (ArchiveFormat.TAR, tar_bytes({"model/net.onnx": b"onnx graph", "readme.txt": b"x"})),
    ],
)
def test_extracts_only_the_member(
    file_server: FileServer, downloader: FileDownloader, archive_format: ArchiveFormat, content: bytes
) -> None:
    remote_file: RemoteFile = archived(file_server, content, "model/net.onnx", archive_format)
    path: Path = downloader.download(remote_file)
    assert path.name == "net.onnx"
    assert path.read_bytes() == b"onnx graph"
    assert not (path.parent / "readme.txt").exists()
    assert downloader.download(remote_file) == path
    assert file_server.request_count("model.archive") == 1


@pytest.mark.parametrize(
    ("archive_format", "content"),
    [(ArchiveFormat.ZIP, zip_bytes({"a.onnx": b"x"})), (ArchiveFormat.TAR, tar_bytes({"a.onnx": b"x"}))],
)
def test_missing_member_is_reported(
    file_server: FileServer, downloader: FileDownloader, archive_format: ArchiveFormat, content: bytes
) -> None:
    with pytest.raises(FileNotFoundError, match="no member"):
        downloader.download(archived(file_server, content, "b.onnx", archive_format))


def test_symbolic_link_member_is_refused(file_server: FileServer, downloader: FileDownloader) -> None:
    content: bytes = tar_bytes({}, symlink="net.onnx")
    with pytest.raises(FileNotFoundError, match="not a regular file"):
        downloader.download(archived(file_server, content, "net.onnx", ArchiveFormat.TAR))


def test_wrong_or_corrupt_archive_is_reported(file_server: FileServer, downloader: FileDownloader) -> None:
    with pytest.raises(ValueError, match="as a zip archive"):
        downloader.download(archived(file_server, tar_bytes({"a": b"x"}), "a", ArchiveFormat.ZIP))
    truncated: bytes = tar_bytes({"a": random.randbytes(100_000)})[:20_000]
    remote_file: RemoteFile = archived(file_server, truncated, "a", ArchiveFormat.TAR)
    with pytest.raises(ValueError, match="as a tar archive"):
        downloader.download(remote_file)
    assert not list(downloader.cache.member_path(remote_file).parent.glob("*.partial"))


def test_member_stored_with_dot_prefix_is_found(file_server: FileServer, downloader: FileDownloader) -> None:
    remote_file: RemoteFile = archived(
        file_server, tar_bytes({"./model/a.onnx": b"graph"}), "model/a.onnx", ArchiveFormat.TAR
    )
    assert downloader.download(remote_file).read_bytes() == b"graph"


def test_archive_can_be_dropped_after_extraction(file_server: FileServer, tmp_path: Path) -> None:
    downloader: FileDownloader = FileDownloader(cache=CacheDirectory(tmp_path), is_archive_kept=False)
    remote_file: RemoteFile = archived(file_server, zip_bytes({"a.onnx": b"graph"}), "a.onnx", ArchiveFormat.ZIP)
    assert downloader.download(remote_file).read_bytes() == b"graph"
    assert not downloader.cache.file_path(remote_file).exists()
    assert downloader.download_without_extraction(remote_file).read_bytes().startswith(b"PK")
