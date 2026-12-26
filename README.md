# FileDownloader

## Overview

`file_downloader` obtains files that are published somewhere else, such as model weights or datasets, and keeps a
verified local copy. A `RemoteFile` lists the places the file can be found, the original first and mirrors after it,
and optionally its sha256 digest and size. `FileDownloader` first asks every source for a copy it has cached, without
network access, then tries the sources over the network in order and keeps the first file whose content matches. A
file found once is therefore found again offline, even after its original source has disappeared. A file published
only inside a zip or tar archive is taken out of it.

| Source | Where the file is | Cached in |
| ------ | ----------------- | --------- |
| `HuggingFaceSource` | A file of a Hugging Face Hub repository, at a branch, tag, or commit | The Hugging Face cache, shared with `transformers` |
| `UrlSource` | An HTTP(S) URL; plain HTTP is accepted only with a sha256 digest | This package's cache |
| `GoogleDriveSource` | A file shared publicly on Google Drive | This package's cache |

Safeguards:

- Files enter the cache only after their size and digest are verified, flushed to disk, and renamed atomically.
- Interrupted transfers resume only when `If-Range` confirms the server still has the same file.
- Redirects are followed only to HTTP(S) URLs and never from HTTPS down to plain HTTP. Proxies from `HTTPS_PROXY`,
  `HTTP_PROXY`, and `NO_PROXY` are used.
- An archive member is copied out byte by byte; links and other members cannot escape the cache.
- A `DownloadPolicy` can allow only certain hosts, limit the file size while transferring, and require a digest for
  every file.
- Concurrent processes downloading the same file transfer it once.
- Hugging Face Hub sources use the token, endpoint, and cache of a
  [HuggingFaceAccount](https://github.com/ry-yoshida-dev/HuggingFaceAccount) `HubSettings` held by the downloader, never
  settings `huggingface_hub` would read on its own, and the allowed hosts are checked against that endpoint. Its
  `is_offline` keeps every source offline, URLs and Google Drive included, so one switch stops all requests.

Module details are in [src/file_downloader/](src/file_downloader/README.md).

## Installation

```bash
uv add "file-downloader @ git+https://github.com/ry-yoshida-dev/FileDownloader"
```

## Usage

Declare a file with a mirror and download it:

```python
from file_downloader import FileDownloader, HuggingFaceSource, RemoteFile, UrlSource

weights = RemoteFile(
    filename="model.pth",
    sources=(
        UrlSource("https://example.com/releases/model.pth"),
        HuggingFaceSource(repository_id="owner/model-mirror", filename="model.pth"),
    ),
    sha256="9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
    size_bytes=102_400_000,
)
path = FileDownloader().download(weights)
```

Take one file out of an archive, restrict downloads, and show progress with
[ProgressBar](https://github.com/ry-yoshida-dev/ProgressBar):

```python
import functools

from hugging_face_account import HubSettings
from progress_bar import ProgressBarReporter

from file_downloader import ArchiveFormat, ArchiveMember, DownloadPolicy, FileDownloader, RemoteFile, UrlSource

graph = RemoteFile(
    filename="model.zip",
    sources=(UrlSource("https://example.com/model.zip"),),
    sha256="2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
    archive_member=ArchiveMember(path="model/end2end.onnx", archive_format=ArchiveFormat.ZIP),
)
downloader = FileDownloader(
    policy=DownloadPolicy(allowed_hosts=frozenset({"example.com"}), max_size_bytes=2_000_000_000),
    progress_factory=functools.partial(ProgressBarReporter, unit="B"),
)
onnx_path = downloader.download(graph)
offline_path = FileDownloader(hub_settings=HubSettings(is_offline=True)).download(graph)  # no source sends a request
```

Download from a private Hub repository with a token held in the program:

```python
from hugging_face_account import AccessToken

hub = HubSettings().with_token(AccessToken.parse(token_text))
private_path = FileDownloader(hub_settings=hub).download(private_file)
```

Build sources from configuration text:

```python
from file_downloader import SourceLocator

source = SourceLocator.parse("hf://owner/model/weights/model.safetensors@v1.0")
drive = SourceLocator.parse("https://drive.google.com/file/d/1AbCdEf/view?usp=sharing")
```

The cache is `$FILE_DOWNLOADER_CACHE`, else `$XDG_CACHE_HOME/file_downloader`, else `~/.cache/file_downloader`;
keep it on a local disk, since file locks are unreliable on network file systems.

Print the digest and size of a file to declare it:

```bash
file-downloader digest https://example.com/releases/model.pth
```
