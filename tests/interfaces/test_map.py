"""`factai map`: the folders, documents and units of the state as a tree."""

import contextlib
import json
import os
import sqlite3
from typing import Any

import pytest

UNENDED_KEY = (
    "# Notes\n\n-----BEGIN PRIVATE KEY-----\n"
    "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj\n\n"
    "## Later\n\nMore text.\n"
)
FILES = {
    "README.md": "# Project\n\nAn example.\n\n## Docs\n\nIn the docs folder.\n",
    "docs/README.md": "# Documentation\n\nNotes.\n",
    "docs/guide.md": (
        "# Cache\n\nIt lives in memory.\n\n## Changes\n\n- Cleared on restart.\n\n"
        "# Storage\n\n## Changes\n\n- First version.\n"
    ),
    "src/app/__init__.py": '"""The app."""\n',
    "src/app/config.py": (
        "TIMEOUT = 5\nRETRIES = 3\n\n\nclass Settings:\n    def load(self):\n"
        "        return 1\n\n    def save(self):\n        return 2\n\n\n"
        "def connect():\n    return 3\n"
    ),
    "poetry.lock": "[[package]]\n",
    "notes/keys.md": UNENDED_KEY,
}

ROOT = """\
. · namespace/folder · 2 documents · 3 folders

                type      lines               tokens  inside
├─ README.md    markdown  1-7                     43  1
├─ docs/        folder                                2 documents
├─ notes/       folder                                1 document
├─ poetry.lock  text             excluded (lockfile)
└─ src/         folder                                1 folder
"""
DOCS = """\
docs/ · namespace/folder · 2 documents

                   type      lines  tokens  inside
├─ docs/README.md  markdown  1-3        37  1
└─ guide.md        markdown  1-13       57  2
"""
GUIDE = """\
docs/guide.md · section/markdown · lines 1-13 · 57 tokens · 2 inside

                       type     lines  tokens  inside
├─ cache               heading  1-8        49  1
│  └─ cache.changes    heading  5-8        43
└─ storage             heading  9-13       43  1
   └─ storage.changes  heading  11-13      43
"""
CONFIG = """\
src/app/config.py · namespace/module · lines 1-14 · 69 tokens · 2 inside · 2 values

             type      lines  tokens  inside
├─ Settings  class     5-10       57  2
└─ connect   function  13-14      41
"""
CONFIG_ALL = """\
src/app/config.py · namespace/module · lines 1-14 · 69 tokens · 2 inside · 2 values

             type      lines  tokens  inside
├─ TIMEOUT   constant  1          37
├─ RETRIES   constant  2          37
├─ Settings  class     5-10       57  2
└─ connect   function  13-14      41
"""
TREE = """\
. · namespace/folder · 2 documents · 3 folders

                             type      lines                  tokens  inside
├─ README.md                 markdown  1-7                        43  1
│  └─ project                heading   1-7                        45  1
│     └─ README.md::docs     heading   5-7                        38
├─ docs/                     folder                                   2 documents
│  ├─ docs/README.md         markdown  1-3                        37  1
│  │  └─ documentation       heading   1-3                        41
│  └─ guide.md               markdown  1-13                       57  2
│     ├─ cache               heading   1-8                        49  1
│     │  └─ cache.changes    heading   5-8                        43
│     └─ storage             heading   9-13                       43  1
│        └─ storage.changes  heading   11-13                      43
├─ notes/                    folder                                   1 document
│  └─ keys.md                markdown  1-8                        41  1
│     └─ keys.md::notes      heading   1-8                        43  1
│        └─ …                heading   6-8    unavailable (reserved)
├─ poetry.lock               text                excluded (lockfile)
└─ src/                      folder                                   1 folder
   └─ app/                   folder                                   2 documents
      ├─ __init__.py         module    1                          36
      └─ config.py           module    1-14                       69  2 · 2 values
         ├─ Settings         class     5-10                       57  2
         │  ├─ load          method    6-7                        44
         │  └─ save          method    9-10                       44
         └─ connect          function  13-14                      41
"""


@pytest.mark.parametrize(
    ("arguments", "written"),
    [
        ((), ROOT),
        ((".",), ROOT),
        (("./",), ROOT),
        (("docs",), DOCS),
        (("docs/",), DOCS),
        (("guide.md", "--depth", "2"), GUIDE),
        (("config.py",), CONFIG),
        (("config.py", "--all"), CONFIG_ALL),
        ((".", "--depth", "9"), TREE),
        (("poetry.lock",), "poetry.lock · text/text · excluded (lockfile)\n"),
    ],
)
def test_container_then_its_rows_as_written_in_the_console(
    indexing: Any, factai: Any, arguments: tuple[str, ...], written: str
) -> None:
    indexing(FILES)

    ran = factai("map", *arguments)

    assert (ran.code, ran.out, ran.err) == (0, written, "")


