"""Build the git repositories of the evaluation corpora written in this folder.

Each corpus is a folder with one subfolder per state, `state-1`, `state-2`, …: the whole
tree of the repository at that commit. The script makes one repository per corpus with
one commit per state, in order, with a fixed author and fixed dates, so that the same
files always give the same commits and the same state.

Some files of the plain text corpus are not kept as files, because they are what a text
corpus must be tested against and not text to edit: a PNG image, a letter in Latin-1,
a log too long to show to a model. The script writes
them in every state.

Usage: python3 -I build.py <empty folder>   → <folder>/<corpus>/ for each corpus
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
# One hour between two commits, from this moment.
FIRST = 1_798_761_600  # 2027-01-01 00:00:00 UTC
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
# Latin-1 bytes that are not UTF-8: the pound sign and the accented letter.
LETTER = (
    "Dear Sirs,\n\n"
    "we confirm the order of 200 reams at £3.10 each for the office at Café Street.\n"
    "Yours faithfully,\nthe Purchasing Office\n"
)


def extras(corpus: str, tree: Path) -> None:
    """The files of a corpus that the script writes in each state."""
    if corpus != "plain-text-archive":
        return
    (tree / "images").mkdir(exist_ok=True)
    (tree / "images" / "logo.png").write_bytes(PNG)
    (tree / "letters").mkdir(exist_ok=True)
    (tree / "letters" / "1998-order.txt").write_bytes(LETTER.encode("latin-1"))
    lines = (
        f"2026-11-{1 + day:02} {hour:02}:{minute:02}:00 INFO  order {4000 + day * 100 + hour}"
        f" received from office {minute % 7}, {3 + minute % 11} items\n"
        for day in range(28)
        for hour in range(24)
        for minute in range(0, 60, 5)
    )
    (tree / "logs" / "orders-november.log").write_text("".join(lines))


# Neither the configuration of the person nor the repository changes what git does.
_OPTIONS = (
    "-c",
    "gc.auto=0",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "commit.gpgsign=false",
)


def git(repository: Path, *arguments: str, moment: int = FIRST) -> None:
    date = f"@{moment} +0000"
    subprocess.run(  # noqa: S603 - a list of fixed arguments, no shell
        ("git", *_OPTIONS, *arguments),  # noqa: S607 - the git of whoever builds them
        cwd=repository,
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(repository),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Factai evaluation",
            "GIT_AUTHOR_EMAIL": "evaluation@factai.invalid",
            "GIT_COMMITTER_NAME": "Factai evaluation",
            "GIT_COMMITTER_EMAIL": "evaluation@factai.invalid",
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_DATE": date,
        },
        check=True,
        capture_output=True,
    )


def build(corpus: Path, target: Path) -> None:
    states = sorted(one for one in corpus.iterdir() if one.name.startswith("state-"))
    target.mkdir()
    git(target, "init", "-q", "-b", "main")
    for number, state in enumerate(states):
        for old in target.iterdir():
            if old.name != ".git":
                shutil.rmtree(old) if old.is_dir() else old.unlink()
        shutil.copytree(state, target, dirs_exist_ok=True)
        extras(corpus.name, target)
        moment = FIRST + number * 3600
        git(target, "add", "-A", moment=moment)
        git(target, "commit", "-q", "-m", state.name, moment=moment)
        git(target, "tag", state.name, moment=moment)


def main() -> None:
    folder = Path(sys.argv[1])
    for corpus in sorted(one for one in HERE.iterdir() if one.is_dir()):
        build(corpus, folder / corpus.name)
        print(f"{corpus.name}: {folder / corpus.name}")


if __name__ == "__main__":
    main()
