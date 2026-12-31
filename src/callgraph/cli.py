"""Command-line interface: analyze the Python files in a directory."""
import argparse
import os
import sys

from . import gitdiff
from .analysis import find_definitions_in_directory, find_roots
from .config import ConfigError, apply_connections, find_config, load_config
from .files import count_methods, group_by_file, save_files
from .tree import find_class, save_trees, tree_label


DEFAULT_EXCLUDED_DIRS = {'.git', '.env', 'env', 'venv', '.venv', 'node_modules', '__pycache__'}

ROOT_ICON = '▶'
METHOD_ICON = '◆'
FUNCTION_ICON = 'ƒ'
CYCLE_ICON = '↻'
CLASS_ICON = '◆'
METHOD_DOT = '◦'


def build_parser():
    parser = argparse.ArgumentParser(
        prog='callgraph',
        description='Analyze the Python files in a directory and print the call tree of every root function.',
    )
    parser.add_argument(
        '-d', '--directory', default='.',
        help="directory to analyze (default: the current directory)",
    )
    parser.add_argument(
        '-r', '--root', action='append', metavar='NAME',
        help="only show trees for this root function (repeatable; accepts a plain "
             "name like 'start' or a dotted 'ClassName.method' name)",
    )
    parser.add_argument(
        '-c', '--config', metavar='PATH',
        help="path to a JSON config file declaring explicit connections "
             "(default: callgraph.json in the analyzed directory, if present)",
    )
    parser.add_argument(
        '-H', '--html', metavar='PATH',
        help="also write an HTML page with the call trees to PATH",
    )
    parser.add_argument(
        '--all', action='store_true',
        help="include hidden and virtualenv directories (skipped by default)",
    )
    parser.add_argument(
        '--no-color', action='store_true',
        help="disable colored output",
    )
    parser.add_argument(
        '--light', action='store_true',
        help="render the HTML output with a light theme (dark by default)",
    )
    return parser


def _find_all(directory, include_all):
    """Parse every .py file under directory, skipping virtualenv-like dirs."""
    exclude = None if include_all else DEFAULT_EXCLUDED_DIRS
    return find_definitions_in_directory(directory, strict=False, exclude=exclude)


def _match_roots(roots, wanted):
    matched = []
    for r in roots:
        for w in wanted:
            if r == w or r.endswith('.' + w):
                matched.append(r)
                break
    return matched


def _highlight(markup, node, changed):
    """Wrap a node's label markup when the node is changed (diff mode).

    Reversed video reads as a highlight whatever the terminal palette,
    and never collides with the root/method/function/cycle colors.
    """
    if changed and gitdiff.label_changed(tree_label(node), changed):
        return f"[bold reverse]{markup}[/bold reverse]"
    return markup


def _name_markup(node):
    """Rich markup for a node's name: class part tinted, method plain."""
    label = tree_label(node)
    if node.is_class():
        class_name, _, method_name = label.partition('.')
        return f"[magenta]{class_name}[/magenta][dim].[/dim]{method_name}"
    return label


def _root_markup(node, changed=frozenset()):
    """Label markup for the root of a tree."""
    return _highlight(f"[cyan]{ROOT_ICON}[/cyan] {_name_markup(node)}",
                      node, changed)


def _branch_markup(node, changed=frozenset()):
    """Label markup for a branch node, including any cycle marker."""
    if node.is_class():
        icon = f"[magenta]{METHOD_ICON}[/magenta]"
    else:
        icon = f"[green]{FUNCTION_ICON}[/green]"
    label = f"{icon} {_name_markup(node)}"
    if getattr(node, 'cycle', False):
        target = getattr(node, 'cycle_target', None)
        if target:
            label += f"  [yellow]{CYCLE_ICON} (cycle → back to {target})[/yellow]"
        else:
            label += f"  [yellow]{CYCLE_ICON} (cycle)[/yellow]"
    return _highlight(label, node, changed)


def _render(console, node, changed=frozenset()):
    from rich.tree import Tree

    tree = Tree(_root_markup(node, changed), guide_style="dim")

    def add_branches(parent, current):
        for branch in current.calls:
            child = parent.add(_branch_markup(branch, changed))
            add_branches(child, branch)

    add_branches(tree, node)
    console.print(tree)


def _print_legend(console, diff_mode=False):
    legend = (f"[dim]{ROOT_ICON} root   {METHOD_ICON} method   {FUNCTION_ICON} function   "
              f"{CYCLE_ICON} cycle[/dim]")
    if diff_mode:
        legend += "   [dim][bold reverse] changed [/bold reverse][/dim]"
    console.print(legend)


