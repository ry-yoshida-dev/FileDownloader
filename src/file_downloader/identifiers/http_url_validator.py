import urllib.parse
from typing import ClassVar


class HttpUrlValidator:
    """
    Checks that a text is an absolute HTTP or HTTPS URL written in ASCII, as accepted for downloads.
    """

    SCHEMES: ClassVar[frozenset[str]] = frozenset({"http", "https"})

    @classmethod
    def is_valid(cls, value: str) -> bool:
        """
        Tell whether ``value`` is an absolute HTTP(S) URL in ASCII.

        Parameters
        ----------
        value : str
            Text to check.

        Returns
        -------
        bool
            ``True`` for URLs such as ``https://example.com/a``; non-ASCII URLs must be percent-encoded first.
        """
        if not value.isascii():
            return False
        parts: urllib.parse.SplitResult = urllib.parse.urlsplit(value)
        return parts.scheme in cls.SCHEMES and bool(parts.hostname)

    @classmethod
    def validate(cls, value: str) -> None:
        """
        Raise unless ``value`` is an absolute HTTP(S) URL in ASCII.

        Parameters
        ----------
        value : str
            Text to check.

        Raises
        ------
        ValueError
            If ``value`` is not an absolute HTTP(S) URL in ASCII.
        """
        if not cls.is_valid(value):
            raise ValueError(f"expected an absolute HTTP or HTTPS URL in ASCII. got {value!r}")
