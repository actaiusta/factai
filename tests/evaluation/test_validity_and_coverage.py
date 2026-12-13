"""Validity and coverage of an observation of every unit, in the corpora of the evaluation.

In this version what is read is the starting points: it does not depend on the model,
so observations given their reply by a script are worth the ones of a model.
"""

from typing import Any

from factai.reading import CoverageOutcome, Decay, validity_in

QUESTION = "What does it do?"
# Observations of one state judged in the other, both ways: one for each unit with text.
PAIRS = {"markdown-handbook": 75, "plain-text-archive": 17, "python-invoicing": 98}


def observed_in(corpus: Any, indexing: Any) -> list[tuple[str, Any]]:
    """Observe every unit with text of the state alone, and keep the observations."""
    observed = []
    for document in corpus.state.documents:
        if document.exclusion is not None or not document.readable:
            continue
        for unit in corpus.reader.units(document.path):
            if unit.has_text:
                done, _ = corpus.observe(QUESTION, [unit.key], [indexing.answer()])
                observed.append((corpus.record(done).id, done.record))
    return observed


def decays_found_again(later: Any, record: Any) -> list[tuple[str, tuple[Decay, ...]]]:
    """Why each reading would decay, from its fingerprint and the units of the later state."""
    decayed = []
    for reading in record.readings:
        unit = later.reader.unit(reading.key)
        if unit is None or not unit.has_text:
            decayed.append((reading.key, (Decay.MISSING,)))
        elif unit.fingerprint != reading.fingerprint:
            decayed.append((reading.key, (Decay.CHANGED,)))
    return decayed


def coverage_found_again(corpus: Any, record: Any) -> None:
    """The three checks of the coverage, worked out from the state and the readings."""
    keys = [covered.key for covered in record.coverage]
    in_the_state = {
        unit.key
        for document in corpus.state.documents
        for unit in corpus.reader.units(document.path)
    }
    read = {c.key for c in record.coverage if c.outcome is CoverageOutcome.READ}
    inside = {
        unit.key
        for reading in record.readings
        for unit in corpus.reader.units(reading.document)
        if unit.interval is not None
        and reading.interval[0] <= unit.interval[0]
        and unit.interval[1] <= reading.interval[1]
    }
    assert len(keys) == len(set(keys)) and set(keys) <= in_the_state
    assert read == inside
    for reading in record.readings:
        unit = corpus.reader.unit(reading.key)
        kept = corpus.archive.texts.read(reading.fingerprint)
        assert kept == corpus.reader.text(unit).text
        root = corpus.reader.unit(f"main:{reading.document}")
        if corpus.reader.reserved_in(root) == 0:
            # Nothing hidden in the file: its text is the text of the file itself.
            raw = (corpus.checkout.root / reading.document).read_bytes()
            text = raw.decode("utf-8-sig")
            assert kept == text[reading.interval[0] : reading.interval[1]]


def test_validity_and_coverage_are_the_ones_found_again_from_the_readings(
    built: Any, indexing: Any
) -> None:
    pairs = 0
    for this, other in ((0, 1), (1, 0)):
        built.checkout.git("checkout", "-q", built.states[this])
        corpus = indexing()
        observed = observed_in(corpus, indexing)
        for _, record in observed:
            coverage_found_again(corpus, record)
        built.checkout.git("checkout", "-q", built.states[other])
        later = indexing()

        computed = validity_in(
            later.archive, later.state, later.reader, [one for one, _ in observed]
        )

        for observation, record in observed:
            found = [(one.key, one.reasons) for one in computed[observation].decayed]
            assert found == decays_found_again(later, record), observation
            pairs += 1
    assert pairs == PAIRS[built.name]