def _apply_config(definitions, directory, config_path):
    """Load the config and add its explicit connections to the definitions.

    ``config_path`` of ``None`` means auto-detect ``callgraph.json`` in
    ``directory``. Returns ``(count, problems)`` — ``count`` is the number of
    connections applied and ``problems`` a list of warning messages for
    connections naming unknown callers or callees.
    """
    if config_path is None:
        config_path = find_config(directory)
    if config_path is None:
        return 0, []

    connections = load_config(config_path)
    problems = []
    applied = apply_connections(definitions, connections, warn=problems.append)
    return applied, problems


def _render_file_report(console, entry):
    """Render one file's subtree: classes (with their methods) and functions."""
    from rich.markup import escape
    from rich.tree import Tree

    tree = Tree(f"[cyan]{ROOT_ICON}[/cyan] {escape(entry['path'])}",
                guide_style="dim")
    for node in entry['nodes']:
        if node.is_class():
            child = tree.add(f"[magenta]{CLASS_ICON}[/magenta] {escape(node.name)}")
            for method in node.functs:
                child.add(f"[dim]{METHOD_DOT}[/dim] {escape(method.name)}")
        else:
            tree.add(f"[green]{FUNCTION_ICON}[/green] {escape(node.name)}")
    console.print(tree)


def _files_legend(console):
    console.print(
        f"[dim]{ROOT_ICON} file   {CLASS_ICON} class   {METHOD_DOT} method   "
        f"{FUNCTION_ICON} function[/dim]"
    )


def build_files_parser():
    """Parser for ``callgraph files`` — the files report command."""
    parser = argparse.ArgumentParser(
        prog='callgraph files',
        description="List the classes, methods and functions in every "
                    "Python file under a directory, as a tree per file.",
    )
    parser.add_argument(
        '-d', '--directory', default='.',
        help="directory to analyze (default: the current directory)",
    )
    parser.add_argument(
        '-H', '--html', metavar='PATH',
        help="also write an HTML page listing the files to PATH",
    )
    parser.add_argument(
        '--all', action='store_true',
        help="include hidden and virtualenv directories (skipped by default)",
    )
    parser.add_argument(
        '--no-color', action='store_true',
        help="disable colored output",
    )
    parser.add_argument(
        '--light', action='store_true',
        help="render the HTML output with a light theme (dark by default)",
    )
    return parser


def _main_files(args):
    """The ``callgraph files`` command: per-file listing of what each file holds."""
    if not os.path.isdir(args.directory):
        print(f"error: not a directory: {args.directory!r}", file=sys.stderr)
        return 2

    from rich.console import Console
    from rich.markup import escape

    console = Console(no_color=args.no_color, highlight=False)

    definitions = _find_all(args.directory, include_all=args.all)
    files = group_by_file(definitions, args.directory)

    n_defs = sum(len(f['nodes']) for f in files)
    n_methods = count_methods(files)
    header = (f"[cyan]📁 {escape(args.directory)}[/cyan] [dim]·[/dim] {len(files)} file{'s' if len(files) != 1 else ''} "
              f"[dim]·[/dim] {n_defs} definition{'s' if n_defs != 1 else ''} "
              f"[dim]·[/dim] {n_methods} method{'s' if n_methods != 1 else ''}")
    console.print(header)

    if not files:
        console.print("[dim]No files found.[/dim]")
    else:
        for i, entry in enumerate(files):
            if i:
                console.print()
            _render_file_report(console, entry)
        console.print()
        _files_legend(console)

    if args.html:
        save_files(files, args.html, light=args.light)
        console.print(f"HTML written to [cyan]{args.html}[/cyan]")

    return 0


def build_diff_parser():
    """Parser for ``callgraph diff [ref]`` — the changed-trees command."""
    parser = argparse.ArgumentParser(
        prog='callgraph diff',
        description="List the functions changed since a git ref and print the "
                    "call trees with the changed nodes highlighted.",
    )
    parser.add_argument(
        'ref', nargs='?', default=None, metavar='REF',
        help="git ref to compare against (default: uncommitted changes — "
             "staged + unstaged — versus HEAD; untracked .py files always "
             "count as changed)",
    )
    parser.add_argument(
        '-d', '--directory', default='.',
        help="directory to analyze (default: the current directory)",
    )
    parser.add_argument(
        '-r', '--root', action='append', metavar='NAME',
        help="only show trees for this root function (repeatable)",
    )
    parser.add_argument(
        '-c', '--config', metavar='PATH',
        help="path to a JSON config file declaring explicit connections",
    )
    parser.add_argument(
        '-H', '--html', metavar='PATH',
        help="also write an HTML page with the highlighted trees to PATH",
    )
    parser.add_argument(
        '--all', action='store_true',
        help="include hidden and virtualenv directories (skipped by default)",
    )
    parser.add_argument(
        '--no-color', action='store_true',
        help="disable colored output",
    )
    parser.add_argument(
        '--light', action='store_true',
        help="render the HTML output with a light theme (dark by default)",
    )
    return parser


