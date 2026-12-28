"""User-specified explicit connections.

Some calls are impossible to detect through static analysis: metaprogramming
(``getattr`` dispatch, dynamic imports, plugin registries) hides call chains
from the AST. A JSON config file lets the user declare those connections
explicitly so they show up in roots and call trees.

The file is auto-detected as ``callgraph.json`` in the analyzed directory, or
can be passed explicitly with ``--config PATH``. Format::

    {
      "connections": {
        "start": ["Example.something"],
        "Example.somethingelse": ["Plugin.run"]
      }
    }

Keys are caller names — a plain function name (``start``) or a dotted
``ClassName.method`` name. Values are lists of callee names in the same form.
"""
import json
import os
import warnings

from .model import cls, funct

CONFIG_FILENAME = 'callgraph.json'


class ConfigError(Exception):
    """The config file is missing, unreadable or malformed."""


def find_config(directory):
    """Return the path of the auto-detected config in ``directory``, or None."""
    path = os.path.join(directory, CONFIG_FILENAME)
    return path if os.path.isfile(path) else None


def load_config(path):
    """Parse a config file and return its ``connections`` mapping.

    Raises :class:`ConfigError` when the file is missing, not valid JSON, or
    does not have the expected ``{"connections": {caller: [callee, ...]}}``
    shape. An absent ``connections`` key yields an empty mapping.
    """
    try:
        with open(path) as f:
            data = json.load(f)
    except OSError as ex:
        raise ConfigError(f"cannot read config {path!r}: {ex}") from ex
    except json.JSONDecodeError as ex:
        raise ConfigError(f"invalid JSON in config {path!r}: {ex}") from ex

    if not isinstance(data, dict):
        raise ConfigError(f"config {path!r}: top level must be a JSON object")
    connections = data.get('connections', {})
    if not isinstance(connections, dict):
        raise ConfigError(f"config {path!r}: 'connections' must be an object")
    for caller, callees in connections.items():
        if not isinstance(caller, str) or not isinstance(callees, list) \
                or not all(isinstance(c, str) for c in callees):
            raise ConfigError(
                f"config {path!r}: connection {caller!r} must map a caller "
                "name to a list of callee names")
    return connections


def _resolve(name, definitions):
    """Find the definition ``name`` refers to, or None.

    Mirrors :func:`callgraph.find_class`: a dotted ``ClassName.method`` name
    resolves to that method, a plain name to a module-level function or —
    failing that — to the first method with that name.
    """
    if '.' in name:
        class_name, _, method_name = name.partition('.')
        for d in definitions:
            if isinstance(d, cls) and d.name == class_name:
                return d.get_funct(method_name)
        return None
    for d in definitions:
        if isinstance(d, funct) and d.name == name:
            return d
    for d in definitions:
        if isinstance(d, cls):
            found = d.get_funct(name)
            if found is not None:
                return found
    return None


def apply_connections(definitions, connections, warn=None):
    """Add explicitly configured calls to the parsed definitions.

    ``connections`` maps caller names to lists of callee names (see
    :func:`load_config`). Each callee is appended to the caller's ``calls``
    unless it is already listed or is the caller itself. Unknown callers and
    callees are reported through ``warn`` (a callable taking a message string,
    defaulting to :func:`warnings.warn`) and otherwise skipped. Returns the
    number of connections applied.
    """
    if warn is None:
        warn = warnings.warn

    applied = 0
    for caller_name, callee_names in connections.items():
        caller = _resolve(caller_name, definitions)
        if caller is None:
            warn(f"config connection: unknown caller {caller_name!r} — skipped")
            continue
        for callee_name in callee_names:
            callee = _resolve(callee_name, definitions)
            if callee is None:
                warn(f"config connection: unknown callee {callee_name!r} "
                     f"(from {caller_name!r}) — skipped")
                continue
            if callee is caller or callee_name == caller_name:
                # A function never calls itself.
                continue
            if callee_name not in caller.calls:
                caller.calls.append(callee_name)
            applied += 1

    return applied