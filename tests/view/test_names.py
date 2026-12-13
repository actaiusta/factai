"""How names and places are written in the console."""

from pathlib import Path

import pytest

from factai.view import shortest_names, without_home


@pytest.mark.parametrize(
    ("names", "shown"),
    [
        # Four characters after the prefix at least, as an abbreviation needs.
        (["F-abcd12", "F-0123ff"], ["F-abcd", "F-0123"]),
        # Longer where two names share the start.
        (["F-abcd12", "F-abcd34", "F-0123ff"], ["F-abcd1", "F-abcd3", "F-0123"]),
        (["F-abcdef", "F-abcdea"], ["F-abcdef", "F-abcdea"]),
        # Each kind of name is unique among its own kind.
        (["F-abcd12", "O-abcd12"], ["F-abcd", "O-abcd"]),
    ],
)
def test_name_is_written_with_the_shortest_start_no_other_name_has(
    names: list[str], shown: list[str]
) -> None:
    written = shortest_names(names)

    assert [written[name] for name in names] == shown


@pytest.mark.parametrize(
    ("path", "written"),
    [
        (Path("/home/anna/.local/share/factai"), "~/.local/share/factai"),
        (Path("/home/anna"), "~"),
        (Path("/home/annabel/data"), "/home/annabel/data"),
        (Path("/srv/data"), "/srv/data"),
    ],
)
def test_path_inside_the_home_folder_starts_from_the_tilde(
    path: Path, written: str
) -> None:
    assert without_home(path, Path("/home/anna")) == written
