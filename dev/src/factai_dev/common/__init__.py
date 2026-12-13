"""What the commands of factai-dev share: the archive to read, the JSON, the words."""

from .archive import open_recorded
from .document import Document, json_text
from .words import counted

__all__ = ["Document", "counted", "json_text", "open_recorded"]
