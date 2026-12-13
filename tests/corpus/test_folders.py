"""The folders of a state: every folder that holds a document, named by its path."""

from typing import Any

from factai.corpus import ROOT_FOLDER, Folder, folders_of


def test_root_then_every_folder_above_a_document_in_the_order_of_their_paths(
    indexing: Any,
) -> None:
    corpus = indexing(
        {
            "README.md": "# Project\n",
            "src/app/config.py": "TIMEOUT = 5\n",
            "docs/guide.md": "# Guide\n",
            "poetry.lock": "[[package]]\n",
        }
    )

    assert folders_of(corpus.state) == (
        Folder(ROOT_FOLDER, None),
        Folder("main:docs", ROOT_FOLDER),
        Folder("main:src", ROOT_FOLDER),
        Folder("main:src/app", "main:src"),
    )


def test_a_folder_whose_files_are_not_documents_is_no_folder_of_the_state(
    indexing: Any,
) -> None:
    corpus = indexing(
        {"notes.md": "# Notes\n", "images/logo.png": b"\x89PNG\r\n\x00\x00"}
    )

    assert [one.path for one in corpus.state.non_documents] == [b"images/logo.png"]
    assert folders_of(corpus.state) == (Folder(ROOT_FOLDER, None),)
