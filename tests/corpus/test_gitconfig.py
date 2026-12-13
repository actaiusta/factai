"""Tests of the one value read from a git configuration file without git."""

import pytest

from factai.corpus.gitconfig import ValueNotKnown, core_worktree


@pytest.mark.parametrize(
    ("content", "worktree"),
    [
        ("[core]\n\tworktree = ../../../vendor/library\n", "../../../vendor/library"),
        (
            "[core]\n\tbare = false\n\tworktree = /home/anna/project\n",
            "/home/anna/project",
        ),
        ("[CORE]\n  WorkTree=/a\n", "/a"),
        ("[core] worktree = /same/line\n", "/same/line"),
        (
            '[core]\n\tworktree = "/with spaces/and # sign"  ; comment\n',
            "/with spaces/and # sign",
        ),
        ("[core]\n\tworktree = /plain   # comment\n", "/plain"),
        ('[core]\n\tworktree = /a\\\\b\\"c\n', '/a\\b"c'),
        ("[core]\n\tworktree = /first\n[core]\n\tworktree = /last\n", "/last"),
        ("[core]\n\tworktree = /split\\\n/over/lines\n", "/split/over/lines"),
        ("[core]\r\n\tworktree = /dos\r\n", "/dos"),
        ("[core]\n\tworktree =\n", ""),
        ("[user]\n\tname = Anna\n[core]\n\tbare = false\n", None),
        ('[remote "origin"]\n\tworktree = /not/of/core\n', None),
        ('[core "sub"]\n\tworktree = /of/a/subsection\n', None),
        (
            "[alias]\n\tx = !f() { \\\n[core] worktree = /in/a/continued/line; }; f\n",
            None,
        ),
        ("", None),
    ],
)
def test_value_is_read_as_git_reads_it(content: str, worktree: str | None) -> None:
    assert core_worktree(content.encode()) == worktree


@pytest.mark.parametrize(
    "content",
    [
        "[include]\n\tpath = other\n[core]\n\tworktree = /a\n",
        '[includeIf "gitdir:/x"]\n\tpath = other\n',
        "[core]\n\tworktree\n",
        "[core]\n\tworktree = /a\\q\n",
        '[core]\n\tworktree = "/not closed\n',
        "[core]\n\t= no key\n",
        "[core]\n\tworktree = /a\n\xff".encode("latin-1").decode("latin-1"),
    ],
)
def test_file_that_cannot_be_read_for_sure_gives_no_value(content: str) -> None:
    """A wrong guess would take the git folder of another project for one's own."""
    with pytest.raises(ValueNotKnown):
        core_worktree(content.encode("latin-1"))
