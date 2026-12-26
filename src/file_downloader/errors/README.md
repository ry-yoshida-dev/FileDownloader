# errors

## Overview

Errors raised while obtaining a remote file, from the failure of one source to the failure of all of them.

## Components

| Component | Description |
| --------- | ----------- |
| [source_unavailable.py](./source_unavailable.py) | `SourceUnavailableError`: a source could not deliver its file, including offline cache misses. |
| [integrity.py](./integrity.py) | `IntegrityError`: a delivered file has the wrong size or sha256 digest. |
| [policy_violation.py](./policy_violation.py) | `PolicyViolationError`: a host not allowed, a missing digest, or a file over the size limit. |
| [source_failure.py](./source_failure.py) | `SourceFailure`: the source that failed and its error. |
| [download.py](./download.py) | `DownloadError`: every source failed, with each failure. |
