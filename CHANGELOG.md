# Changelog

All notable changes are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/); before 1.0.0, a minor version may break
the API.

## [Unreleased]

## [0.4.0] - 2026-12-28

### Fixed

- `progress_factory` received the name of the partial transfer, a 64-digit hash, as `description` for URL and Google
  Drive sources. It now receives `RemoteFile.filename`.
- Type checkers rejected `functools.partial(ProgressBarReporter, unit="B")` as a `TransferProgressFactory`, because the
  parameters of the two `advance` methods have different names. `TransferProgress.advance` now takes its argument by
  position only.

### Changed

- **Breaking:** `RetrievalContext` has a required `filename`, and `HttpDownloader.download` takes a `filename` after
  `destination`. Only code that builds a context or calls the transfer itself, such as an own `Source`, has to pass it.

## [0.3.0] - 2026-12-28

### Changed

- **Breaking:** classes named after an action or a value are named after what they do. The old names are gone:

| Before | After |
| ------ | ----- |
| `HttpTransfer` | `HttpDownloader` |
| `FileDownloader.http_transfer`, `RetrievalContext.http_transfer` | `FileDownloader.http_downloader`, `RetrievalContext.http_downloader` |
| `SourceLocator` | `SourceParser` |
| `HttpUrl` | `HttpUrlValidator` |
| `Sha256Digest` | `Sha256DigestValidator` |

## [0.2.0] - 2026-12-26

### Fixed

- `HubSettings(is_offline=True)` kept only Hugging Face sources offline: URL and Google Drive sources still sent
  requests whenever their file was not cached. The offline mode of the Hub settings now keeps every source offline.

### Changed

- **Breaking:** the downloader has one offline switch, `hub_settings.is_offline`, read by every source. A
  configuration builds it with the Hub settings, and `HubSettings.with_offline` toggles it in code.
- **Breaking:** requires hugging-face-account 0.2.0, whose `HubSettings` is built from configuration sections and
  takes a token held by the program with `with_token`.

### Removed

- **Breaking:** `FileDownloader.is_offline`; `FileDownloader(is_offline=True)` becomes
  `FileDownloader(hub_settings=HubSettings(is_offline=True))`.
- **Breaking:** `SourceLocator.KINDS`; `RepositoryType.from_api_collection` reads the `datasets/` and `spaces/`
  prefixes of `hf://` URIs, and `HuggingFaceSource.description` writes them from `RepositoryType.api_collection`.
