"""The `data` of `factai rm`: what was removed."""

from collections.abc import Sequence

from factai.knowledge import ObservationRemoval
from factai.view.console.removal import ArchiveToRemove

from .objects import JsonObject


def removal_data(archives: Sequence[ArchiveToRemove]) -> JsonObject:
    return {
        "archives": [
            {
                "folder": str(archive.folder),
                "repository": str(archive.repository),
                "observations": archive.observations,
                "findings": archive.findings,
                "bytes": archive.bytes,
            }
            for archive in archives
        ]
    }


def observation_removal_data(removal: ObservationRemoval | None) -> JsonObject:
    if removal is None:
        return {"observation": None}
    return {
        "observation": {
            "id": removal.observation.id,
            "claims": removal.claims,
            "readings": removal.readings,
            "texts": len(removal.texts),
            "bytes": removal.text_bytes,
            "findings_gone": list(removal.findings_gone),
            "findings_kept": [kept.finding for kept in removal.findings_kept],
        }
    }
