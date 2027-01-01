import http.server
import re
from typing import TYPE_CHECKING, cast

from served_file import ServedFile

if TYPE_CHECKING:
    from stateful_server import StatefulServer


class RequestHandler(http.server.BaseHTTPRequestHandler):
    """Serves files with ETag, If-Range and Range support, redirects, and interrupted bodies."""

    def log_message(self, format: str, *args: object) -> None:
        del format, args

    def do_GET(self) -> None:
        state = cast("StatefulServer", self.server).state
        path: str = self.path.split("?")[0]
        with state.lock:
            state.requests.append((path, dict(self.headers.items())))
        served: ServedFile | None = state.files.get(path.lstrip("/"))
        if served is None:
            self.send_error(404)
            return
        if served.redirect_to is not None:
            self.send_response(302)
            self.send_header("Location", served.redirect_to)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._send_content(served)

    def _send_content(self, served: ServedFile) -> None:
        if served.content_range is not None:
            self.send_response(206)
            self.send_header("Content-Range", served.content_range)
            self.send_header("Content-Length", str(len(served.content)))
            self.end_headers()
            self.wfile.write(served.content)
            return
        content: bytes = served.content
        match: re.Match[str] | None = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range") or "")
        if_range: str | None = self.headers.get("If-Range")
        is_range_honored: bool = (
            match is not None and served.is_range_supported and if_range in (served.etag, served.last_modified)
        )
        start: int = int(match.group(1)) if match is not None and is_range_honored else 0
        if is_range_honored and start >= len(content):
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{len(content)}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if is_range_honored:
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(content) - 1}/{len(content)}")
        else:
            self.send_response(200)
        body: bytes = content[start:]
        self.send_header("Content-Type", served.content_type)
        if served.is_chunking_broken:
            self.send_header("Transfer-Encoding", "chunked")
        elif served.is_length_sent:
            self.send_header("Content-Length", str(len(body)))
        else:
            self.close_connection = True
        if served.is_etag_sent:
            self.send_header("ETag", f"W/{served.etag}" if served.is_etag_weak else served.etag)
        if served.last_modified is not None:
            self.send_header("Last-Modified", served.last_modified)
        self.end_headers()
        if served.is_chunking_broken:
            self.wfile.write(b"no length\r\n" + body)
            return
        if served.fail_after_bytes is not None:
            self.wfile.write(body[: served.fail_after_bytes])
            self.wfile.flush()
            self.close_connection = True
            return
        self.wfile.write(body)
