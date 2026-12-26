from .source_failure import SourceFailure


class DownloadError(Exception):
    """
    Every source of a remote file failed.

    Attributes
    ----------
    filename : str
        Name of the file that could not be obtained.
    failures : tuple[SourceFailure, ...]
        Failure of each source, in the order they were tried.
    """

    def __init__(self, filename: str, failures: tuple[SourceFailure, ...]) -> None:
        """
        Describe the failure of every source.

        Parameters
        ----------
        filename : str
            Name of the file that could not be obtained.
        failures : tuple[SourceFailure, ...]
            Failure of each source, in the order they were tried.

        Raises
        ------
        ValueError
            If ``failures`` is empty.
        """
        if not failures:
            raise ValueError("a download error needs at least one source failure.")
        lines: list[str] = [f"{failure.source}: {failure.error}" for failure in failures]
        super().__init__(f"could not obtain {filename} from any source.\n  " + "\n  ".join(lines))
        self.filename: str = filename
        self.failures: tuple[SourceFailure, ...] = failures
