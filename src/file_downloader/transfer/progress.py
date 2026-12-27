from typing import Protocol


class TransferProgress(Protocol):
    """
    Receives the bytes of one transfer as they arrive.

    ``progress_bar.ProgressBarReporter`` satisfies it, as does any object with an ``advance`` method,
    whatever the name of its parameter.
    """

    def advance(self, amount: int, /) -> None:
        """
        Record that more bytes arrived.

        Parameters
        ----------
        amount : int
            Number of bytes received since the last call.
        """
        ...
