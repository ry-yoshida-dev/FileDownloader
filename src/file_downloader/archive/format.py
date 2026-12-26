from enum import Enum


class ArchiveFormat(Enum):
    """
    Container format of a downloaded archive.

    ``TAR`` covers uncompressed tar files and those compressed with gzip, bzip2, or xz, detected from their content,
    and zstd from Python 3.14 on.
    """

    ZIP = "zip"
    TAR = "tar"
