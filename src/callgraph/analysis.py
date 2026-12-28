"""Source-code analysis: definitions, call names and roots."""
import ast
import os
import warnings

from .model import cls, funct


def flatten(S):
    if S == []:
        return S
    if isinstance(S[0], list):
        return flatten(S[0]) + flatten(S[1:])
    return S[:1] + flatten(S[1:])


def calc_info(node):
    return {
        'location': (node.lineno, node.col_offset),
        'size': node.end_lineno - node.lineno,
    }


def get_names(node):
    """Collect the names of functions called within the given AST node.

    Only bare-function-name calls and attribute-call names (``self.foo()``,
    ``Class.bar()``) are captured; the result is sorted for determinism.
    """
    names = []

    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            names += [node.func.attr]

    for field in node._fields:
        sub_node = getattr(node, field)

        if isinstance(sub_node, ast.Call):
            if isinstance(sub_node.func, ast.Attribute):
                names += [sub_node.func.attr]

        if hasattr(sub_node, '_fields'):
            names += get_names(sub_node)

        if isinstance(sub_node, list):
            sub_names = [
                get_names(array_node) for array_node in sub_node
                if hasattr(array_node, '_fields')
            ]
            if len(sub_names) > 0:
                names += flatten(sub_names)

    return sorted(set(names))


def find_definitions(filename):
    """Parse one .py file and return every top-level def/class in it."""
    defs = []
    with open(filename, 'r') as example_file:
        nodes = ast.parse(example_file.read()).body

    for node in nodes:
        info = calc_info(node)
        if type(node) == ast.FunctionDef:
            defs.append(funct(node.name, calls=get_names(node), from_file=filename, info=info))

        if type(node) == ast.ClassDef:
            functs = []
            for b in node.body:
                if type(b) == ast.FunctionDef:
                    functs.append(funct(b.name, calls=get_names(b), info=calc_info(b)))
            defs.append(cls(node.name, *functs, from_file=filename, info=info))

    return defs


def find_definitions_in_directory(directory, strict=True, exclude=None):
    """Parse every .py file under ``directory`` (recursively).

    Files are processed in sorted-path order for deterministic results. When
    ``exclude`` is given, directories whose name is in the set (or starts
    with ``'.'``) are skipped. With ``strict=False`` files that fail to
    parse are skipped with a warning instead of raising.
    """
    definitions = []
    paths = []
    for root, dirs, files in os.walk(directory):
        if exclude is not None:
            dirs[:] = [d for d in dirs if not d.startswith('.') and d not in exclude]
        for f in files:
            if f.endswith('.py'):
                paths.append(os.path.join(root, f))

    for path in sorted(paths):
        try:
            definitions += find_definitions(path)
        except (SyntaxError, OSError, ValueError) as ex:
            if strict:
                raise
            warnings.warn(f"Skipping {path}: {ex}")

    return definitions


def call_names(definition):
    try:
        if isinstance(definition, funct):
            return [(None, definition.name)]
        else:
            return [(definition.name, c.name) for c in definition.functs]
    except Exception as ex:
        print(definition)
        raise ex


def _calls_name(calls, name):
    """Whether ``calls`` contains ``name``.

    Matches both plain names and dotted ``ClassName.method`` names (as
    written by an explicit-connections config) by their last segment.
    """
    return any(c == name or c.endswith('.' + name) for c in calls)


def is_called(name, definitions, exclude_class=None):
    """Whether any function in ``definitions`` calls ``name``.

    When ``exclude_class`` is given, calls made by methods of the class with
    that name don't count — used to decide whether a method is called by
    *another* class (a method called only within its own class still counts
    as an entry point).
    """
    for d in definitions:
        if isinstance(d, cls):
            if exclude_class is not None and d.name == exclude_class:
                continue
            for f in d.functs:
                if _calls_name(f.calls, name):
                    return True
        elif isinstance(d, funct):
            if _calls_name(d.calls, name):
                return True

    return False


def find_roots(defintions):
    """Return dotted names of functions that no other class calls.

    Roots are the trunks of the call trees: the top-level callers and entry
    points. A method counts as called only when a function *outside its own
    class* calls it — calls from within its own class don't disqualify it.
    Module-level functions have no class of their own, so any caller
    disqualifies them.
    """
    roots = []

    for definition in defintions:
        for object_name, cname in call_names(definition):
            if not is_called(cname, defintions, exclude_class=object_name):
                roots.append(".".join(filter(lambda x: x is not None, [object_name, cname])))

    return roots
