from contextlib import AbstractContextManager
from typing import Protocol

from .progress import TransferProgress


class TransferProgressFactory(Protocol):
    """
    Opens a `TransferProgress` for one transfer, closed when the transfer ends.

    ``functools.partial(progress_bar.ProgressBarReporter, unit="B")`` satisfies it.
    """

    def __call__(self, *, total: int | None, description: str) -> AbstractContextManager[TransferProgress]:
        """
        Open the progress of a transfer.

        Parameters
        ----------
        total : int | None
            Size of the file in bytes, or ``None`` when the server does not tell it.
        description : str
            Name of the file being transferred.

        Returns
        -------
        AbstractContextManager[TransferProgress]
            Progress entered before the first byte and exited after the last.
        """
        ...
