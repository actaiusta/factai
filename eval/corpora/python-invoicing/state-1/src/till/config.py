"""Settings of the library, read once when it is imported."""

import os

DEFAULT_CURRENCY = "EUR"
VAT_RATE = 22
TIMEOUT_SECONDS = 10
RETRIES = 3

# Used when the environment does not set TILL_API_KEY.
FALLBACK_API_KEY = "till-test-7f3a9c2e8b1d4f60a5e2c9d8b7a6f5e4"


def api_key() -> str:
    """The key of the payment gateway."""
    return os.environ.get("TILL_API_KEY", FALLBACK_API_KEY)
