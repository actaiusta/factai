"""Tests of the response contract: the text the model is told to follow."""

import hashlib
import json

from factai.findings import contract

# The text of version 1. A change of the text is a new version of the contract:
# observations made with the old text must not be taken for made with the new one.
FINGERPRINT_OF_VERSION_1 = (
    "22828882a1d11b3dec9065322e51693e6f64d874b34554d688d39f87fff1eaa2"
)


def test_text_of_the_version_is_the_one_observations_were_made_with() -> None:
    fingerprint = hashlib.sha256(contract.text().encode("utf-8")).hexdigest()

    assert (contract.VERSION, fingerprint) == (1, FINGERPRINT_OF_VERSION_1)


def test_schema_asked_again_in_a_correction_is_the_last_line_of_the_text() -> None:
    text, schema = contract.text(), contract.schema()

    assert text.endswith("following this schema:\n" + schema)
    assert list(json.loads(schema)["answer"]["claims"][0]) == [
        "statement",
        "consequence",
        "citations",
        "pertinence",
    ]


def test_a_fact_the_question_does_not_ask_for_is_a_defect_or_a_contradiction() -> None:
    """Facts without a judgement that do not answer are only noise for who asked."""
    assert (
        'Set it to "incidental" only when the question does not ask for the claim and the '
        "claim states a defect in behaviour or a contradiction between the texts you read. "
        "Write no other claim that the question does not ask for."
    ) in contract.text()


def test_a_claim_is_about_the_corpus_and_an_absence_is_not_cited() -> None:
    """Text near where something would be does not show that it is missing."""
    assert (
        "A claim states a fact of the corpus, never what the texts shown to you mention, "
        "contain or lack. That something is missing from the corpus is not shown by any "
        'text you could cite: write such a claim with an empty "citations" list.'
    ) in contract.text()


def test_text_ends_where_the_schema_ends() -> None:
    """A line end after the schema would be one more character in every estimate."""
    assert not contract.text().endswith("\n")
