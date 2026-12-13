"""The units and folders a person names by the end of their key."""

from typing import Any

from factai.corpus import ROOT_FOLDER, names_of, without_source

FILES = {
    "src/app.py": "class Session:\n    def send(self):\n        return 1\n",
    "src/send.py": "def send():\n    return 2\n",
    "poetry.lock": "[[package]]\n",
}
# Two documents with the same name, and a section named as a folder.
NAMESAKES = {
    "README.md": "# Project\n\n## Docs\n\nIn the docs folder.\n",
    "docs/README.md": "# Documentation\n",
    "docs/guide.md": "# Cache\n\n## Changes\n\nOne.\n\n# Storage\n\n## Changes\n\nTwo.\n",
    "src/docs/notes.md": "# Notes\n",
}


def test_every_unit_whose_key_ends_so_from_a_boundary_in_key_order(
    indexing: Any,
) -> None:
    corpus = indexing(FILES)
    names = names_of(corpus.state, corpus.reader)

    assert names.named("send") == (
        "main:src/app.py::Session.send",
        "main:src/send.py::send",
    )
    # The root of an excluded document is a unit too.
    assert names.named("poetry.lock") == ("main:poetry.lock",)
    assert names.named("end") == ()


def test_a_whole_key_names_its_unit_though_other_keys_end_so(indexing: Any) -> None:
    corpus = indexing(NAMESAKES)
    names = names_of(corpus.state, corpus.reader)

    assert names.named("README.md") == ("main:README.md",)
    assert names.named("main:README.md") == ("main:README.md",)
    assert names.named("docs/README.md") == ("main:docs/README.md",)
    # Without a whole key among them, the keys that end so are still all listed.
    assert names.named("changes") == (
        "main:docs/guide.md::cache.changes",
        "main:docs/guide.md::storage.changes",
    )


def test_every_key_written_as_the_console_writes_it_names_its_unit(
    indexing: Any,
) -> None:
    corpus = indexing({**FILES, **NAMESAKES})
    names = names_of(corpus.state, corpus.reader)

    keys = (*names.units, *names.folders)
    assert [names.named(without_source(key)) for key in keys] == [
        (key,) for key in keys
    ]


def test_folders_are_names_and_a_final_slash_names_folders_only(
    indexing: Any,
) -> None:
    corpus = indexing(NAMESAKES)
    names = names_of(corpus.state, corpus.reader)

    # The whole key of the folder wins over the section of the same name.
    assert names.named("docs") == ("main:docs",)
    assert names.named("docs/") == ("main:docs",)
    assert names.named("src/docs/") == ("main:src/docs",)
    assert names.named("Docs/") == ()
    assert names.named(".") == names.named("./") == (ROOT_FOLDER,)
    assert names.is_folder("main:docs") and not names.is_folder("main:README.md")


def test_shortest_form_names_its_key_alone_and_is_never_longer_than_the_key(
    indexing: Any,
) -> None:
    corpus = indexing({**FILES, **NAMESAKES})
    names = names_of(corpus.state, corpus.reader)

    forms = names.shortest_forms()

    assert forms[ROOT_FOLDER] == "."
    assert forms["main:docs"] == "docs/"
    assert forms["main:src/docs"] == "src/docs/"
    assert forms["main:README.md"] == "README.md"
    assert forms["main:docs/README.md"] == "docs/README.md"
    # Its own name is the whole key of a folder: the form needs its document.
    assert forms["main:README.md::docs"] == "README.md::docs"
    assert forms["main:docs/guide.md::cache.changes"] == "cache.changes"
    for key, form in forms.items():
        assert names.named(form) == (key,)
        assert len(form.rstrip("/")) <= len(without_source(key))
