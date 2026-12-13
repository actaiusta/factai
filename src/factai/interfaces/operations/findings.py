"""What the archive knows in the state: the findings, the claims waiting, the unreadable elements."""

import logging
import time

from factai import knowledge
from factai.corpus import StateReader
from factai.knowledge import Kind, KnownObservation, Standing
from factai.store import Archive
from factai.view.report import FindingsForm, FindingsReport, FindingsView

from .naming import NamesAmbiguous, NoSuchName
from .opening import Opened

_log = logging.getLogger(__name__)


class NotForFindings(Exception):
    """What was written is no name of an observation."""


def findings(
    opened: Opened,
    view: FindingsView,
    every: bool,
    form: FindingsForm = FindingsForm.INDEX,
    written: str | None = None,
) -> FindingsReport:
    """With one observation, ``written`` names it; None stands for the newest that holds.

    Raise NotForFindings, NoSuchName or NamesAmbiguous.
    """
    began = time.monotonic()
    archive = opened.archive
    # Before the state is read: a wrong name ends the command first.
    name = _observation_name(archive, written) if written is not None else None
    reader = StateReader(opened.state, archive)
    standing = knowledge.standing_in(archive, opened.state, reader)
    found = knowledge.known_findings(archive, standing, reader)
    waiting = knowledge.pending_claims(archive, standing, of_decayed=False)
    listed: tuple[knowledge.KnownClaim, ...] = ()
    if view is FindingsView.PENDING:
        listed = knowledge.pending_claims(archive, standing, of_decayed=every)
    unreadable = (
        knowledge.unreadable(archive, standing, of_decayed=True)
        if every and view is FindingsView.PENDING
        else ()
    )
    lenses = {}
    named = {claim.observation for claim in listed} | {
        one.observation for one in unreadable
    }
    for observation in named:
        known = knowledge.known_observation(archive, standing, observation)
        if known is not None:
            lenses[observation] = known.observation.identity.lens.name
    valid: tuple[KnownObservation, ...] = ()
    chosen = None
    waiting_claims: tuple[knowledge.KnownClaim, ...] = ()
    if view is FindingsView.VALID:
        valid = _valid_observations(archive, standing)
        waiting_claims = knowledge.pending_claims(archive, standing, of_decayed=True)
        if form is FindingsForm.ONE:
            chosen = _chosen(archive, standing, valid, name)
    _log.info(
        "knowledge: %d findings, %d observations, %d claims listed, %d unreadable, in %.2f s",
        len(found),
        len(valid),
        len(listed),
        len(unreadable),
        time.monotonic() - began,
    )
    return FindingsReport(
        view=view,
        form=form,
        every=every,
        findings=found,
        observations=standing.observations,
        pending=listed,
        waiting=len(waiting),
        unreadable=unreadable,
        lenses=lenses,
        valid=valid,
        chosen=chosen,
        waiting_claims=waiting_claims,
    )


def _observation_name(archive: Archive, written: str) -> str:
    try:
        named = knowledge.named(written)
    except knowledge.NotAName:
        raise NotForFindings from None
    if named.kind is not Kind.OBSERVATION:
        raise NotForFindings
    found = knowledge.resolve(archive, named)
    if isinstance(found, knowledge.Unknown):
        raise NoSuchName
    if isinstance(found, knowledge.Ambiguous):
        raise NamesAmbiguous(found.candidates, found.more)
    return found.name


def _valid_observations(
    archive: Archive, standing: Standing
) -> tuple[KnownObservation, ...]:
    held = (
        knowledge.known_observation(archive, standing, name)
        for name in standing.observations
        if standing.holds(name)
    )
    return tuple(one for one in held if one is not None)


def _chosen(
    archive: Archive,
    standing: Standing,
    valid: tuple[KnownObservation, ...],
    name: str | None,
) -> KnownObservation | None:
    if name is None:
        return valid[-1] if valid else None
    known = knowledge.known_observation(archive, standing, name)
    if known is None:
        raise NoSuchName
    return known
