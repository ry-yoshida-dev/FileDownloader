import http.server

from file_server import FileServer
from request_handler import RequestHandler


class StatefulServer(http.server.ThreadingHTTPServer):
    """HTTP server on a free local port whose handler reads and records a shared `FileServer`."""

    def __init__(self, state: FileServer) -> None:
        super().__init__(("127.0.0.1", 0), RequestHandler)
        self.state: FileServer = state
