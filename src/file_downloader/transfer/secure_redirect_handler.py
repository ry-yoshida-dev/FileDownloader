import http.client
import urllib.error
import urllib.parse
import urllib.request
from typing import IO, ClassVar


class SecureRedirectHandler(urllib.request.HTTPRedirectHandler):
    """
    Follows redirects only to HTTP(S) URLs, and never from HTTPS down to plain HTTP.

    A file requested over HTTPS may be accepted without a digest because the transport authenticates the server; a
    redirect to plain HTTP would silently remove that protection.
    """

    SCHEMES: ClassVar[frozenset[str]] = frozenset({"http", "https"})

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        """
        Build the request of a redirect, refusing unsafe targets.

        Parameters
        ----------
        req : urllib.request.Request
            Request that was redirected.
        fp : IO[bytes]
            Body of the redirect response.
        code : int
            Redirect status code.
        msg : str
            Reason phrase.
        headers : http.client.HTTPMessage
            Headers of the redirect response.
        newurl : str
            Target of the redirect.

        Returns
        -------
        urllib.request.Request | None
            Request to the target, as the standard handler builds it.

        Raises
        ------
        urllib.error.URLError
            If the target is not HTTP(S), or the redirect leads from HTTPS to plain HTTP.
        """
        target_scheme: str = urllib.parse.urlsplit(newurl).scheme
        if target_scheme not in self.SCHEMES:
            raise urllib.error.URLError(f"refused redirect from {req.full_url} to non-HTTP URL {newurl}")
        if urllib.parse.urlsplit(req.full_url).scheme == "https" and target_scheme != "https":
            raise urllib.error.URLError(f"refused redirect from HTTPS {req.full_url} down to plain HTTP {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)
