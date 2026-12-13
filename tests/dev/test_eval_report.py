"""`factai-dev eval report`: the measures of the recorded runs, and the judgments it asks for."""

import importlib.util
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
import yaml
from factai_dev.evaluation.judgments import Anchored, FoundFinding, to_judge_text

from factai.providers import CompletionResponse, FinishReason

SCRIPTS = Path(__file__).resolve().parents[2] / "dev" / "scripts"
# The first state: the commit before the one that changes the code.
FIRST = {
    "src/app.py": (
        "API_KEY = 'x7Fq2Lp9Rt5Vw3ZcK8'\n"
        "\n"
        "\n"
        "class Session:\n"
        "    def send(self, request):\n"
        "        return self.adapter.send(request)\n"
        "\n"
        "    def close(self):\n"
        "        pass\n"
        "\n"
        "\n"
        "def helper():\n"
        "    return 1\n"
    ),
    "notes.md": "# Notes\n\nNothing here, said the notes.\n",
}
# Session.send keeps its key; the helper that was first is now the second of its name.
SECOND = {
    "src/app.py": FIRST["src/app.py"]
    .replace("        pass\n", "        self.adapter.close()\n")
    .replace(
        "def helper():\n    return 1\n",
        "def helper():\n    return 0\n\n\ndef helper():\n    return 1\n",
    ),
}
# The revision of the cases: the commits before it are measured.
THIRD = {"notes.md": "# Notes\n\nStill nothing here, said the notes.\n"}
ANCHORED = {
    "statement": "send() passes the request on.",
    "citations": [{"quote": "return self.adapter.send(request)"}],
}
NOT_FOUND = {
    "statement": "send() retries.",
    "citations": [{"quote": "retry the request twice"}],
}
CASES = {
    "dev-app-01": ("dev", "main:src/app.py::Session.send"),
    "control-app-01": ("control", "main:notes.md"),
}
# A claim on the line whose value the protection hides: it cites the placeholder.
ON_THE_KEY = {
    "statement": "app.py sets API_KEY.",
    "citations": [{"quote": "API_KEY = '‹reserved: secret value #1›'"}],
}


def reply(*claims: object, input_tokens: int) -> CompletionResponse:
    return CompletionResponse(
        json.dumps({"answer": {"claims": list(claims)}}),
        FinishReason.STOP,
        "stop",
        input_tokens,
        40,
    )


@pytest.fixture
def work(checkout: Any, factai_dev: Any, tmp_path: Path) -> Path:
    """A folder of the work where both cases were run, the one of code with a finding."""
    return run_cases(
        checkout,
        factai_dev,
        tmp_path,
        CASES,
        # The cases are run in the order of their files: control first.
        [reply(input_tokens=600), reply(ANCHORED, NOT_FOUND, input_tokens=1000)],
    )


def run_cases(
    checkout: Any,
    factai_dev: Any,
    tmp_path: Path,
    cases_run: dict[str, tuple[str, str]],
    replies: list[CompletionResponse],
) -> Path:
    revision = ""
    for state in (FIRST, SECOND, THIRD):
        for path, content in state.items():
            checkout.write(path, content)
        revision = str(checkout.commit())
    cases = tmp_path / "cases"
    for name, (kind, start) in cases_run.items():
        written = {
            "format": 1,
            "id": name,
            "set": kind,
            "corpus": {"url": str(checkout.root), "revision": revision},
            "lens": "investigate",
            "input": {"kind": "question", "question": "What?", "from": [start]},
            "type": "where",
            "exercises": [],
            "notes": "What it does.",
            "author": "cykrim",
            "reviewer": "cykrim",
        }
        (cases / kind).mkdir(parents=True, exist_ok=True)
        (cases / kind / f"{name}.yml").write_text(json.dumps(written))
    folder = tmp_path / "work"
    ran = factai_dev(
        "eval",
        "run",
        str(cases),
        "--workdir",
        str(folder),
        environment=factai_dev.model_environment,
        replies=replies,
    )
    assert ran.code == 0, ran.err
    return folder


def report(factai_dev: Any, work: Path, seed: int = 7) -> Any:
    return factai_dev("eval", "report", "--workdir", str(work), "--seed", str(seed))


def rows(work: Path) -> list[str]:
    return (work / "report.md").read_text().splitlines()


def database(work: Path) -> Path:
    (found,) = (work / "data" / "factai" / "corpora").glob("*/factai.db")
    return found


