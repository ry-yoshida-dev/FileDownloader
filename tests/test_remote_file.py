import pytest

from file_downloader import ArchiveFormat, ArchiveMember, HuggingFaceSource, RemoteFile, UrlSource

DIGEST: str = "0" * 64


@pytest.mark.parametrize("filename", ["", ".", "..", "a/b.bin", "a\\b.bin"])
def test_rejects_names_with_folders(filename: str) -> None:
    with pytest.raises(ValueError, match="filename"):
        RemoteFile(filename=filename, sources=(UrlSource("https://example.com/a"),))


def test_requires_a_source() -> None:
    with pytest.raises(ValueError, match="at least one source"):
        RemoteFile(filename="a.bin", sources=())


@pytest.mark.parametrize("digest", ["0" * 63, "G" * 64, "A" * 64])
def test_rejects_malformed_digests(digest: str) -> None:
    with pytest.raises(ValueError, match="sha256"):
        RemoteFile(filename="a.bin", sources=(UrlSource("https://example.com/a"),), sha256=digest)


def test_size_may_be_zero_but_not_negative() -> None:
    RemoteFile(filename="a.bin", sources=(UrlSource("https://example.com/a"),), size_bytes=0)
    with pytest.raises(ValueError, match="size_bytes"):
        RemoteFile(filename="a.bin", sources=(UrlSource("https://example.com/a"),), size_bytes=-1)


def test_plain_http_needs_a_digest() -> None:
    with pytest.raises(ValueError, match="unauthenticated"):
        RemoteFile(filename="a.bin", sources=(UrlSource("http://example.com/a"),))
    RemoteFile(filename="a.bin", sources=(UrlSource("http://example.com/a"),), sha256=DIGEST)


def test_result_name_is_the_member_name() -> None:
    member: ArchiveMember = ArchiveMember(path="model/net.onnx", archive_format=ArchiveFormat.ZIP)
    remote_file: RemoteFile = RemoteFile(
        filename="model.zip",
        sources=(HuggingFaceSource(repository_id="a/b", filename="model.zip"),),
        archive_member=member,
    )
    assert remote_file.result_name == "net.onnx"


@pytest.mark.parametrize("path", ["", "/abs/a.onnx", "../a.onnx", "a/../../b", "dir/"])
def test_archive_member_path_must_be_relative_file(path: str) -> None:
    with pytest.raises(ValueError, match="relative file path"):
        ArchiveMember(path=path, archive_format=ArchiveFormat.TAR)
