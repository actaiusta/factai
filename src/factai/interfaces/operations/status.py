"""The state, its documents, and what the archive knows in it."""

import logging
import time

from factai import knowledge
from factai.corpus import StateReader
from factai.view import StatusReport

from .opening import Opened

_log = logging.getLogger(__name__)


def status(opened: Opened) -> StatusReport:
    began = time.monotonic()
    archive, state = opened.archive, opened.state
    reader = StateReader(state, archive)
    standing = knowledge.standing_in(archive, state, reader)
    found = knowledge.known_findings(archive, standing, reader)
    pending = knowledge.pending_claims(archive, standing, of_decayed=False)
    exposed = knowledge.exposures(archive, state, reader)
    _log.info(
        "knowledge: %d observations, %d findings, %d claims waiting, in %.2f s",
        len(standing.observations),
        len(found),
        len(pending),
        time.monotonic() - began,
    )
    return StatusReport(state, archive.folder, found, len(pending), exposed)
