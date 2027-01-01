"""Files report: list each file and the classes, methods and functions it contains.

This is the second report, alongside the call trees. It is a plain listing —
no roots, no calls — of what every file under the analyzed directory holds:
classes with their methods, and module-level functions, grouped by file.
"""
import os

from .tree import _environment, ensure_parent_dir


def group_by_file(definitions, directory='.'):
    """Group parsed definitions by the file they were parsed from.

    Returns a list of ``{'path', 'nodes'}`` dicts — one per file that holds
    at least one definition — in first-appearance order. ``path`` is the
    file's path relative to *directory*; ``nodes`` holds the top-level
    classes and functions in the order they appear in the file, each as a
    ``cls`` or ``funct``.

    Definitions with no ``from_file`` (e.g. one-off model objects built by
    hand) are skipped.
    """
    files = []
    index = {}
    for d in definitions:
        if not d.from_file:
            continue
        rel = os.path.relpath(d.from_file, directory)
        if rel not in index:
            index[rel] = len(files)
            files.append({'path': rel, 'nodes': []})
        files[index[rel]]['nodes'].append(d)
    return files


def count_methods(files):
    """Number of methods across every class in *files*."""
    return sum(
        len(node.functs)
        for f in files
        for node in f['nodes']
        if node.is_class()
    )


def save_files(files, path, light=False):
    """Write the files report as an HTML page; ``light`` renders the light theme."""
    ensure_parent_dir(path)
    template = _environment().get_template('files.html')
    with open(path, 'w') as f:
        f.write(template.render(files=files, light=light))
