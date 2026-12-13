"""Texts of the archive, each kept once under the fingerprint of its content."""

import hashlib
import os
import re

import zstandard

from . import files
from .errors import StoredTextDamaged, TextDamage
from .folders import OwnedFolder

_COMPRESSION_LEVEL = 3
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")
_FOLDER_DIGITS = 2


def text_fingerprint(text: str) -> str:
    """Return the fingerprint of a text: the SHA-256 of its UTF-8 bytes, as they are."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StoredTexts:
    """The texts of an archive: written once each, read back only if unchanged."""

    def __init__(self, folder: OwnedFolder) -> None:
        self._folder = folder
        self._compressor = zstandard.ZstdCompressor(level=_COMPRESSION_LEVEL)
        self._decompressor = zstandard.ZstdDecompressor()

    def add(self, text: str) -> str:
        """Keep a text and return its fingerprint; a text already kept is not rewritten."""
        content = text.encode("utf-8")
        fingerprint = hashlib.sha256(content).hexdigest()
        folder_name, file_name = _split(fingerprint)
        with self._folder.subfolder(folder_name) as folder:
            if not files.exists(folder.descriptor, file_name):
                compressed = self._compressor.compress(content)
                files.write(folder.descriptor, file_name, compressed)
        return fingerprint

    def size(self, fingerprint: str) -> int:
        """Return how many bytes the text takes on disk; 0 when it is not kept."""
        folder_name, file_name = _split(_checked(fingerprint))
        try:
            with self._folder.subfolder(folder_name, create=False) as folder:
                return os.stat(
                    file_name, dir_fd=folder.descriptor, follow_symlinks=False
                ).st_size
        except FileNotFoundError:
            return 0

    def remove(self, fingerprint: str) -> None:
        """Remove a text; one that is not kept is left as it is."""
        folder_name, file_name = _split(_checked(fingerprint))
        try:
            with self._folder.subfolder(folder_name, create=False) as folder:
                os.unlink(file_name, dir_fd=folder.descriptor)
        except FileNotFoundError:
            return

    def read(self, fingerprint: str) -> str:
        """Return the text kept under a fingerprint.

        Raises StoredTextDamaged when the text is missing, cannot be read or is not
        the text that has this fingerprint.
        """
        folder_name, file_name = _split(_checked(fingerprint))
        try:
            with self._folder.subfolder(folder_name, create=False) as folder:
                compressed = files.read(folder.descriptor, file_name)
        except FileNotFoundError:
            raise StoredTextDamaged(fingerprint, TextDamage.MISSING) from None
        try:
            content = self._decompressor.decompress(compressed)
            text = content.decode("utf-8")
        except (zstandard.ZstdError, UnicodeDecodeError):
            # The decoding error holds the bytes it could not decode: it is not chained.
            raise StoredTextDamaged(fingerprint, TextDamage.UNREADABLE) from None
        if hashlib.sha256(content).hexdigest() != fingerprint:
            raise StoredTextDamaged(fingerprint, TextDamage.ALTERED)
        return text


def _checked(fingerprint: str) -> str:
    # A fingerprint read from the archive names a file: never a path out of the folder.
    if not _FINGERPRINT.fullmatch(fingerprint):
        raise ValueError("not a fingerprint")
    return fingerprint


def _split(fingerprint: str) -> tuple[str, str]:
    return fingerprint[:_FOLDER_DIGITS], fingerprint[_FOLDER_DIGITS:]
