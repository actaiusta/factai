"""Tests of the folders of the archive: only folders the user alone controls are used."""

import os
import stat
from pathlib import Path

import pytest

from factai.store import ArchiveFolderRefused, FolderRefusal
from factai.store.folders import OwnedFolder, open_archive_folder
from factai.store.location import archive_id

GIT_COMMON_DIR = Path("/home/anna/project/.git")
# The folders factai creates under the data folder, from the outermost to the archive.
CHAIN = ("factai", "corpora", archive_id(GIT_COMMON_DIR))
DEPTHS = range(len(CHAIN))


@pytest.fixture
def data_home(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


def open_archive(data_home: Path, user_id: int | None = None) -> OwnedFolder:
    return open_archive_folder(
        GIT_COMMON_DIR,
        environment={"XDG_DATA_HOME": str(data_home)},
        home=Path("/nonexistent"),
        user_id=os.getuid() if user_id is None else user_id,
    )


def prepare(data_home: Path, depth: int) -> Path:
    """Create the first ``depth`` folders of the chain; return the path of the next one."""
    folder = data_home
    for name in CHAIN[:depth]:
        folder = folder / name
        folder.mkdir()
        folder.chmod(0o700)
    return folder / CHAIN[depth]


def mode_of(folder: Path) -> int:
    return stat.S_IMODE(folder.stat().st_mode)


def test_archive_folder_is_opened_under_factai_corpora_in_the_data_folder(
    data_home: Path,
) -> None:
    with open_archive(data_home) as folder:
        assert folder.path == data_home.joinpath(*CHAIN)
        assert os.path.samestat(os.fstat(folder.descriptor), folder.path.stat())


@pytest.mark.parametrize("umask", [0o000, 0o002, 0o022])
def test_new_folders_are_for_the_user_alone_whatever_the_umask(
    data_home: Path, umask: int
) -> None:
    previous = os.umask(umask)
    try:
        with open_archive(data_home) as folder, folder.subfolder("blobs") as blobs:
            created = [blobs.path, *list(blobs.path.parents)[:3]]
    finally:
        os.umask(previous)

    assert [mode_of(folder) for folder in created] == [0o700] * 4


def test_missing_data_folder_is_created_for_the_user_alone(tmp_path: Path) -> None:
    data_home = tmp_path / "home" / "share"

    with open_archive(data_home):
        pass

    assert mode_of(data_home) == 0o700


def test_data_folder_may_be_a_link_and_writable_by_the_group(tmp_path: Path) -> None:
    """The data folder is the user's choice, and other applications create it this way."""
    real = tmp_path / "real"
    real.mkdir()
    real.chmod(0o775)
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)

    with open_archive(link) as folder:
        assert os.path.samestat(
            os.fstat(folder.descriptor), real.joinpath(*CHAIN).stat()
        )


def test_existing_folders_that_others_can_only_read_are_accepted(
    data_home: Path,
) -> None:
    archive = prepare(data_home, len(CHAIN) - 1)
    archive.mkdir()
    for folder in (archive, archive.parent, archive.parent.parent):
        folder.chmod(0o755)

    with open_archive(data_home) as folder:
        assert os.path.samestat(os.fstat(folder.descriptor), archive.stat())


@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("target_exists", [True, False])
def test_symbolic_link_in_place_of_a_folder_is_refused_and_not_followed(
    tmp_path: Path, data_home: Path, depth: int, target_exists: bool
) -> None:
    target = tmp_path / "elsewhere"
    if target_exists:
        target.mkdir(mode=0o700)
    refused = prepare(data_home, depth)
    refused.symlink_to(target, target_is_directory=True)

    with pytest.raises(ArchiveFolderRefused) as caught:
        open_archive(data_home)

    assert (caught.value.folder, caught.value.refusal) == (
        refused,
        FolderRefusal.SYMBOLIC_LINK,
    )
    assert not target.exists() or list(target.iterdir()) == []


@pytest.mark.parametrize("depth", DEPTHS)
def test_file_in_place_of_a_folder_is_refused(data_home: Path, depth: int) -> None:
    refused = prepare(data_home, depth)
    refused.write_bytes(b"")

    with pytest.raises(ArchiveFolderRefused) as caught:
        open_archive(data_home)

    assert (caught.value.folder, caught.value.refusal) == (
        refused,
        FolderRefusal.NOT_A_FOLDER,
    )


