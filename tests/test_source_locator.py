import pytest
from hugging_face_account import RepositoryType

from file_downloader import (
    GoogleDriveSource,
    HuggingFaceSource,
    Source,
    SourceLocator,
    UrlSource,
)


@pytest.mark.parametrize(
    "source",
    [
        HuggingFaceSource(repository_id="o/r", filename="w/a.onnx", revision="v1"),
        HuggingFaceSource(repository_id="o/r", filename="a", repository_type=RepositoryType.DATASET),
        HuggingFaceSource(repository_id="o/r", filename="a", repository_type=RepositoryType.SPACE),
        GoogleDriveSource("1AbC_d-E"),
        UrlSource("https://example.com/releases/a.pth?download=1"),
    ],
)
def test_description_round_trips(source: Source) -> None:
    assert SourceLocator.parse(source.description) == source


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hf://o/r/a.onnx", HuggingFaceSource(repository_id="o/r", filename="a.onnx")),
        ("https://drive.google.com/file/d/XyZ_1/view?usp=sharing", GoogleDriveSource("XyZ_1")),
        ("https://drive.google.com/open?id=XyZ_1", GoogleDriveSource("XyZ_1")),
        ("https://drive.usercontent.google.com/download?id=XyZ_1&export=download", GoogleDriveSource("XyZ_1")),
        ("https://drive.google.com/drive/folders/abc", UrlSource("https://drive.google.com/drive/folders/abc")),
    ],
)
def test_parses_common_forms(text: str, expected: Source) -> None:
    assert SourceLocator.parse(text) == expected


@pytest.mark.parametrize("text", ["", "owner/repo/file", "hf://o/r", "hf://a--b/r/f", "ftp://example.com/a"])
def test_rejects_unknown_forms(text: str) -> None:
    with pytest.raises(ValueError):
        SourceLocator.parse(text)
