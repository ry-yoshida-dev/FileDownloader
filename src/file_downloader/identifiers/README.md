# identifiers

## Overview

Validation rules of the textual identifiers that declare remote files, shared by every class that accepts them.

## Components

| Component | Description |
| --------- | ----------- |
| [sha256_digest_validator.py](./sha256_digest_validator.py) | `Sha256DigestValidator`: checks for 64 lowercase hexadecimal digits. |
| [http_url_validator.py](./http_url_validator.py) | `HttpUrlValidator`: checks for an absolute HTTP(S) URL in ASCII. |