def recorded(work: Path, query: str) -> list[Any]:
    with closing(sqlite3.connect(database(work))) as connection:
        return connection.execute(query).fetchall()


def judge(work: Path, *, verdict: object, **judged: object) -> None:
    path = work / "judgments.yml"
    judgments = yaml.safe_load(path.read_text())
    judgments["judge"].update(judged)
    for item in judgments["findings"]:
        item.update(verdict=verdict, reason="The text shows it.")
    path.write_text(yaml.safe_dump(judgments))


def test_report_measures_the_recorded_runs_against_their_thresholds(
    factai_dev: Any, work: Path
) -> None:
    ran = report(factai_dev, work)

    # The case of code was told 1000 tokens, the case of documentation 600.
    error = {
        counted: abs(estimated - counted) / counted
        for estimated, counted in recorded(
            work,
            "SELECT estimated_tokens, input_tokens FROM record_steps"
            " WHERE input_tokens IS NOT NULL",
        )
    }
    written = rows(work)
    assert (ran.code, ran.err) == (0, "")
    assert ran.out.splitlines() == [
        "Report     2 observations · report.md",
        "To judge   1 finding · 0 judged · to-judge.md · judgments.yml",
    ]
    assert "| keys changed, python | 1 of 3 | 6.1–79.2% | ≤ 0.1% | not met |" in written
    assert "| keys changed, markdown | 0 of 0 | — | ≤ 0.5% | — |" in written
    assert (
        "| anchors outside the shown text | 0 of 1 | 0.0–79.3% | 0 | met |" in written
    )
    assert "| pertinent anchors | 0 of 1 judged | — | ≥ 90% | — |" in written
    assert "| pertinent anchors, dev | 0 of 1 judged | — | ≥ 90% | — |" in written
    assert not any("secret_assignment" in row for row in written)
    assert "| replays identical | 2 of 2 | 34.2–100.0% | 100% | met |" in written
    assert (
        f"| error of the token estimate, 90th percentile | {max(error.values()):.1%}"
        " | — | ≤ 25% | not met |"
    ) in written
    assert f"| code | {error[1000]:.1%} | 1 |" in written
    assert f"| documentation | {error[600]:.1%} | 1 |" in written
    assert "Claims by state: anchored 1 · pending 1" in written
    assert "Pending claims by need: source text_not_found 1" in written
    assert "| input tokens | 800 | 1000 |" in written


def test_reserved_text_of_the_readings_and_of_the_anchors_is_counted(
    checkout: Any, factai_dev: Any, tmp_path: Path, work: Path
) -> None:
    hiding = run_cases(
        checkout,
        factai_dev,
        tmp_path / "hiding",
        {"dev-app-01": ("dev", "main:src/app.py")},
        [reply(ON_THE_KEY, ANCHORED, input_tokens=1000)],
    )

    report(factai_dev, work)
    ran = report(factai_dev, hiding)

    assert ran.code == 0
    assert "Readings with reserved text: 0 of 2 observations" in rows(work)
    assert "Claims citing reserved text: none" in rows(work)
    assert "Readings with reserved text: 1 of 1 observations · secret value 1" in rows(
        hiding
    )
    assert any(
        row.startswith("Claims citing reserved text: A-") for row in rows(hiding)
    )
    assert "x7Fq2Lp9" not in (hiding / "report.md").read_text()
    assert "candidate" not in (hiding / "to-judge.md").read_text().lower()


def test_keys_are_measured_once_and_kept_for_the_reports_after(
    factai_dev: Any, work: Path
) -> None:
    report(factai_dev, work)
    kept = json.loads((work / "keys.json").read_text())
    (corpus,) = kept["corpora"].values()
    corpus["python"] = [3, 4]
    (work / "keys.json").write_text(json.dumps(kept))

    report(factai_dev, work)

    assert "| keys changed, python | 3 of 4 | 30.1–95.4% | ≤ 0.1% | not met |" in rows(
        work
    )


def test_anchor_whose_text_is_not_the_shown_stretch_is_counted_outside(
    factai_dev: Any, work: Path
) -> None:
    ((claim, citations),) = recorded(
        work, "SELECT id, citations FROM claims WHERE state = 'anchored'"
    )
    changed = json.loads(citations)
    changed[0]["anchor"]["text"] = "return self.adapter.sendall(request)"
    with closing(sqlite3.connect(database(work))) as connection, connection:
        connection.execute(
            "UPDATE claims SET citations = ? WHERE id = ?", (json.dumps(changed), claim)
        )

    ran = report(factai_dev, work)

    assert ran.code == 0
    assert (
        "| anchors outside the shown text | 1 of 1 | 20.7–100.0% | 0 | not met |"
        in rows(work)
    )
    assert f"Anchors outside the shown text: {claim}" in rows(work)


