"""Fingerprints and identifiers: the same content gives the same one on every machine."""

import hashlib

import rfc8785

from factai.store import text_fingerprint

__all__ = [
    "bytes_fingerprint",
    "canonical_text",
    "derived_identifier",
    "fingerprint_of",
    "text_fingerprint",
]

_IDENTIFIER_DIGITS = 12


def bytes_fingerprint(content: bytes) -> str:
    """Return the fingerprint of the bytes of a file: their SHA-256, as they are."""
    return hashlib.sha256(content).hexdigest()


def canonical_text(value: object) -> str:
    """Return the one way an object is written: its JSON by RFC 8785.

    The object holds only strings, integers, booleans, None, lists and dictionaries.
    """
    return rfc8785.dumps(value).decode("utf-8")  # type: ignore[arg-type]


def fingerprint_of(value: object) -> str:
    """Return the fingerprint of an object, taken on the one way it is written."""
    return hashlib.sha256(rfc8785.dumps(value)).hexdigest()  # type: ignore[arg-type]


def derived_identifier(prefix: str, value: object) -> str:
    """Return the identifier of an object: a prefix and the start of its fingerprint."""
    return f"{prefix}{fingerprint_of(value)[:_IDENTIFIER_DIGITS]}"
