class IntegrityError(Exception):
    """
    A file was delivered but its size or sha256 digest differs from the one the remote file declares.

    The file is discarded and the downloader tries the next source, since a mirror may still hold the original.
    """
