"""Which statements of a Python document are units, and of which subtype."""

import ast

Definition = ast.FunctionDef | ast.AsyncFunctionDef

# The statement `type X = ...` exists from Python 3.12.
_TYPE_STATEMENT: type | None = getattr(ast, "TypeAlias", None)
_PROPERTY = "property"
_PROPERTY_PARTS = frozenset({"setter", "getter", "deleter"})
_OVERLOAD = "overload"
_TYPE_ALIAS = "TypeAlias"
_CALLS_THAT_DECLARE_A_TYPE = frozenset(
    {"TypeVar", "ParamSpec", "TypeVarTuple", "NewType"}
)
_GENERIC_TYPES = frozenset(
    {
        "Union",
        "Optional",
        "Callable",
        "Literal",
        "Annotated",
        "Type",
        "Tuple",
        "Dict",
        "List",
        "Set",
        "FrozenSet",
    }
)


def is_overload(definition: Definition) -> bool:
    """Tell whether a definition only declares one of the signatures of a function."""
    return any(_final_name(one) == _OVERLOAD for one in definition.decorator_list)


def is_part_of_a_property(definition: Definition) -> bool:
    """Tell whether a definition reads, writes or deletes a property."""
    return any(_is_property_decorator(one) for one in definition.decorator_list)


def assigned_name(statement: ast.stmt) -> ast.Name | None:
    """Return the name a statement assigns, if it assigns exactly one."""
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
        target: ast.expr = statement.targets[0]
    elif isinstance(statement, ast.AnnAssign):
        target = statement.target
    elif _is_type_statement(statement):
        target = getattr(statement, "name")  # noqa: B009 - unknown to Python 3.11
    else:
        return None
    return target if isinstance(target, ast.Name) else None


def subtype_of_assignment(statement: ast.stmt, name: str) -> str:
    """Return what an assignment to one name declares, by how the rest of the code uses it."""
    value = getattr(statement, "value", None)
    if isinstance(value, ast.Lambda):
        return "function"
    if _is_type_statement(statement) or _declares_a_type(statement, value):
        return "alias"
    # Underscores and digits have no case: `_MAX_2` is all upper case, `_` is not.
    return "constant" if name.isupper() else "variable"


def _is_type_statement(statement: ast.stmt) -> bool:
    return _TYPE_STATEMENT is not None and isinstance(statement, _TYPE_STATEMENT)


def _declares_a_type(statement: ast.stmt, value: ast.expr | None) -> bool:
    if (
        isinstance(statement, ast.AnnAssign)
        and _final_name(statement.annotation) == _TYPE_ALIAS
    ):
        return True
    if isinstance(value, ast.Call):
        return _final_name(value.func) in _CALLS_THAT_DECLARE_A_TYPE
    if isinstance(value, ast.Subscript):
        return _final_name(value.value) in _GENERIC_TYPES
    return False


def _is_property_decorator(decorator: ast.expr) -> bool:
    if isinstance(decorator, ast.Name):
        return decorator.id == _PROPERTY
    return (
        isinstance(decorator, ast.Attribute)
        and decorator.attr in _PROPERTY_PARTS
        and isinstance(decorator.value, ast.Name)
    )


def _final_name(expression: ast.expr) -> str | None:
    """Return the last name of `a.b.c`, or the name itself."""
    if isinstance(expression, ast.Name):
        return expression.id
    if isinstance(expression, ast.Attribute):
        return expression.attr
    return None
