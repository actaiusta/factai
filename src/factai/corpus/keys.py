"""The key of a unit: the name that stays the same while lines are added above it."""

_SOURCE = "main"
_NAME_SEPARATOR = "::"


def root_key(path: str) -> str:
    return f"{_SOURCE}:{path}"


def unit_key(path: str, name: str | None) -> str:
    """Return the key of a unit of a document; the root has no name."""
    if name is None:
        return root_key(path)
    return f"{_SOURCE}:{path}{_NAME_SEPARATOR}{name}"


def path_of(key: str) -> str | None:
    """Return the path of the document a key names, or None if it is not a key.

    No path contains the separator: what precedes the first one is the path.
    """
    source, colon, rest = key.partition(":")
    if source != _SOURCE or not colon:
        return None
    return rest.partition(_NAME_SEPARATOR)[0]


def without_source(key: str) -> str:
    """Return a key as the console writes it: from its path, without the source."""
    return key.removeprefix(f"{_SOURCE}:")


def abbreviates(written: str, key: str) -> bool:
    """Tell whether a text is a short way to write a key: a tail that starts at a part."""
    if not written or not key.endswith(written):
        return False
    return len(key) - len(written) in _starts_of_parts(key)


def tails(key: str) -> set[str]:
    """Return every way to write a key by its end: its tails from a boundary after its start."""
    return {key[start:] for start in _starts_of_parts(key) if 0 < start < len(key)}


def _starts_of_parts(key: str) -> set[int]:
    """Return where a part of a key starts: the source, a folder, the name, a part of it."""
    starts = {0}
    source, colon, rest = key.partition(":")
    if not colon:
        return starts
    path, separator, name = rest.partition(_NAME_SEPARATOR)
    at = len(source) + 1
    starts.add(at)
    starts.update(at + index + 1 for index, char in enumerate(path) if char == "/")
    if not separator:
        return starts
    at += len(path) + len(_NAME_SEPARATOR)
    starts.add(at)
    # A dot separates two parts of a name unless it is inside brackets: a label, or
    # a name written between quotes. There a backslash takes the next character.
    closing = None
    index = 0
    while index < len(name):
        if closing is not None:
            if name[index] == "\\":
                index += 2
                continue
            if name.startswith(closing, index):
                index += len(closing)
                closing = None
                continue
        elif name.startswith('["', index):
            closing = '"]'
            index += 2
            continue
        elif name[index] == "[":
            closing = "]"
        elif name[index] == ".":
            starts.add(at + index + 1)
        index += 1
    return starts
