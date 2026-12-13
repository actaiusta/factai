"""Tests of the lens that comes with factai."""

from factai.lenses import investigate

# The fingerprint enters the identity of every observation made with the lens: a
# change of the file, even of one space, must be meant, and comes with a new version.
FINGERPRINT_OF_0_1_0 = (
    "613513fa3540869e810d4db8d1178e7f97aeb2908f3ca6f8c1d84c537ad7e117"
)


def test_included_lens_is_the_one_observations_are_identified_with() -> None:
    lens = investigate()

    assert (lens.format, lens.name, lens.version, lens.input) == (
        1,
        "investigate",
        "0.1.0",
        "question",
    )
    assert lens.fingerprint == FINGERPRINT_OF_0_1_0


def test_included_lens_tells_the_model_to_anchor_and_to_stay_within_the_text() -> None:
    """Three paragraphs, each ended by its line: the body is appended to a prompt as it is."""
    paragraphs = investigate().body.split("\n\n")

    assert len(paragraphs) == 3
    assert paragraphs[0].startswith("Answer the question with facts about the corpus")
    assert paragraphs[1].startswith("Read every text before you answer.")
    assert paragraphs[2].startswith("Use only what the shown text says.")
    assert investigate().body.endswith(
        "If you notice a defect in behaviour or a contradiction between the texts that the "
        "question does not ask about, report it as an incidental fact; report nothing else "
        "that the question does not ask.\n"
    )