def test_every_row_written_again_names_that_row(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    # After the container, a blank line and the names of the columns.
    console = factai("map", ".", "--depth", "9", "--all").out.splitlines()[3:]
    rows = json.loads(
        factai("map", ".", "--depth", "9", "--all", "--format", "json").out
    )

    keys = [row["key"] for row in rows["data"]["rows"]]
    forms = [line.lstrip("│├└─ ").split("  ")[0] for line in console]
    assert len(forms) == len(keys) == 26
    for form, key in zip(forms, keys, strict=True):
        named = json.loads(factai("map", form, "--format", "json").out)
        assert named["data"]["container"]["key"] == key


def test_sizes_are_known_without_reading_the_text_of_any_document(
    indexing: Any, factai: Any, opened_files: list[object]
) -> None:
    """The text of a document is read whole: once per row, a large file took minutes."""
    corpus = indexing(FILES)
    with contextlib.closing(sqlite3.connect(corpus.archive.folder / "factai.db")) as db:
        texts = {
            row[0]
            for row in db.execute("SELECT text FROM doc_obscured")
            if row[0] is not None
        }
    opened_files.clear()

    ran = factai("map", ".", "--depth", "9", "--all")

    # A kept text is a file named by the end of its fingerprint, in a folder named
    # by its first digits.
    names = {os.path.basename(str(path)) for path in opened_files}
    read = [one for one in sorted(texts) if any(one[2:] == name for name in names)]
    assert (ran.code, len(texts), read) == (0, 6, [])


def test_json_has_whole_keys_and_the_fields_of_each_row(
    indexing: Any, factai: Any
) -> None:
    indexing(FILES)

    envelope = json.loads(factai("map", "src/app", "--format", "json").out)

    assert envelope["command"] == "map"
    assert envelope["findings"] == [] and envelope["observation"] is None
    assert envelope["data"] == {
        "container": {
            "key": "main:src/app",
            "container": "main:src",
            "level": 0,
            "kind": "namespace",
            "subtype": "folder",
            "lines": None,
            "tokens": None,
            "outcome": None,
            "reason": None,
            "inside": None,
            "values": None,
            "documents": 2,
            "folders": 0,
        },
        "depth": 1,
        "rows": [
            {
                "key": "main:src/app/__init__.py",
                "container": "main:src/app",
                "level": 1,
                "kind": "namespace",
                "subtype": "module",
                "lines": "1",
                "tokens": 36,
                "outcome": "shown",
                "reason": None,
                "inside": 0,
                "values": 0,
                "documents": None,
                "folders": None,
            },
            {
                "key": "main:src/app/config.py",
                "container": "main:src/app",
                "level": 1,
                "kind": "namespace",
                "subtype": "module",
                "lines": "1-14",
                "tokens": 69,
                "outcome": "shown",
                "reason": None,
                "inside": 2,
                "values": 2,
                "documents": None,
                "folders": None,
            },
        ],
    }


def test_two_runs_write_the_same(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    assert (
        factai("map", ".", "--depth", "9").out == factai("map", ".", "--depth", "9").out
    )


@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        (
            ("changes",),
            [
                "factai: 2 units have a key that ends so; write one of these keys.",
                "  docs/guide.md::cache.changes",
                "  docs/guide.md::storage.changes",
            ],
        ),
        (
            ("nothing",),
            [
                "factai: no unit of the state has a key that ends so.",
                (
                    "Write the end of a key from a boundary, such as Session.send;"
                    " factai map lists the keys."
                ),
            ],
        ),
        (
            ("F-0000",),
            [
                "factai: map takes a folder or a unit, by the end of its key.",
                "See factai map --help.",
            ],
        ),
    ],
)
def test_argument_that_names_no_one_row_is_a_usage_error(
    indexing: Any, factai: Any, arguments: tuple[str, ...], said: list[str]
) -> None:
    indexing(FILES)

    ran = factai("map", *arguments)

    assert (ran.code, ran.out, ran.err.splitlines()) == (1, "", said)


def test_candidates_hold_folders_written_with_their_slash(
    indexing: Any, factai: Any
) -> None:
    indexing({**FILES, "README.md": "# Project\n\n## App\n\nThe app.\n"})

    ran = factai("map", "app")

    assert (ran.code, ran.err.splitlines()) == (
        1,
        [
            "factai: 2 units have a key that ends so; write one of these keys.",
            "  README.md::app",
            "  src/app/",
        ],
    )


def test_depth_below_one_is_a_usage_error(indexing: Any, factai: Any) -> None:
    indexing(FILES)

    ran = factai("map", "--depth", "0")

    assert (ran.code, ran.out) == (1, "")
    assert ran.err.startswith("factai: ")
