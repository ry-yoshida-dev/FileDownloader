# transfer

## Overview

Moving bytes over HTTP(S) into a file, and reporting how far a transfer has come.

## Components

| Component | Description |
| --------- | ----------- |
| [http.py](./http.py) | `HttpDownloader`: streams a response body into a file, resuming a partial file of the same body by a conditional range request. |
| [secure_redirect_handler.py](./secure_redirect_handler.py) | `SecureRedirectHandler`: follows redirects only to HTTP(S), never from HTTPS down to HTTP. |
| [progress.py](./progress.py) | `TransferProgress`: protocol receiving the bytes of a transfer as they arrive. |
| [progress_factory.py](./progress_factory.py) | `TransferProgressFactory`: protocol opening the progress of one transfer. |
| [silent_progress.py](./silent_progress.py) | `SilentProgress`: progress that shows nothing, the default. |
