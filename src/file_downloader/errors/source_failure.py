from dataclasses import dataclass

from .integrity import IntegrityError
from .policy_violation import PolicyViolationError
from .source_unavailable import SourceUnavailableError


@dataclass(frozen=True, kw_only=True)
class SourceFailure:
    """
    Why one source of a remote file failed.

    Attributes
    ----------
    source : str
        Description of the source, such as its URL.
    error : SourceUnavailableError | IntegrityError | PolicyViolationError
        What went wrong.
    """

    source: str
    error: SourceUnavailableError | IntegrityError | PolicyViolationError
