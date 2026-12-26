import re
from typing import ClassVar


class Sha256Digest:
    """
    Rules of a sha256 digest written as text: 64 lowercase hexadecimal digits.
    """

    PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"[0-9a-f]{64}")

    @classmethod
    def validate(cls, value: str) -> None:
        """
        Raise unless ``value`` is a sha256 digest.

        Parameters
        ----------
        value : str
            Text to check.

        Raises
        ------
        ValueError
            If ``value`` is not 64 lowercase hexadecimal digits.
        """
        if cls.PATTERN.fullmatch(value) is None:
            raise ValueError(f"a sha256 digest must be 64 lowercase hexadecimal digits. got {value!r}")
