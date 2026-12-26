import threading
from collections.abc import Iterator
from dataclasses import dataclass, field

from served_file import ServedFile


@dataclass
class FileServer:
    """State of the test server: its files and every request it received as (path, headers)."""

    files: dict[str, ServedFile] = field(default_factory=dict[str, ServedFile])
    requests: list[tuple[str, dict[str, str]]] = field(default_factory=list[tuple[str, dict[str, str]]])
    base_url: str = ""
    lock: threading.Lock = field(default_factory=threading.Lock)

    def url(self, path: str) -> str:
        return f"{self.base_url}/{path}"

    def request_count(self, path: str) -> int:
        with self.lock:
            return sum(1 for requested, _ in self.requests if requested == f"/{path}")

    def last_headers(self, path: str) -> dict[str, str]:
        with self.lock:
            return [headers for requested, headers in self.requests if requested == f"/{path}"][-1]


def running_file_server() -> Iterator[FileServer]:
    from stateful_server import StatefulServer

    state: FileServer = FileServer()
    server: StatefulServer = StatefulServer(state)
    state.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    thread: threading.Thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
