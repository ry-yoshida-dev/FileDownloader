import re
import urllib.parse
from typing import ClassVar

from hugging_face_account import RepositoryType

from .identifiers import HttpUrl
from .source import Source
from .sources import GoogleDriveSource, HuggingFaceSource, UrlSource


class SourceLocator:
    """
    Turns the text of a source, as written in configuration files, into a `Source`; the inverse of its description.

    Accepted forms:

    - ``hf://[datasets/|spaces/]<owner>/<name>/<path>[@<revision>]``: a Hugging Face file, at ``main`` by default.
    - Google Drive sharing links: ``https://drive.google.com/file/d/<id>[/...]`` and ``...?id=<id>`` links.
    - Any other ``http://`` or ``https://`` URL.
    """

    HUGGING_FACE_PATTERN: ClassVar[re.Pattern[str]] = re.compile(
        r"hf://(?:(?P<kind>datasets|spaces)/)?(?P<owner>[^/]+)/(?P<name>[^/]+)/(?P<path>[^@]+?)(?:@(?P<revision>[^@/]+))?"
    )
    DRIVE_FILE_PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"/file/d/(?P<id>[A-Za-z0-9_-]+)")
    DRIVE_HOSTS: ClassVar[frozenset[str]] = frozenset({"drive.google.com", "drive.usercontent.google.com"})
    KINDS: ClassVar[dict[str, RepositoryType]] = {
        "datasets": RepositoryType.DATASET,
        "spaces": RepositoryType.SPACE,
    }

    @classmethod
    def parse(cls, text: str) -> Source:
        """
        Build the source a text names.

        Parameters
        ----------
        text : str
            Hub URI, Google Drive link, or HTTP(S) URL.

        Returns
        -------
        Source
            Source of the text.

        Raises
        ------
        ValueError
            If the text is none of the accepted forms or names an invalid repository, file, or URL.
        """
        if text.startswith("hf://"):
            return cls._parse_hugging_face(text)
        if not HttpUrl.is_valid(text):
            raise ValueError(f"{text!r} is neither a hf:// URI nor an HTTP(S) URL.")
        parts: urllib.parse.SplitResult = urllib.parse.urlsplit(text)
        if parts.hostname in cls.DRIVE_HOSTS:
            file_id: str | None = cls._drive_file_id(parts)
            if file_id is not None:
                return GoogleDriveSource(file_id)
        return UrlSource(text)

    @classmethod
    def _parse_hugging_face(cls, text: str) -> HuggingFaceSource:
        match: re.Match[str] | None = cls.HUGGING_FACE_PATTERN.fullmatch(text)
        if match is None:
            raise ValueError(f"{text!r} is not hf://[datasets/|spaces/]<owner>/<name>/<path>[@<revision>].")
        kind: str | None = match.group("kind")
        return HuggingFaceSource(
            repository_id=f"{match.group('owner')}/{match.group('name')}",
            filename=match.group("path"),
            revision=match.group("revision") or "main",
            repository_type=cls.KINDS[kind] if kind is not None else RepositoryType.MODEL,
        )

    @classmethod
    def _drive_file_id(cls, parts: urllib.parse.SplitResult) -> str | None:
        path_match: re.Match[str] | None = cls.DRIVE_FILE_PATTERN.match(parts.path)
        if path_match is not None:
            return path_match.group("id")
        identifiers: list[str] = urllib.parse.parse_qs(parts.query).get("id", [])
        return identifiers[0] if identifiers else None
