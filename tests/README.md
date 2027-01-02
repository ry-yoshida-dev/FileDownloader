# tests

## Overview

Unit tests run against a local HTTP server and a fake Hugging Face download function, without network access.

## Components

| Component | Description |
| --------- | ----------- |
| [conftest.py](./conftest.py) | Fixtures of the local file server and a downloader with a temporary cache. |
| [file_server.py](./file_server.py) | `FileServer`: files and recorded requests of the test server, which runs while a fixture lasts. |
| [stateful_server.py](./stateful_server.py) | `StatefulServer`: HTTP server on a free port sharing a `FileServer`. |
| [request_handler.py](./request_handler.py) | `RequestHandler`: serves files with ETag, If-Range, Range, redirects, and interruptions, and ranges other than the ones asked for. |
| [served_file.py](./served_file.py) | `ServedFile`: content of a test file and how the server misbehaves serving it. |
| [fake_hub.py](./fake_hub.py) | `FakeHub`: records calls standing in for `hf_hub_download`. |
| [trusted_url_source.py](./trusted_url_source.py) | `TrustedUrlSource`: URL source claiming HTTPS, for files without digests. |
| [recording_progress.py](./recording_progress.py) | `RecordingProgress`: records each finished transfer. |
| [test_downloader.py](./test_downloader.py) | Caching, offline use, mirror fallback, integrity, conditional resumption, retries, concurrency, removal, redirects. |
| [test_http_downloader.py](./test_http_downloader.py) | Single transfers: resumption, answers that do not fit the request, size limits, and broken connections. |
| [test_cache_directory.py](./test_cache_directory.py) | Default folder, paths of files, members and partial files, and removal. |
| [test_policy.py](./test_policy.py) | Required digests, allowed hosts, and size limits before and during transfers. |
| [test_sources.py](./test_sources.py) | Source validation, safe redirects, Google Drive pages and forms, and the Hugging Face cache, retries, and errors. |
| [test_source_parser.py](./test_source_parser.py) | Parsing sources from text and round trips of their descriptions. |
| [test_archive.py](./test_archive.py) | Extracting members, compressions, `./` paths, links, folders, corrupt archives, and dropping archives. |
| [test_remote_file.py](./test_remote_file.py) | `RemoteFile` and `ArchiveMember` validation. |
| [test_cli.py](./test_cli.py) | `digest` of files and URLs, failures, and argument validation. |