@pytest.mark.parametrize("depth", DEPTHS)
@pytest.mark.parametrize("mode", [0o720, 0o702])
def test_folder_that_group_or_others_can_write_is_refused_and_left_empty(
    data_home: Path, depth: int, mode: int
) -> None:
    refused = prepare(data_home, depth)
    refused.mkdir()
    refused.chmod(mode)

    with pytest.raises(ArchiveFolderRefused) as caught:
        open_archive(data_home)

    assert (caught.value.folder, caught.value.refusal) == (
        refused,
        FolderRefusal.GROUP_OR_OTHERS_CAN_WRITE,
    )
    assert list(refused.iterdir()) == []


@pytest.mark.parametrize("mode", [0o700, 0o000])
def test_folder_of_another_user_is_refused_even_when_it_cannot_be_opened(
    data_home: Path, mode: int
) -> None:
    """With 0o000 a user who is not root cannot open the folder to look at its owner."""
    refused = prepare(data_home, 0)
    refused.mkdir()
    refused.chmod(mode)

    try:
        with pytest.raises(ArchiveFolderRefused) as caught:
            open_archive(data_home, user_id=os.getuid() + 1)
    finally:
        refused.chmod(0o700)

    assert (caught.value.folder, caught.value.refusal) == (
        refused,
        FolderRefusal.OTHER_OWNER,
    )


def test_folder_put_at_the_same_path_after_the_check_is_not_the_one_used(
    data_home: Path,
) -> None:
    with open_archive(data_home) as folder:
        original = folder.path.with_name("original")
        folder.path.rename(original)
        folder.path.mkdir()

        os.close(
            os.open("marker", os.O_CREAT | os.O_WRONLY, 0o600, dir_fd=folder.descriptor)
        )

        assert [entry.name for entry in original.iterdir()] == ["marker"]
        assert list(folder.path.iterdir()) == []


def test_folder_swapped_while_it_is_being_opened_is_never_used(
    tmp_path: Path, data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whoever can write in the data folder can swap a folder between two system calls."""
    planted = tmp_path / "planted"
    planted.mkdir(mode=0o700)
    system_open = os.open

    def open_then_swap(
        path: str, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
    ) -> int:
        descriptor = system_open(path, flags, mode, dir_fd=dir_fd)
        if path == CHAIN[0]:
            (data_home / path).rename(data_home / "original")
            (data_home / path).symlink_to(planted, target_is_directory=True)
        return descriptor

    monkeypatch.setattr(os, "open", open_then_swap)

    with open_archive(data_home) as folder:
        original = data_home.joinpath("original", *CHAIN[1:])
        assert os.path.samestat(os.fstat(folder.descriptor), original.stat())
    assert list(planted.iterdir()) == []


def test_subfolder_of_the_archive_that_is_a_link_is_refused(
    tmp_path: Path, data_home: Path
) -> None:
    """An archive prepared by someone else may point its folders outside itself."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    with open_archive(data_home) as folder:
        (folder.path / "blobs").symlink_to(elsewhere, target_is_directory=True)

        with pytest.raises(ArchiveFolderRefused) as caught:
            folder.subfolder("blobs")

    assert (caught.value.folder, caught.value.refusal) == (
        data_home.joinpath(*CHAIN, "blobs"),
        FolderRefusal.SYMBOLIC_LINK,
    )


@pytest.mark.parametrize("name", ["", ".", "..", "../corpora", "blobs/3f", "a\0b"])
def test_subfolder_name_that_could_leave_the_folder_is_refused(
    data_home: Path, name: str
) -> None:
    with open_archive(data_home) as folder, pytest.raises(ValueError, match="name"):
        folder.subfolder(name)


def test_closing_twice_does_not_close_a_descriptor_opened_in_between(
    data_home: Path,
) -> None:
    """The system reuses descriptor numbers: a second close could hit someone else's file."""
    folder = open_archive(data_home)
    folder.close()
    reused = os.open(data_home, os.O_RDONLY)
    try:
        folder.close()

        assert os.fstat(reused)
    finally:
        os.close(reused)


def test_closed_folder_does_not_open_subfolders_in_the_working_directory(
    tmp_path: Path, data_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a descriptor the system resolves names from the working directory."""
    working_directory = tmp_path / "repository"
    working_directory.mkdir()
    monkeypatch.chdir(working_directory)
    folder = open_archive(data_home)
    folder.close()

    with pytest.raises(ValueError, match="closed"):
        folder.subfolder("blobs")

    assert list(working_directory.iterdir()) == []
