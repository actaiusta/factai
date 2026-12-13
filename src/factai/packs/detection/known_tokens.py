"""Tokens whose form says who issued them."""

from collections.abc import Iterator

from .expressions import Span, expression

_FORMATS = tuple(
    expression(pattern)
    for pattern in (
        r"AKIA[0-9A-Z]{16}",  # AWS access key identifier
        r"\bgh[pousr]_[A-Za-z0-9]{36,255}\b",  # GitHub
        r"\bxox[abprs]-[A-Za-z0-9-]{10,}",  # Slack
        r"\bAIza[0-9A-Za-z_-]{35}",  # Google API key
        r"\bsk_live_[0-9A-Za-z]{16,}",  # Stripe live secret key
        r"\bsk-ant-[A-Za-z0-9_-]{20,}",  # Anthropic
        r"\bsk-[A-Za-z0-9_-]{20,}",  # OpenAI, and other keys with the same prefix
        r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}",  # JWT
        r"\bgl(?:pat|ptt|rt|dt|cbt|ft|imt|soat|ffct)-[0-9A-Za-z_-]{20,}",  # GitLab
        r"\bhf_[A-Za-z]{34}",  # Hugging Face
        r"\bdapi[0-9a-f]{32}",  # Databricks
        r"\bdo[opr]_v1_[0-9a-f]{64}",  # DigitalOcean
        r"\bshp(?:at|ca|pa|ss)_[0-9A-Fa-f]{32}",  # Shopify
        r"\bSG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}",  # SendGrid
        r"\bSK[0-9a-fA-F]{32}\b",  # Twilio
        r"AGE-SECRET-KEY-1[QPZRY9X8GF2TVDW0S3JN54KHCE6MUA7L]{58}",  # age
    )
)


def find(text: str) -> Iterator[Span]:
    for token in _FORMATS:
        yield from (found.span() for found in token.finditer(text))
