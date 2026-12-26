from types import TracebackType
from typing import Self


class SilentProgress:
    """
    Progress that shows nothing; the class itself is a `TransferProgressFactory`.
    """

    def __init__(self, *, total: int | None, description: str) -> None:
        """
        Ignore the transfer described.

        Parameters
        ----------
        total : int | None
            Size of the file in bytes, unused.
        description : str
            Name of the file, unused.
        """
        del total, description

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None

    def advance(self, amount: int) -> None:
        """
        Ignore received bytes.

        Parameters
        ----------
        amount : int
            Number of bytes received, unused.
        """
        del amount
