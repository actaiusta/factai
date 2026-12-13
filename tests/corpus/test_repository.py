"""Tests of what a repository is, and of the git folder it may name as its own."""

import os
from pathlib import Path
from typing import Any

import pytest

from factai.corpus import (
    Git,
    GitFolderRefusal,
    GitFolderRefused,
    NotARepository,
    RepositoryProblem,
    open_repository,
)


def committed(checkout: Any) -> Any:
    checkout.write("app.py", "x = 1\n")
    checkout.commit()
    return checkout


def refusal_for(checkout: Any) -> GitFolderRefusal:
    with pytest.raises(GitFolderRefused) as refused:
        checkout.repository()
    assert refused.value.root == checkout.root
    return refused.value.refusal


def test_repository_is_known_from_any_folder_inside_it(checkout: Any) -> None:
    revision = committed(checkout).commit()
    inside = checkout.root / "docs" / "guides"
    inside.mkdir(parents=True)

    repository = open_repository(inside, checkout.factai_git)

    assert repository.root == checkout.root
    assert repository.git_common_dir == checkout.root / ".git"
    assert (repository.object_format, repository.revision) == ("sha1", revision)


def test_repository_with_longer_object_names_is_read_with_them(
    new_checkout: Any,
) -> None:
    checkout = new_checkout("--object-format=sha256")
    revision = committed(checkout).commit()

    repository = checkout.repository()

    assert (repository.object_format, repository.revision) == ("sha256", revision)
    assert len(revision) == 64
    assert checkout.index().id == revision


@pytest.mark.parametrize(
    ("prepare", "problem"),
    [
        (lambda checkout: None, RepositoryProblem.NO_COMMIT),
        (
            lambda checkout: os.rename(checkout.root / ".git", checkout.root / "gone"),
            RepositoryProblem.NO_WORK_TREE,
        ),
    ],
)
def test_folder_with_nothing_to_read_is_not_a_repository(
    checkout: Any, prepare: Any, problem: RepositoryProblem
) -> None:
    prepare(checkout)

    with pytest.raises(NotARepository) as refused:
        checkout.repository()

    assert refused.value.problem is problem


def test_repository_without_a_working_folder_is_not_one(
    new_checkout: Any, tmp_path: Path
) -> None:
    source = committed(new_checkout())
    bare = tmp_path / "bare.git"
    source.git("clone", "-q", "--bare", str(source.root), str(bare))

    with pytest.raises(NotARepository) as refused:
        open_repository(bare, source.factai_git)

    assert refused.value.problem is RepositoryProblem.NO_WORK_TREE


def test_machine_without_git_has_no_repository(checkout: Any, tmp_path: Path) -> None:
    empty = tmp_path / "no-programs"
    empty.mkdir()

    with pytest.raises(NotARepository) as refused:
        open_repository(checkout.root, Git({"PATH": str(empty)}))

    assert refused.value.problem is RepositoryProblem.NO_GIT


def test_git_folder_reached_through_a_link_is_refused(new_checkout: Any) -> None:
    """The archive is found from the git folder: this one would be of another project."""
    victim = committed(new_checkout())
    hostile = new_checkout()
    os.rename(hostile.root / ".git", hostile.root / "unused")
    (hostile.root / ".git").symlink_to(victim.root / ".git")

    assert refusal_for(hostile) is GitFolderRefusal.SYMBOLIC_LINK


def test_git_file_that_names_the_folder_of_another_project_is_refused(
    new_checkout: Any,
) -> None:
    victim = committed(new_checkout())
    hostile = new_checkout()
    os.rename(hostile.root / ".git", hostile.root / "unused")
    (hostile.root / ".git").write_text(f"gitdir: {victim.root / '.git'}\n")

    assert refusal_for(hostile) is GitFolderRefusal.DOES_NOT_LEAD_BACK


def test_worktree_shares_the_git_folder_of_its_repository(
    new_checkout: Any, tmp_path: Path
) -> None:
    main = committed(new_checkout())
    main.git("worktree", "add", "-q", str(tmp_path / "second"), "-b", "second")

    repository = open_repository(tmp_path / "second", main.factai_git)

    assert repository.root == tmp_path / "second"
    assert repository.git_common_dir == main.root / ".git"


def test_submodule_has_the_git_folder_its_repository_keeps_for_it(
    new_checkout: Any,
) -> None:
    library = committed(new_checkout())
    main = committed(new_checkout())
    main.git("submodule", "add", "-q", str(library.root), "vendor/library")
    main.commit()

    repository = open_repository(main.root / "vendor" / "library", main.factai_git)

    assert repository.root == main.root / "vendor" / "library"
    assert repository.git_common_dir == (
        main.root / ".git" / "modules" / "vendor" / "library"
    )


def test_git_folder_kept_elsewhere_is_taken_once_it_names_the_repository(
    new_checkout: Any, tmp_path: Path
) -> None:
    """Made with `git init --separate-git-dir`: nothing in that folder leads back."""
    elsewhere = tmp_path / "kept-elsewhere.git"
    checkout = new_checkout(f"--separate-git-dir={elsewhere}")
    committed(checkout)

    assert refusal_for(checkout) is GitFolderRefusal.DOES_NOT_LEAD_BACK

    checkout.git("config", "core.worktree", str(checkout.root))

    assert checkout.repository().git_common_dir == elsewhere


def test_git_folder_that_names_another_repository_is_refused(
    new_checkout: Any, tmp_path: Path
) -> None:
    elsewhere = tmp_path / "kept-elsewhere.git"
    checkout = new_checkout(f"--separate-git-dir={elsewhere}")
    committed(checkout)
    other = tmp_path / "other"
    other.mkdir()
    checkout.git("config", "core.worktree", str(other))
    hostile = tmp_path / "hostile"
    hostile.mkdir()
    (hostile / ".git").write_text(f"gitdir: {elsewhere}\n")

    with pytest.raises((GitFolderRefused, NotARepository)):
        open_repository(hostile, checkout.factai_git)
