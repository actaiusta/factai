"""Values written where a secret will go: they tell nothing, and stay in view."""


def is_placeholder(value: str) -> bool:
    return (
        value == ""
        or value.lower() == "changeme"
        or set(value) in ({"x"}, {"*"})
        or (value.startswith("<") and value.endswith(">"))
        or (value.startswith("${") and value.endswith("}"))
        or (value.startswith("{{") and value.endswith("}}"))
    )
