"""The lines of `factai status` in the console."""

import re
from typing import Any

import pytest

TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0" + "k1L2m3N4o5P6q7R8"


def line(out: str, label: str) -> str:
    (found,) = [one for one in out.splitlines() if one.startswith(label)]
    return found


def test_documents_line_counts_formats_exclusions_and_files_that_are_not_documents(
    checkout: Any, factai: Any
) -> None:
    checkout.write("src/app.py", "def run():\n    return 1\n")
    checkout.write("docs/guide.md", "# Guide\n\nRead me.\n")
    checkout.write("notes.txt", "Plain notes.\n")
    checkout.write("static/app.min.js", "var a=1;\n")
    checkout.write("poetry.lock", "[[package]]\n")
    checkout.write("image.bin", b"\x89PNG\x00\x00")
    (checkout.root / "latest").symlink_to("notes.txt")
    checkout.commit()

    ran = factai("status")

    assert line(ran.out, "Documents") == (
        "Documents  3 · markdown 1 · python 1 · text 1"
        " · excluded 2 (lockfile 1, not_for_reading 1)"
        " · not readable 0 · not documents 2 (binary 1, not_regular 1)"
    )


def test_state_line_counts_the_files_that_differ_from_the_commit(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing({"a.md": "# A\n", "b.md": "# B\n", "c.md": "# C\n"})
    corpus.checkout.write("a.md", "# A changed\n")
    corpus.checkout.write("new.md", "# New\n")
    (corpus.checkout.root / "c.md").unlink()

    ran = factai("status")

    found = re.fullmatch(
        r"State      ([0-9a-f]{12}) \+ uncommitted \(3 files, fingerprint ([0-9a-f]{12})\)",
        line(ran.out, "State"),
    )
    assert found is not None
    assert found.group(1) == corpus.state.revision[:12]


def test_archive_inside_the_home_folder_is_written_from_the_tilde(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing({"a.md": "# A\n"})
    data = corpus.checkout.home / "data"

    ran = factai("status", environment={"XDG_DATA_HOME": str(data)})

    assert re.fullmatch(
        r"Archive    ~/data/factai/corpora/[0-9a-f]{16}", line(ran.out, "Archive")
    )


# Seven observations, each reading one file, in the order of the table. Ordered by
# pertinence, then by path: the claims that answer, then the incidental ones, the rest.
PERTINENCE = {
    "z.md": "answers",
    "a.md": "incidental",
    "m.md": "answers",
    "b.md": None,
    "c.md": None,
    "d.md": "incidental",
    "e.md": None,
}
ORDER = ["m.md", "z.md", "a.md", "d.md", "b.md", "c.md", "e.md"]


def seven_decayed(indexing: Any) -> None:
    files = {path: f"# Title\n\nLine about {path}.\n" for path in PERTINENCE}
    corpus = indexing(files)
    for path, pertinence in PERTINENCE.items():
        claim: dict[str, Any] = {
            "statement": f"There is a line about {path}.",
            "citations": [{"quote": f"Line about {path}."}],
        }
        if pertinence is not None:
            claim["pertinence"] = pertinence
        observed, _ = corpus.observe(
            f"What does {path} say?", [f"main:{path}"], [indexing.answer(claim)]
        )
        corpus.accumulate(observed)
    for path in PERTINENCE:
        corpus.checkout.write(path, f"# Title\n\nAnother line about {path}.\n")


def decayed_lines(out: str) -> list[str]:
    lines = out.splitlines()
    start = next(n for n, one in enumerate(lines) if one.startswith("Knowledge"))
    return [one for one in lines[start + 1 :] if one.startswith("           ")]


def test_first_five_decayed_findings_in_order_then_how_many_more(
    indexing: Any, factai: Any
) -> None:
    seven_decayed(indexing)

    ran = factai("status")

    assert line(ran.out, "Knowledge") == "Knowledge  valid 0 · decayed 7 · pending 0"
    shown = decayed_lines(ran.out)
    assert [one.rsplit("changed: ", 1)[1] for one in shown[:5]] == ORDER[:5]
    assert all(re.match(r" {11}F-[0-9a-f]{4,}  changed: ", one) for one in shown[:5])
    assert shown[5] == "           … 2 more: factai status --findings"


def test_findings_option_lists_every_decayed_finding(
    indexing: Any, factai: Any
) -> None:
    seven_decayed(indexing)

    shown = decayed_lines(factai("status", "--findings").out)

    assert [one.rsplit("changed: ", 1)[1] for one in shown] == ORDER


def test_decayed_finding_says_when_its_citations_are_in_place(
    indexing: Any, factai: Any
) -> None:
    corpus = indexing({"a.md": "# A\n\nKept line.\n", "b.md": "# B\n\nOld line.\n"})
    for path, quote in (("a.md", "Kept line."), ("b.md", "Old line.")):
        claim = {"statement": f"{path} has a line.", "citations": [{"quote": quote}]}
        observed, _ = corpus.observe(
            f"What is in {path}?", [f"main:{path}"], [indexing.answer(claim)]
        )
        corpus.accumulate(observed)
    corpus.checkout.write("a.md", "# A\n\nKept line.\n\nAdded line.\n")
    corpus.checkout.write("b.md", "# B\n\nNew line.\n")

    shown = [
        one.strip().split("  ", 1)[1] for one in decayed_lines(factai("status").out)
    ]

    assert sorted(shown) == [
        "changed: a.md · citations in place",
        "changed: b.md",
    ]


@pytest.mark.parametrize(
    ("sent", "exposure"),
    [
        # Earlier rules hid nothing of the token: the observation sent it.
        (
            "[]",
            "Exposure   1 observation sent text that the current protection rules reserve",
        ),
        (None, None),
    ],
)
def test_exposure_line_only_when_an_observation_sent_text_reserved_now(
    indexing: Any, factai: Any, sent: str | None, exposure: str | None
) -> None:
    corpus = indexing({"settings.py": f'API_KEY = "{TOKEN}"\nTIMEOUT = 30\n'})
    claim = {
        "statement": "The timeout is 30.",
        "citations": [{"quote": "TIMEOUT = 30"}],
    }
    observed, _ = corpus.observe(
        "Timeout?", ["main:settings.py"], [indexing.answer(claim)]
    )
    observation, _ = corpus.accumulate(observed)
    if sent is not None:
        with corpus.archive.database.transaction() as connection:
            connection.execute(
                "UPDATE readings SET rules_fingerprint = 'earlier', map = ?"
                " WHERE observation = ?",
                (sent, observation.id),
            )

    out = factai("status").out

    assert [one for one in out.splitlines() if one.startswith("Exposure")] == (
        [exposure] if exposure else []
    )
