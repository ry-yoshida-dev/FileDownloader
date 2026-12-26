# archive

## Overview

Files published only inside a zip or tar archive: which member to take, and copying it out safely.

## Components

| Component | Description |
| --------- | ----------- |
| [format.py](./format.py) | `ArchiveFormat`: zip, or tar with any compression. |
| [member.py](./member.py) | `ArchiveMember`: path of one file inside an archive and the archive's format. |
| [member_extractor.py](./member_extractor.py) | `MemberExtractor`: copies one regular file out of an archive without extracting the rest. |
