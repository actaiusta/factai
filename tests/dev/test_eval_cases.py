"""The cases of the evaluation as written: valid, each in the folder of its set, enough of each."""

from collections import Counter
from pathlib import Path

from factai_dev.evaluation.cases import EXERCISES, read_cases

CASES = Path(__file__).resolve().parents[2] / "eval" / "cases"
# Enough cases for each thing a case exercises, in each set, to see it more than once.
LEAST = 2


def test_every_case_is_valid_and_in_the_folder_of_its_set() -> None:
    for kind in ("dev", "control"):
        cases = read_cases(CASES / kind)

        assert {case.set for case in cases} == {kind}


def test_each_exercise_is_in_enough_cases_of_each_set() -> None:
    cases = read_cases(CASES)

    for kind in ("dev", "control"):
        counted = Counter(
            exercise
            for case in cases
            if case.set == kind
            for exercise in case.exercises
        )
        assert {exercise: counted[exercise] for exercise in EXERCISES} == {
            exercise: max(counted[exercise], LEAST) for exercise in EXERCISES
        }


def test_cases_of_control_are_on_corpora_no_case_of_development_uses() -> None:
    cases = read_cases(CASES)

    development = {case.url for case in cases if case.set == "dev"}
    control = {case.url for case in cases if case.set == "control"}

    assert control and not control & development