_TYPE_ICON = {'function': FUNCTION_ICON, 'method': METHOD_ICON, 'class': METHOD_ICON}
_TYPE_STYLE = {'function': 'green', 'method': 'magenta', 'class': 'magenta'}


def _main_diff(args):
    """The ``callgraph diff`` command: changed functions + highlighted trees."""
    if not os.path.isdir(args.directory):
        print(f"error: not a directory: {args.directory!r}", file=sys.stderr)
        return 2

    from rich.console import Console

    console = Console(no_color=args.no_color, highlight=False)

    try:
        changes = gitdiff.changed_lines(args.ref, args.directory)
    except gitdiff.GitError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2

    definitions = _find_all(args.directory, include_all=args.all)

    try:
        explicit, config_problems = _apply_config(definitions, args.directory, args.config)
    except ConfigError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2
    for problem in config_problems:
        print(f"warning: {problem}", file=sys.stderr)

    entries, changed_labels = gitdiff.changed_functions(
        definitions, changes, args.directory
    )

    roots = find_roots(definitions)
    if args.root:
        roots = _match_roots(roots, args.root)

    header = (f"[cyan]📁 {args.directory}[/cyan] [dim]·[/dim] {len(definitions)} definitions "
              f"[dim]·[/dim] [bold reverse]{len(entries)} changed[/bold reverse]")
    if explicit:
        header += f" [dim]·[/dim] {explicit} explicit connection{'s' if explicit != 1 else ''}"
    console.print(header)

    if args.root and not roots:
        print("error: no roots matched the given --root name(s)", file=sys.stderr)
        return 2

    if entries:
        console.print(f"[bold]changed function{'s' if len(entries) != 1 else ''}:[/bold]")
        for entry in entries:
            icon = _TYPE_ICON.get(entry['type'], FUNCTION_ICON)
            style = _TYPE_STYLE.get(entry['type'], 'green')
            console.print(
                f"  [dim]{entry['file']}[/dim]  "
                f"[{style}]{icon}[/] {entry['name']}"
            )
    else:
        console.print("[dim]No changed functions.[/dim]")

    trees = []
    for root in roots:
        tree = find_class(root, definitions)
        if tree is None:
            print(f"warning: could not build tree for root {root!r}", file=sys.stderr)
            continue
        trees.append(tree)

    for i, tree in enumerate(trees):
        if i:
            console.print()
        _render(console, tree, changed_labels)

    if trees:
        console.print()
        _print_legend(console, diff_mode=True)

    if args.html:
        save_trees(trees, args.html, light=args.light, changed=changed_labels)
        console.print(f"HTML written to [cyan]{args.html}[/cyan]")

    if not trees:
        console.print("[dim]No call trees found.[/dim]")

    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'files':
        return _main_files(build_files_parser().parse_args(argv[1:]))
    if argv and argv[0] == 'diff':
        return _main_diff(build_diff_parser().parse_args(argv[1:]))

    args = build_parser().parse_args(argv)

    if not os.path.isdir(args.directory):
        print(f"error: not a directory: {args.directory!r}", file=sys.stderr)
        return 2

    from rich.console import Console

    console = Console(no_color=args.no_color, highlight=False)

    definitions = _find_all(args.directory, include_all=args.all)

    try:
        explicit, config_problems = _apply_config(definitions, args.directory, args.config)
    except ConfigError as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 2
    for problem in config_problems:
        print(f"warning: {problem}", file=sys.stderr)

    roots = find_roots(definitions)

    if args.root:
        roots = _match_roots(roots, args.root)

    header = (f"[cyan]📁 {args.directory}[/cyan] [dim]·[/dim] {len(definitions)} definitions "
              f"[dim]·[/dim] {len(roots)} root{'s' if len(roots) != 1 else ''}")
    if explicit:
        header += f" [dim]·[/dim] {explicit} explicit connection{'s' if explicit != 1 else ''}"
    console.print(header)

    if args.root and not roots:
        print("error: no roots matched the given --root name(s)", file=sys.stderr)
        return 2

    trees = []
    for root in roots:
        tree = find_class(root, definitions)
        if tree is None:
            print(f"warning: could not build tree for root {root!r}", file=sys.stderr)
            continue
        trees.append(tree)

    for i, tree in enumerate(trees):
        if i:
            console.print()
        _render(console, tree)

    if trees:
        console.print()
        _print_legend(console)

    if args.html:
        save_trees(trees, args.html, light=args.light)
        console.print(f"HTML written to [cyan]{args.html}[/cyan]")

    if not trees:
        console.print("[dim]No call trees found.[/dim]")

    return 0


if __name__ == '__main__':
    sys.exit(main())
