"""Call-tree construction and HTML/JSON export."""
import json
import os
import pathlib

from jinja2 import Environment, PackageLoader, select_autoescape

from . import gitdiff
from .model import cls, funct


def find_class(name, defintions, parent=None):
    """Build the tree of calls below ``name``.

    ``name`` may be a plain function name (``'start'``) or a dotted
    ``'ClassName.method'`` name (as produced by ``find_roots``). Returns a
    ``funct`` for module-level functions and a ``cls`` wrapping the method
    for methods. Returns ``None`` when nothing matches.

    A call chain that loops back into one of its ancestors is cut short:
    the repeated node gets ``cycle`` set and ``cycle_target`` naming the
    node it loops back to, and its own calls are not expanded.
    """
    function_name = name
    found_class = None

    if '.' in name:
        class_name, _, method_name = name.partition('.')
        found_class = next(
            (c for c in defintions if isinstance(c, cls) and c.name == class_name),
            None,
        )
        if found_class is None or method_name not in found_class.function_names():
            return None
        function_name = method_name
    else:
        found_class = next(
            (c for c in defintions if function_name in c.function_names()),
            None,
        )

    if found_class is None:
        return None

    if isinstance(found_class, cls):
        found_return = cls(found_class.name, funct(function_name))
    else:
        found_return = funct(function_name)

    if parent is None:
        calls = [
            find_class(fname, defintions, found_return)
            for fname in found_class.get_funct(function_name).calls
        ]
        calls = list(filter(lambda i: i is not None, calls))
        found_return.set_calls(calls)
    else:
        if found_return in parent.ancestors():
            found_return.cycle = True
            loop_back = next(
                a for a in parent.ancestors() if a == found_return
            )
            found_return.cycle_target = tree_label(loop_back)
        else:
            found_return.parent = parent
            calls = [
                find_class(fname, defintions, found_return)
                for fname in found_class.get_funct(function_name).calls
            ]
            calls = list(filter(lambda i: i is not None, calls))
            found_return.set_calls(calls)

    return found_return


def ensure_parent_dir(path):
    """Create the parent directory of ``path`` if it doesn't exist."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _environment():
    return Environment(
        loader=PackageLoader('callgraph', 'templates'),
        autoescape=select_autoescape(['html']),
    )


def save_definitions_json(defintions, path):
    ensure_parent_dir(path)
    with open(path, 'w') as f:
        f.write(json.dumps([d.to_dict() for d in defintions]))


def read_definitions_directory(directory):
    definitions = []
    for root, dirs, files in os.walk(directory):
        for f in files:
            if f.endswith('.def'):
                def_json = json.loads(pathlib.Path(os.path.join(root, f)).read_text())
                for d in def_json:
                    if d['type'] == 'function':
                        definitions.append(funct.from_dict(d))
                    if d['type'] == 'class':
                        definitions.append(cls.from_dict(d))

    return definitions


def save_definitions(defintions, path):
    ensure_parent_dir(path)
    template = _environment().get_template('class_defs.html')
    with open(path, 'w') as f:
        f.write(template.render(defintions=defintions))


def _changed_matcher(changed):
    """Jinja callable: whether a tree label is highlighted as changed.

    ``None``/empty *changed* yields a matcher that matches nothing, so
    templates can call it unconditionally once ``changed`` was passed.
    """
    names = set(changed or ())
    return lambda label: gitdiff.label_changed(label, names)


def _expanded_matcher(changed):
    """Jinja callable: whether a branch node starts expanded in diff mode.

    Diff mode collapses every branch except the path leading to a changed
    node and the changed node's own branch, so the change is visible in
    context without scrolling past untouched subtrees. A node counts as
    changed when its label — or any ancestor's — matches the changed set
    (``node.ancestors()`` includes the node itself).
    """
    names = set(changed or ())

    def expanded(node):
        return any(
            gitdiff.label_changed(tree_label(ancestor), names)
            for ancestor in node.ancestors()
        )

    return expanded


def save_tree(tree, path, light=False, changed=None):
    """Write ``tree`` as an HTML page; ``light`` renders the light theme.

    ``changed`` is a set of tree labels (``main``, ``Example.method``, a
    bare ``ClassName``) whose nodes get the ``changed`` highlight. Branches
    are collapsible; with *changed* the page collapses every branch except
    the ones leading to — and containing — a changed node.
    """
    ensure_parent_dir(path)
    template = _environment().get_template('call_tree.html')
    context = {"tree": tree, "light": light}
    if changed is not None:
        context["is_changed"] = _changed_matcher(changed)
        context["is_expanded"] = _expanded_matcher(changed)
    with open(path, 'w') as f:
        f.write(template.render(**context))


def tree_label(node):
    """Human-readable label for a tree node."""
    if node.is_function():
        return node.name
    if node.functs:
        return f"{node.name}.{node.functs[0].name}"
    return node.name


def save_trees(trees, path, light=False, changed=None):
    """Write every ``tree`` as one HTML page; ``light`` renders the light theme.

    ``changed`` highlights tree nodes as in :func:`save_tree` and collapses
    every branch except the ones leading to — and containing — a changed
    node.
    """
    ensure_parent_dir(path)
    template = _environment().get_template('call_trees.html')
    context = {"trees": trees, "light": light}
    if changed is not None:
        context["is_changed"] = _changed_matcher(changed)
        context["is_expanded"] = _expanded_matcher(changed)
    with open(path, 'w') as f:
        f.write(template.render(**context))
