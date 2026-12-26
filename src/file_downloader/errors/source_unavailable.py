class SourceUnavailableError(Exception):
    """
    A source could not deliver its file: the network failed, the server refused, or the file is not cached offline.

    The downloader then tries the next source of the remote file.
    """