def test_every_finding_is_judged_and_measured_once_all_are_judged(
    factai_dev: Any, work: Path
) -> None:
    report(factai_dev, work)
    ((finding,),) = recorded(work, "SELECT id FROM findings")
    drawn = yaml.safe_load((work / "judgments.yml").read_text())
    judge(work, verdict="yes", kind="author")

    ran = report(factai_dev, work)

    written = rows(work)
    assert [item["finding"] for item in drawn["findings"]] == [finding]
    assert ran.code == 0
    assert "| pertinent anchors | 1 of 1 | 20.7–100.0% | ≥ 90% | met |" in written
    assert "| pertinent anchors, dev | 1 of 1 | 20.7–100.0% | ≥ 90% | met |" in written
    assert finding in (work / "to-judge.md").read_text()
    assert not (work / "review.yml").exists()


def test_report_with_another_seed_than_the_judgments_is_a_usage_error(
    factai_dev: Any, work: Path
) -> None:
    report(factai_dev, work)

    ran = report(factai_dev, work, seed=8)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: judgments.yml was drawn with seed 7.",
        "Run it with --seed 7, or move the file away to draw anew.",
    ]


def test_verdict_that_is_neither_yes_nor_no_is_refused_without_its_text(
    factai_dev: Any, work: Path
) -> None:
    report(factai_dev, work)
    judge(work, verdict="Nothing here, said the notes.", kind="author")

    ran = report(factai_dev, work)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        "factai: judgments.yml is not a file of judgments: see findings[0].verdict.",
        "See factai-dev eval report --help.",
    ]


def test_judgments_of_an_assistant_are_measured_without_a_file_to_review(
    factai_dev: Any, work: Path
) -> None:
    report(factai_dev, work)
    judge(work, verdict="no", kind="assistant", model="a model", provider="other")
    (finding,) = yaml.safe_load((work / "judgments.yml").read_text())["findings"]

    ran = report(factai_dev, work)

    written = rows(work)
    assert ran.code == 0
    assert "| pertinent anchors | 0 of 1 | 0.0–79.3% | ≥ 90% | not met |" in written
    assert f"Findings not supported: {finding['finding']}" in written
    assert "Review" not in ran.out
    assert not (work / "review.yml").exists()


def test_work_moved_elsewhere_has_lost_the_archives_of_its_copies(
    factai_dev: Any, work: Path
) -> None:
    moved = work.rename(work.parent / "moved")

    ran = report(factai_dev, moved)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        (
            "factai: the observation of case control-app-01 is not in the archive"
            " of its copy."
        ),
        "An archive belongs to the place of its copy: report where eval run made it.",
    ]


def test_work_without_runs_is_a_usage_error(factai_dev: Any, tmp_path: Path) -> None:
    ran = report(factai_dev, tmp_path)

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.splitlines() == [
        f"factai: {tmp_path} has no runs.json: run factai-dev eval run in it first.",
        "See factai-dev eval report --help.",
    ]


def test_check_writes_what_factai_why_says_of_each_case(work: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "eval_check", SCRIPTS / "eval_check.py"
    )
    assert spec is not None and spec.loader is not None
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)

    code = check.main([str(work)])

    written = {path.name: path.read_text() for path in (work / "check").iterdir()}
    assert code == 0
    assert sorted(written) == ["control-app-01.txt", "dev-app-01.txt"]
    assert written["dev-app-01.txt"].startswith("Observation O-")
    assert "return self.adapter.send(request)" in written["dev-app-01.txt"]


def test_the_judge_reads_the_control_lines_of_each_anchor() -> None:
    anchored = Anchored("main:src/a.py::f", "6", "send(part)", ((2, "    if ready:"),))
    finding = FoundFinding(
        "support-01", "F-1", ("dev-a-01",), frozenset({"dev"}), "Sent.", (anchored,)
    )

    text = to_judge_text([finding], 1)

    assert "with its control lines" in text
    assert "Control lines of anchor 1\n\n    2      if ready:\n" in text
