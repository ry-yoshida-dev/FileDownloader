# file_downloader

## Overview

Declaring remote files, retrieving them from their sources within a policy, verifying them, and keeping them in a
cache.

## Components

| Component | Description |
| --------- | ----------- |
| [downloader.py](./downloader.py) | `FileDownloader`: finds cached copies offline first, then downloads from the sources in order, verifies, and caches atomically under a lock. |
| [remote_file.py](./remote_file.py) | `RemoteFile`: file name, sources, sha256 digest, size, and archive member of a file to download. |
| [download_policy.py](./download_policy.py) | `DownloadPolicy`: allowed hosts, size limit, and required digests. |
| [source.py](./source.py) | `Source`: a place a file can be retrieved from. |
| [sources/](./sources/README.md) | Hugging Face, URL, and Google Drive sources. |
| [source_locator.py](./source_locator.py) | `SourceLocator`: builds a source from a `hf://` URI, Google Drive link, or URL. |
| [retrieval_context.py](./retrieval_context.py) | `RetrievalContext`: file name, offline mode, cache refresh, size limit, progress, and HTTP transfer given to sources. |
| [retrieved_file.py](./retrieved_file.py) | `RetrievedFile`: a delivered file before verification, staged or in a source's own cache. |
| [file_verifier.py](./file_verifier.py) | `FileVerifier`: checks size and sha256 digest. |
| [cache_directory.py](./cache_directory.py) | `CacheDirectory`: cache location, layout of entries, verification markers, locks, and removal. |
| [identifiers/](./identifiers/README.md) | Validation of sha256 digests and HTTP(S) URLs. |
| [archive/](./archive/README.md) | Archive members and their safe extraction. |
| [transfer/](./transfer/README.md) | Resumable, conditional HTTP(S) transfer, safe redirects, and progress protocols. |
| [errors/](./errors/README.md) | Errors of one source and of a whole download. |
| [cli/](./cli/README.md) | `file-downloader digest` command. |
