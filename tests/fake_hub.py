from pathlib import Path


class FakeHub:
    """Records hf_hub_download calls and serves a file standing in for the Hugging Face cache."""

    def __init__(self, path: Path) -> None:
        self.path: Path = path
        self.calls: list[dict[str, object]] = []

    def download(self, **arguments: object) -> str:
        self.calls.append(arguments)
        return str(self.path)
