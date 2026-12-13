"""The packages of factai depend on one another in one direction only."""

import grimp

ROOT = "factai"
DEVELOPER_TOOLS = "factai_dev"

# What each package may import from the others: a whole package, or one module of it.
ADMITTED_IMPORTS: dict[str, frozenset[str]] = {
    "store": frozenset(),
    "config": frozenset(),
    "packs": frozenset(),
    "lenses": frozenset(),
    "corpus": frozenset({"packs", "store", "config"}),
    "providers": frozenset({"config"}),
    # Building the prompt and deciding on a correction need the reply contract and
    # the reading of the reply; anchoring stays out of reach of reading.
    "reading": frozenset(
        {
            "corpus",
            "lenses",
            "providers",
            "store",
            "config",
            "findings.contract",
            "findings.reply",
        }
    ),
    "findings": frozenset({"corpus", "store"}),
    "knowledge": frozenset({"reading", "findings", "corpus", "store"}),
    "view": frozenset({"knowledge", "findings", "reading", "corpus"}),
    "interfaces": frozenset(
        {
            "store",
            "config",
            "packs",
            "lenses",
            "corpus",
            "providers",
            "reading",
            "findings",
            "knowledge",
            "view",
        }
    ),
}


def package_of(module: str) -> str:
    """Return the package of the architecture a module is in; empty for the root."""
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else ""


def is_admitted(importer: str, imported: str) -> bool:
    if package_of(imported) in {"", package_of(importer)}:
        return True
    inside_root = imported.removeprefix(f"{ROOT}.")
    return any(
        inside_root == entry or inside_root.startswith(f"{entry}.")
        for entry in ADMITTED_IMPORTS.get(package_of(importer), frozenset())
    )


def refused_imports(graph: grimp.ImportGraph) -> list[str]:
    """Return one line for each import that the table does not admit."""
    refused = []
    for importer in sorted(graph.modules):
        for imported in sorted(graph.find_modules_directly_imported_by(importer)):
            if not is_admitted(importer, imported):
                details = graph.get_import_details(importer=importer, imported=imported)
                lines = ", ".join(str(detail["line_number"]) for detail in details)
                refused.append(f"{importer} imports {imported} (line {lines})")
    return refused


def test_packages_import_one_another_only_as_the_architecture_admits() -> None:
    graph = grimp.build_graph(ROOT, cache_dir=None)

    assert refused_imports(graph) == []


def test_every_module_is_in_a_package_of_the_architecture() -> None:
    graph = grimp.build_graph(ROOT, cache_dir=None)

    packages = {package_of(module) for module in graph.modules} - {""}

    assert packages
    assert packages <= set(ADMITTED_IMPORTS)


def test_nothing_of_factai_imports_the_tools_for_developers() -> None:
    """They are installed in the development environment only: factai runs without them."""
    graph = grimp.build_graph(ROOT, include_external_packages=True, cache_dir=None)

    # Outside factai, a package is one module of the graph, there only when imported.
    importers = (
        graph.find_modules_that_directly_import(DEVELOPER_TOOLS)
        if DEVELOPER_TOOLS in graph.modules
        else set()
    )

    assert importers == set()


# What each part of the tools for developers may import from the others.
DEVELOPER_PARTS: dict[str, frozenset[str]] = {
    "": frozenset({"program"}),
    "program": frozenset({"replay", "evaluation"}),
    "replay": frozenset({"common"}),
    "evaluation": frozenset({"common"}),
    "common": frozenset(),
}

# Computed on what they are given: they read no file, run no program, keep no state.
COMPUTING_MODULES: dict[str, frozenset[str]] = {
    "factai_dev.replay.differences": frozenset(
        {"collections", "dataclasses", "factai.corpus"}
    ),
    "factai_dev.evaluation.runs": frozenset({"collections", "dataclasses", "json"}),
    "factai_dev.evaluation.measures": frozenset(
        {"collections", "dataclasses", "math", "statistics"}
    ),
    "factai_dev.evaluation.judgments": frozenset(
        {"collections", "dataclasses", "typing", "yaml"}
    ),
    "factai_dev.evaluation.report": frozenset(
        {
            "collections",
            "dataclasses",
            "factai_dev.evaluation.judgments",
            "factai_dev.evaluation.keys",
            "factai_dev.evaluation.measures",
        }
    ),
    # From factai, the computations on a text that indexing makes: no file is read.
    "factai_dev.evaluation.keys": frozenset(
        {
            "collections",
            "dataclasses",
            "factai.corpus.analysis.tasks",
            "factai.corpus.keys",
            "factai.packs",
        }
    ),
    # From factai, the replays it is given: a type, not the reading of an archive.
    "factai_dev.replay.counts": frozenset(
        {
            "collections",
            "dataclasses",
            "enum",
            "factai.knowledge",
            "factai_dev.replay.differences",
        }
    ),
}


def developer_part_of(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else ""


def test_parts_of_the_tools_for_developers_import_one_another_one_way() -> None:
    graph = grimp.build_graph(DEVELOPER_TOOLS, cache_dir=None)

    refused = [
        f"{importer} imports {imported}"
        for importer in sorted(graph.modules)
        for imported in sorted(graph.find_modules_directly_imported_by(importer))
        if developer_part_of(imported) != developer_part_of(importer)
        and developer_part_of(imported)
        not in DEVELOPER_PARTS[developer_part_of(importer)]
    ]

    assert refused == []


def test_computing_modules_of_the_tools_for_developers_import_nothing_with_effects() -> (
    None
):
    graph = grimp.build_graph(
        DEVELOPER_TOOLS, ROOT, include_external_packages=True, cache_dir=None
    )

    imported = {
        module: graph.find_modules_directly_imported_by(module)
        for module in COMPUTING_MODULES
    }

    assert {
        module: sorted(found - COMPUTING_MODULES[module])
        for module, found in imported.items()
    } == {module: [] for module in COMPUTING_MODULES}
