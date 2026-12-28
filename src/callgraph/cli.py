"""Command-line interface: analyze the Python files in a directory."""
import argparse
import os
import sys

from .analysis import find_definitions_in_directory, find_roots
from .tree import find_class, save_trees, tree_label


DEFAULT_EXCLUDED_DIRS = {'.git', '.env', 'env', 'venv', '.venv', 'node_modules', '__pycache__'}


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


def _render(console, node):
    from rich.tree import Tree

    tree = Tree(tree_label(node), guide_style="dim")

    def add_branches(parent, current):
        for branch in current.calls:
            label = tree_label(branch)
            if getattr(branch, 'cycle', False):
                target = getattr(branch, 'cycle_target', None)
                if target:
                    label += f"  (cycle → back to {target})"
                else:
                    label += "  (cycle)"
            node = parent.add(label)
            add_branches(node, branch)

    add_branches(tree, node)
    console.print(tree)


def main(argv=None):
    args = build_parser().parse_args(argv)

    if not os.path.isdir(args.directory):
        print(f"error: not a directory: {args.directory!r}", file=sys.stderr)
        return 2

    from rich.console import Console

    console = Console(no_color=args.no_color)

    definitions = _find_all(args.directory, include_all=args.all)
    roots = find_roots(definitions)

    if args.root:
        roots = _match_roots(roots, args.root)

    console.print(f"[bold]{args.directory}[/bold]: {len(definitions)} definitions, "
                  f"{len(roots)} root{'s' if len(roots) != 1 else ''}")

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

    for tree in trees:
        _render(console, tree)

    if args.html:
        save_trees(trees, args.html)
        console.print(f"HTML written to [bold]{args.html}[/bold]")

    if not trees:
        console.print("[dim]No call trees found.[/dim]")

    return 0


if __name__ == '__main__':
    sys.exit(main())
