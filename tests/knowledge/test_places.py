"""Which support gives the place of an anchor, and how far it moves."""

from factai.findings import Support
from factai.knowledge.places import holding_support, moved
from factai.knowledge.standing import Standing
from factai.reading.validity import Decay, Decayed, Validity

HOLDS = Validity()
DECAYED = Validity((Decayed(1, "main:docs/notes.md::changelog", (Decay.MISSING,)),))


def support(observation: str, number: int) -> Support:
    return Support(
        observation=observation,
        claim=f"A-{observation.removeprefix('O-')}.{number}",
        consequence="",
        lens_name="investigate",
        lens_version="1.0.0",
        lens_fingerprint="0" * 64,
        input_kind="question",
        question="What?",
        pertinence=None,
    )


def standing(**validity: Validity) -> Standing:
    names = tuple(f"O-{name}" for name in validity)
    return Standing(
        state="0" * 64,
        observations=names,
        validity=dict(zip(names, validity.values(), strict=True)),
        shown=frozenset(names),
    )


def test_the_latest_support_that_holds_gives_the_place() -> None:
    supports = [support("O-aaaa", 1), support("O-bbbb", 1), support("O-cccc", 1)]

    chosen = holding_support(supports, standing(aaaa=HOLDS, bbbb=HOLDS, cccc=DECAYED))

    assert chosen == supports[1]


def test_of_two_claims_of_one_observation_the_first_in_the_reply() -> None:
    # Ten comes after two in the reply, though not as text.
    supports = [support("O-aaaa", 10), support("O-aaaa", 2)]

    assert holding_support(supports, standing(aaaa=HOLDS)) == supports[1]


def test_no_place_without_a_support_that_holds() -> None:
    assert holding_support([support("O-aaaa", 1)], standing(aaaa=DECAYED)) is None


def test_the_lines_move_as_far_as_the_reading() -> None:
    assert moved((5, 7), read_from=1, now_from=5) == (9, 11)
    assert moved((40, 40), read_from=30, now_from=12) == (22, 22)
