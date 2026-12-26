# Changelog

All notable changes are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/); before 1.0.0, a minor version may break
the API.

## [0.2.0] - Unreleased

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
