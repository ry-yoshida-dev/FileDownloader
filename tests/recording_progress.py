from typing import ClassVar, Self


class RecordingProgress:
    """Progress recording (total, description, bytes received) of every finished transfer."""

    finished: ClassVar[list[tuple[int | None, str, int]]] = []

    def __init__(self, *, total: int | None, description: str) -> None:
        self.total: int | None = total
        self.description: str = description
        self.count: int = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exception: object) -> None:
        RecordingProgress.finished.append((self.total, self.description, self.count))

    def advance(self, amount: int) -> None:
        self.count += amount
