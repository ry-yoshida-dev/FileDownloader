import hashlib
from pathlib import Path

from .errors import IntegrityError


class FileVerifier:
    """
    Checks a file against the size and sha256 digest a remote file declares.
    """

    @staticmethod
    def sha256(path: Path) -> str:
        """
        Hash a file in blocks.

        Parameters
        ----------
        path : Path
            File to hash.

        Returns
        -------
        str
            Lowercase hexadecimal sha256 digest.
        """
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest()

    @staticmethod
    def verify(path: Path, size_bytes: int | None, sha256: str | None) -> None:
        """
        Raise unless the file has the declared size and digest; declarations left out are not checked.

        Parameters
        ----------
        path : Path
            File to check.
        size_bytes : int | None
            Declared size in bytes.
        sha256 : str | None
            Declared lowercase hexadecimal sha256 digest.

        Raises
        ------
        IntegrityError
            If the size or the digest differs.
        """
        actual_size: int = path.stat().st_size
        if size_bytes is not None and actual_size != size_bytes:
            raise IntegrityError(f"{path.name} has {actual_size} bytes instead of {size_bytes}.")
        if sha256 is None:
            return
        actual_digest: str = FileVerifier.sha256(path)
        if actual_digest != sha256:
            raise IntegrityError(f"{path.name} has sha256 {actual_digest} instead of {sha256}.")
