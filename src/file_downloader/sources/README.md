# sources

## Overview

Implementations of `Source`: the places a file can be retrieved from.

## Components

| Component | Description |
| --------- | ----------- |
| [url.py](./url.py) | `UrlSource`: a file served at an HTTP or HTTPS URL, resumed after interruption. |
| [google_drive.py](./google_drive.py) | `GoogleDriveSource`: a file shared publicly on Google Drive. |
| [hugging_face.py](./hugging_face.py) | `HuggingFaceSource`: a file of a Hugging Face Hub repository, kept in the shared Hugging Face cache. |
