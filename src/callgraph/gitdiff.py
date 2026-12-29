"""Git-diff integration: which functions did the working tree change?

The ``callgraph diff`` command builds on two steps:

1. :func:`changed_lines` runs ``git diff`` and maps every changed file to
   the set of *new-side* line numbers it touches. By default that is the
   working tree (staged + unstaged) against ``HEAD``; a ref argument
   compares against any base instead. Untracked ``.py`` files count as
   fully changed — herd-style workflows leave new files uncommitted, and
   ``git diff`` alone would never see them.
2. :func:`changed_functions` maps those lines onto the parsed
   definitions: a function or method changed when any changed line falls
   inside its ``def`` span (``info['location']`` + ``info['size']``, as
   recorded by :func:`callgraph.analysis.calc_info`). A class whose body
   changed outside every method (attributes, docstring, decorators) is
   reported as a class-level change under the class's own name.

File matching is by real path, so the analyzed directory, the repo root
and symlinks all line up: ``from_file`` values are resolved against the
process cwd (they were built from the ``--directory`` argument) and git
paths against the repo root.
"""
import os
import re
import subprocess
from pathlib import Path

# ``@@ -old_start[,old_count] +new_start[,new_count] @@`` — only the new
# side matters; a missing count means one line.
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class GitError(Exception):
    """A git command failed (or the directory is not a git repository)."""


def _git(args, directory):
    """Run ``git args`` with *directory* as cwd; return stdout as text."""
    try:
        proc = subprocess.run(
            ["git", *args], cwd=str(directory),
            capture_output=True, text=True,
        )
    except OSError as ex:
        raise GitError(f"could not run git: {ex}") from ex
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"git {' '.join(args)} failed"
        if "not a git repository" in detail:
            raise GitError(f"not a git repository: {detail}")
        raise GitError(detail)
    return proc.stdout


def repo_root(directory="."):
    """Absolute path of the repository root containing *directory*."""
    return _git(["rev-parse", "--show-toplevel"], directory).strip()


def _parse_diff(text):
    """Unified-diff text → ``{repo-relative path: set(new-side lines)}``.

    Only ``+++`` (new-side) paths and hunk headers are read. Pure-deletion
    hunks (``+start,0``) have no new-side lines of their own; the lines
    around the gap (``start - 1`` and ``start``) are marked instead, so a
    deletion still lands inside the function that lost the lines. Files
    removed from the index (``+++ /dev/null``) contribute nothing.
    """
    changes = {}
    current = None
    for line in text.splitlines():
        if line.startswith("+++ "):
            target = line[4:].strip()
            if target == "/dev/null":
                current = None
            else:
                current = target[2:] if target.startswith("b/") else target
                changes.setdefault(current, set())
        elif current is None:
            continue
        elif line.startswith("@@"):
            match = _HUNK_RE.match(line)
            if match is None:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            if count == 0:
                changes[current].add(max(start - 1, 1))
                changes[current].add(start)
            else:
                changes[current].update(range(start, start + count))
    return {path: lines for path, lines in changes.items() if lines}


def _untracked_py_lines(root):
    """``{repo-relative path: set(all lines)}`` for untracked ``.py`` files.

    A new file's whole content is new, so every line counts as changed.
    Unreadable files are skipped, never fatal.
    """
    listing = _git(["ls-files", "--others", "--exclude-standard"], root)
    result = {}
    for rel in listing.splitlines():
        if not rel.endswith(".py"):
            continue
        try:
            raw = (Path(root) / rel).read_bytes()
        except OSError:
            continue
        lines = raw.count(b"\n") + (1 if raw and not raw.endswith(b"\n") else 0)
        result[rel] = set(range(1, max(lines, 1)))
    return result


def changed_lines(ref=None, directory="."):
    """Changed new-side lines per file → ``{repo-relative path: set[int]}``.

    With no *ref*: the working tree (staged + unstaged) against ``HEAD``.
    With *ref*: the working tree against that ref (e.g. ``HEAD~1``,
    ``main``). Untracked ``.py`` files are included as fully changed.
    Raises :class:`GitError` when *directory* is not in a repository.
    """
    root = repo_root(directory)
    args = ["diff", "--no-color", "-U0"]
    args.append(ref if ref else "HEAD")
    changes = _parse_diff(_git(args, root))
    for rel, lines in _untracked_py_lines(root).items():
        changes.setdefault(rel, set()).update(lines)
    return {rel: lines for rel, lines in changes.items() if lines}


def _span(definition):
    """ ``(start, end)`` line span of a definition, or ``None``.

    ``info`` carries ``location`` (start line, column) and ``size`` (the
    definition's ``end_lineno - lineno``), so the span is inclusive on
    both ends: ``[start, start + size]``.
    """
    info = definition.info or {}
    location = info.get("location")
    if not location:
        return None
    start = location[0]
    return (start, start + (info.get("size") or 0))


def _intersects(span, lines):
    return span is not None and any(span[0] <= line <= span[1] for line in lines)


def _key(path):
    """Realpath key so symlinked checkout paths still match."""
    return os.path.realpath(path)


def changed_functions(definitions, changes, directory="."):
    """Map changed lines onto definitions → ``(entries, labels)``.

    *changes* is what :func:`changed_lines` returns (keys are
    repo-root-relative). *directory* locates the repository root used to
    resolve those keys against the definitions' ``from_file`` paths.

    ``entries`` is a list of ``{"file", "name", "type"}`` dicts in
    definition order — ``type`` is ``"function"``, ``"method"`` or
    ``"class"``, and ``name`` is the dotted tree label (``main``,
    ``Example.somethingelse``, ``Example``). ``labels`` is the set of
    those names, for highlighting tree nodes.
    """
    root = repo_root(directory)
    by_realpath = {}
    for rel, lines in changes.items():
        by_realpath[_key(os.path.join(root, rel))] = (rel, lines)

    entries = []
    seen = set()

    def record(file, name, kind):
        if (file, name) not in seen:
            seen.add((file, name))
            entries.append({"file": file, "name": name, "type": kind})

    for definition in definitions:
        match = by_realpath.get(_key(definition.from_file))
        if match is None:
            continue
        rel, lines = match
        if definition.is_class():
            method_spans = []
            for method in definition.functs:
                span = _span(method)
                if span:
                    method_spans.append(span)
                if _intersects(span, lines):
                    record(rel, f"{definition.name}.{method.name}", "method")
            class_span = _span(definition)
            if class_span is None:
                continue
            # Class-level change: a changed line inside the class body
            # that no method span covers (attributes, docstring, ...).
            class_lines = {
                line for line in lines
                if class_span[0] <= line <= class_span[1]
            }
            uncovered = {
                line for line in class_lines
                if not any(span[0] <= line <= span[1] for span in method_spans)
            }
            if uncovered:
                record(rel, definition.name, "class")
        elif _intersects(_span(definition), lines):
            record(rel, definition.name, "function")

    return entries, {entry["name"] for entry in entries}


def label_changed(label, changed):
    """Whether a tree *label* is highlighted by the changed set.

    Exact match, or the label sits under a changed class (``Example``
    changed → ``Example.somethingelse`` highlights too).
    """
    return any(
        label == name or label.startswith(name + ".") for name in changed
    )
