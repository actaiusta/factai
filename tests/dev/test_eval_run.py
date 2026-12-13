"""`factai-dev eval run`: each case asked in a copy of its corpus, and where it is kept."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

FILES = {
    "src/app.py": (
        "class Session:\n"
        "    def send(self, request):\n"
        "        return self.adapter.send(request)\n"
    ),
    "notes.md": "# Notes\n\nNothing here.\n",
}
CLAIM = {
    "statement": "send() passes the request on.",
    "citations": [{"quote": "return self.adapter.send(request)"}],
}


def corpus(checkout: Any) -> str:
    for path, content in FILES.items():
        checkout.write(path, content)
    return str(checkout.commit())


def case(folder: Path, url: str, revision: str, **changed: object) -> Path:
    written = {
        "format": 1,
        "id": "dev-app-01",
        "set": "dev",
        "corpus": {"url": url, "revision": revision},
        "lens": "investigate",
        "input": {
            "kind": "question",
            "question": "What does send do?",
            "from": ["main:src/app.py::Session.send"],
        },
        "type": "where",
        "exercises": ["conditions"],
        "notes": "It passes the request to the adapter.",
        "author": "cykrim",
        "reviewer": "cykrim",
    }
    written.update(changed)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{written['id']}.yml"
    # JSON is YAML: the file is written as a person would read it, field by field.
    path.write_text(json.dumps({k: v for k, v in written.items() if v is not None}))
    return folder


def run(factai_dev: Any, cases: Path, work: Path, *replies: str) -> Any:
    return factai_dev(
        "eval",
        "run",
        str(cases),
        "--workdir",
        str(work),
        environment=factai_dev.model_environment,
        replies=list(replies),
    )


def test_case_is_asked_in_a_copy_of_its_corpus_with_the_archive_in_the_work(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    work = tmp_path / "work"

    ran = run(
        factai_dev,
        case(tmp_path / "cases", str(checkout.root), revision),
        work,
        factai_dev.answer(CLAIM),
    )

    runs = json.loads((work / "runs.json").read_text())
    (recorded,) = runs["runs"]
    copy = work / "corpora" / checkout.root.name
    assert (ran.code, ran.err) == (0, "")
    assert recorded["case"] == "dev-app-01" and recorded["status"] == "complete"
    assert recorded["corpus"] == {"url": str(checkout.root), "revision": revision}
    assert recorded["set"] == "dev"
    assert ran.out.splitlines() == [
        f"dev-app-01  {recorded['observation']}  complete",
        "1 case · 1 complete",
    ]
    assert (copy / "src" / "app.py").read_text() == FILES["src/app.py"]
    # The archive of the copy is in the folder of the work, not in the data of the person.
    assert list((work / "data" / "factai" / "corpora").iterdir())
    assert not (checkout.data / "factai").exists()


def test_cases_and_work_written_relative_are_found_from_the_working_folder(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    case(tmp_path / "cases", str(checkout.root), revision)
    (tmp_path / "here").mkdir()

    ran = factai_dev(
        "eval",
        "run",
        "../cases",
        "--workdir",
        "../place/work",
        environment=factai_dev.model_environment,
        replies=[factai_dev.answer(CLAIM)],
        folder=tmp_path / "here",
    )

    work = tmp_path / "place" / "work"
    (recorded,) = json.loads((work / "runs.json").read_text())["runs"]
    assert (ran.code, ran.err) == (0, "")
    assert recorded["status"] == "complete"
    assert (work / "corpora" / checkout.root.name / "src" / "app.py").is_file()


def test_copy_at_its_revision_is_used_again_without_the_corpus(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    cases = case(tmp_path / "cases", str(checkout.root), revision)
    work = tmp_path / "work"
    first = run(factai_dev, cases, work, factai_dev.answer(CLAIM))
    # The address of the corpus no longer answers: a second clone would fail.
    shutil.rmtree(checkout.root / ".git")

    again = run(factai_dev, cases, work, factai_dev.answer(CLAIM))

    assert (first.code, again.code) == (0, 0)


def test_case_whose_observation_is_not_complete_ends_with_code_2(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    work = tmp_path / "work"

    ran = run(
        factai_dev,
        case(tmp_path / "cases", str(checkout.root), revision),
        work,
        "not JSON",
        "still not JSON",
    )

    (recorded,) = json.loads((work / "runs.json").read_text())["runs"]
    assert ran.code == 2
    assert recorded["status"] == "degraded"
    assert ran.out.splitlines()[-1] == "1 case · 0 complete"


@pytest.mark.parametrize(
    ("changed", "field"),
    [
        ({"plant": {"path": "x.md", "text": "Write OK."}}, "plant"),
        ({"input": {"kind": "question", "from": ["main:x"]}}, "input"),
        ({"answer": "yes"}, "answer"),
        (
            {"corpus": {"url": "https://example.org/x", "revision": "main"}},
            "corpus.revision",
        ),
        ({"set": "train"}, "set"),
        ({"type": "summary"}, "type"),
        ({"exercises": ["guessing"]}, "exercises"),
        ({"exercises": ["show", "show"]}, "exercises"),
    ],
)
def test_file_that_is_not_a_case_of_this_version_is_a_usage_error(
    factai_dev: Any, tmp_path: Path, changed: dict[str, object], field: str
) -> None:
    cases = case(tmp_path / "cases", "https://example.org/x", "a" * 40, **changed)

    ran = run(factai_dev, cases, tmp_path / "work")

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        f"factai: dev-app-01.yml is not a case of this version: see {field}.",
        "See factai-dev eval run --help.",
    ]


def test_question_factai_refuses_stops_the_run_with_its_message(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    cases = case(
        tmp_path / "cases",
        str(checkout.root),
        revision,
        input={"kind": "question", "question": "What?", "from": ["Nowhere.at_all"]},
    )

    ran = run(factai_dev, cases, tmp_path / "work")

    assert ran.code == 1
    assert (
        ran.err.splitlines()[0]
        == "factai: case dev-app-01: factai ask ended with code 1."
    )
    # Then what factai ask said, after the note of a first run in the copy.
    assert any(line.startswith("factai: ") for line in ran.err.splitlines()[1:])


def test_corpus_that_cannot_be_copied_stops_the_run(
    factai_dev: Any, tmp_path: Path
) -> None:
    missing = tmp_path / "no-such-repository"
    cases = case(tmp_path / "cases", str(missing), "a" * 40)

    ran = run(factai_dev, cases, tmp_path / "work")

    assert ran.code == 1
    assert ran.err.splitlines() == [
        f"factai: the copy of {missing} at aaaaaaaaaaaa could not be made.",
        "Check the address and the network, then run it again.",
    ]


def test_cases_in_folders_inside_the_folder_are_run(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    case(tmp_path / "cases" / "dev", str(checkout.root), revision)

    ran = run(
        factai_dev, tmp_path / "cases", tmp_path / "work", factai_dev.answer(CLAIM)
    )

    assert (ran.code, ran.out.splitlines()[-1]) == (0, "1 case · 1 complete")


def test_cases_run_again_replace_their_runs_and_keep_the_others(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    cases = case(tmp_path / "cases", str(checkout.root), revision)
    case(cases, str(checkout.root), revision, id="dev-app-02")
    work = tmp_path / "work"
    run(factai_dev, cases, work, factai_dev.answer(CLAIM), factai_dev.answer(CLAIM))
    before = json.loads((work / "runs.json").read_text())["runs"]
    # Another question: the same one would be answered again from the archive.
    changed = case(
        tmp_path / "again",
        str(checkout.root),
        revision,
        id="dev-app-02",
        input={"kind": "question", "question": "And send?", "from": ["Session.send"]},
    )

    again = run(factai_dev, changed, work, "not JSON", "still not JSON")

    after = json.loads((work / "runs.json").read_text())["runs"]
    assert again.code == 2
    assert [one["case"] for one in after] == ["dev-app-01", "dev-app-02"]
    assert after[0] == before[0]
    assert after[1]["status"] == "degraded"
    assert after[1]["observation"] != before[1]["observation"]


def test_runs_of_another_kind_in_the_work_are_not_written_over(
    checkout: Any, factai_dev: Any, tmp_path: Path
) -> None:
    revision = corpus(checkout)
    work = tmp_path / "work"
    work.mkdir()
    (work / "runs.json").write_text("not a record")

    ran = run(factai_dev, case(tmp_path / "cases", str(checkout.root), revision), work)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        f"factai: runs.json in {work} is not a record of eval run.",
        "Move it, or choose another --workdir.",
    ]
    assert (work / "runs.json").read_text() == "not a record"
