"""kirby-campaign is pure code: the campaign's rules, and nothing that stores, serves or fetches.

Rows live in the service that stores them, HTTP in the gateway; this package is handed facts and
answers.
A rule that quietly reads a table, an environment variable or a file is a rule nobody can test in
memory and nobody can find by reading the rules. So the boundary is asserted, not trusted
(modelled on kirby-cost's guard of the same name).

Every check parses the tracked modules of ``kirby_campaign/`` with ``ast``: names are matched
exactly (``kirby_campaign`` is never ``kirby``), and a failure names the file and the line. Each
check below was proven to fail by adding a violating line to a module and watching it named.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Database, web and network libraries. A database layer can be built without sqlalchemy (raw
#: psycopg, sqlite3) and a web layer without fastapi, so the list names the alternatives too.
STORAGE_WEB_NETWORK = frozenset({
    "sqlalchemy", "alembic", "psycopg", "psycopg2", "sqlite3", "pymysql", "redis",
    "fastapi", "starlette", "flask", "django",
    "requests", "httpx", "aiohttp", "urllib", "socket",
})

#: The packages above this one: the seat layer and the service and gateway packages that consume
#: these rules. The dependency runs one way (they import kirby-campaign).
ABOVE = frozenset({
    "kirby_ai", "kirby_campaign_domain", "kirby_campaign_contracts", "kirby_command",
    "codex", "kirby_codex_contracts", "kirby",
})

#: What the package may import at all: the standard library, itself and its two declared engines.
ALLOWED = (frozenset(sys.stdlib_module_names) | {"kirby_campaign", "kirby_combat", "kirby_world"})

#: The runtime dependencies, exactly.
DEPENDENCIES = ["kirby-combat", "kirby-world"]

#: Methods that read or write a file (``Path(...).read_text()`` and friends, ``Path.open``).
FILE_METHODS = frozenset({"read_text", "read_bytes", "write_text", "write_bytes", "open"})


def _tracked_modules() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard",
                          "kirby_campaign"], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.split()
    return [ROOT / p for p in out if p.endswith(".py")]


def _tree(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _where(path: Path, node: ast.AST) -> str:
    return f"{path.relative_to(ROOT)}:{node.lineno}"


def _imports(path: Path) -> Iterator[tuple[str, ast.AST]]:
    """(top-level module, node) for every static and dynamic import. Relative imports are this
    package's own and skipped."""
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0], node
        elif isinstance(node, ast.ImportFrom):
            if not node.level and node.module:
                yield node.module.split(".")[0], node
        elif isinstance(node, ast.Call):
            func = node.func
            dynamic = ((isinstance(func, ast.Attribute) and func.attr == "import_module")
                       or (isinstance(func, ast.Name) and func.id == "__import__"))
            if dynamic and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                yield node.args[0].value.split(".")[0], node


def _offending_imports(banned: frozenset[str]) -> list[str]:
    return [f"{_where(path, node)}: imports {mod!r}"
            for path in _tracked_modules() for mod, node in _imports(path) if mod in banned]


def _environment_and_files(path: Path) -> Iterator[str]:
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
                and node.value.id == "os" and node.attr in {"environ", "getenv", "environb"}:
            yield f"{_where(path, node)}: os.{node.attr}"
        elif isinstance(node, ast.ImportFrom) and node.module == "os" \
                and {a.name for a in node.names} & {"environ", "getenv", "environb"}:
            yield f"{_where(path, node)}: from os import the environment"
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "open":
                yield f"{_where(path, node)}: open(...)"
            elif isinstance(func, ast.Attribute) and func.attr in FILE_METHODS:
                yield f"{_where(path, node)}: .{func.attr}(...)"
    for mod, node in _imports(path):
        if mod == "subprocess":
            yield f"{_where(path, node)}: imports 'subprocess'"


# --------------------------------------------------------------------------- guards of the guard
def test_the_scan_reads_the_package():
    """A ``git ls-files`` that returned nothing would make every check below vacuous."""
    modules = _tracked_modules()
    assert len(modules) > 20, modules
    assert ROOT / "kirby_campaign" / "seating.py" in modules
    assert any(mod == "kirby_combat" for p in modules for mod, _ in _imports(p))


def test_the_allowlist_excludes_something():
    """If ``ALLOWED`` became everything the allowlist check could not fail. (The standard
    library's sqlite3, urllib and socket ARE in it: the storage list is what catches those.)"""
    assert "os" in ALLOWED and "kirby_world" in ALLOWED
    assert not {"sqlalchemy", "requests", "kirby_ai", "kirby"} & ALLOWED


# --------------------------------------------------------------------------- the checks
def test_no_database_web_or_network_library():
    """The campaign's rules store nothing and call nothing: rows are the storing service's, HTTP
    is the gateway's. A storage or network import here is a second service growing inside the
    rules, where no in-memory test can reach it."""
    offenders = _offending_imports(STORAGE_WEB_NETWORK)
    assert not offenders, ("kirby_campaign/ must not store, serve or fetch:\n"
                           + "\n".join(offenders))


def test_nothing_above_this_package_is_imported():
    """kirby-campaign sits below the seat layer, the storing service and the gateway: they call
    these rules. Importing any of them inverts the layering, so a rule would depend on a service's
    rows or a seat's shape (the caller maps its seat controller to ``seating.Controller``, never
    the reverse)."""
    offenders = _offending_imports(ABOVE)
    assert not offenders, ("kirby_campaign/ imports a package that sits above it:\n"
                           + "\n".join(offenders))


def test_only_the_standard_library_itself_and_its_engines():
    """An allowlist catches what the two lists above did not think to name."""
    offenders = [f"{_where(path, node)}: imports {mod!r}"
                 for path in _tracked_modules() for mod, node in _imports(path)
                 if mod not in ALLOWED]
    assert not offenders, ("kirby_campaign/ may import only the standard library, itself, "
                           "kirby_combat and kirby_world:\n" + "\n".join(offenders))


def test_no_environment_file_or_process_access():
    """A rule takes its facts as arguments. Reading ``os.environ``, a file or a subprocess makes
    the answer depend on the machine it runs on (a deployment's value, the no-defaults rule's
    defect), and hides an input no caller can see or state."""
    offenders = [hit for path in _tracked_modules() for hit in _environment_and_files(path)]
    assert not offenders, ("kirby_campaign/ must not read the environment, the filesystem or "
                           "run a process:\n" + "\n".join(offenders))


def test_the_declared_runtime_dependencies_are_the_two_engines():
    """Pin the whole list, so an addition is a deliberate act: the package's only dependencies
    are kirby-combat (a Team becomes a ``Side``) and kirby-world (world records carry its
    places)."""
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    block = re.search(r"^dependencies = \[(.*?)\]", text, re.DOTALL | re.MULTILINE)
    assert block, "could not find the dependencies list in pyproject.toml"
    names = re.findall(r'"([A-Za-z0-9_.-]+)', block.group(1))
    assert names == DEPENDENCIES, names
