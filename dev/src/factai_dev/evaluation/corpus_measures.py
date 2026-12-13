"""What is measured on the corpora themselves: the keys along their commits."""

import itertools
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from .corpora import copy_folder, git_environment
from .history import Blobs, document_text, first_parents, tree
from .keys import MEASURED, Counted, Stability, compared

KEYS = "keys.json"
# The commits measured before the revision of each corpus.
COMMITS = 500
_FORMAT = 1


def kept_stability(
    work: Path,
    corpora: Sequence[tuple[str, str]],
    version: str,
    environment: Mapping[str, str],
) -> dict[str, Stability]:
    """Return the stability of the keys of each corpus, measured only when it is not kept.

    What is kept is measured again with another version of factai or another revision.
    """
    path = work / KEYS
    kept = _read(path, version)
    measured: dict[str, Stability] = {}
    for url, revision in corpora:
        earlier = kept.get(url)
        if earlier is not None and earlier[0] == revision:
            measured[url] = earlier[1]
            continue
        copy = copy_folder(url, work)
        if copy is None:
            continue
        measured[url] = _stability(copy, revision, git_environment(environment))
        kept[url] = (revision, measured[url])
        path.write_text(_written(kept, version), encoding="utf-8")
    return measured


def _stability(copy: Path, revision: str, environment: Mapping[str, str]) -> Stability:
    chain = first_parents(copy, revision, COMMITS + 1, environment)
    counted = {form: Counted(0, 0) for form in MEASURED}
    commits = 0
    with Blobs(copy, environment) as blobs:
        trees = {}
        for commit, parent in itertools.pairwise(chain[1:]):
            commits += 1
            for named in (commit, parent):
                if named not in trees:
                    trees[named] = tree(copy, named, environment).files
            after, before = trees[commit], trees[parent]
            for path in sorted(after.keys() & before.keys()):
                if after[path] == before[path]:
                    continue
                child, earlier = (
                    _text(blobs, path, after[path]),
                    _text(blobs, path, before[path]),
                )
                if child is None or earlier is None:
                    continue
                found = compared(path.decode("utf-8"), earlier, child)
                if found is not None:
                    form, one = found
                    total = counted[form]
                    counted[form] = Counted(
                        total.units + one.units, total.changed + one.changed
                    )
            # The tree of a commit is needed once more, as the tree of the next child.
            trees.pop(commit)
    return Stability(commits, counted)


def _text(blobs: Blobs, path: bytes, identifier: str) -> str | None:
    return document_text(path, blobs.read(identifier))


def _read(path: Path, version: str) -> dict[str, tuple[str, Stability]]:
    """Read what was measured with this version; nothing when there is no such file."""
    try:
        read = json.loads(path.read_text(encoding="utf-8"))
        if read["format"] != _FORMAT or read["factai"] != version:
            return {}
        return {
            url: (
                str(one["revision"]),
                Stability(
                    int(one["commits"]),
                    {
                        form: Counted(int(one[form][1]), int(one[form][0]))
                        for form in MEASURED
                    },
                ),
            )
            for url, one in read["corpora"].items()
        }
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return {}


def _written(kept: Mapping[str, tuple[str, Stability]], version: str) -> str:
    return (
        json.dumps(
            {
                "format": _FORMAT,
                "factai": version,
                "corpora": {
                    url: {
                        "revision": revision,
                        "commits": measured.commits,
                        # Changed first, as a share is read: changed of counted.
                        **{
                            form: [
                                measured.counted[form].changed,
                                measured.counted[form].units,
                            ]
                            for form in MEASURED
                        },
                    }
                    for url, (revision, measured) in kept.items()
                },
            },
            indent=2,
        )
        + "\n"
    )
