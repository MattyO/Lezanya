# callgraph

Static analysis of Python source files: parse a directory of `.py` files, find
module-level functions and classes, and print the **call tree** of every root
function — plus HTML and JSON export. A second report, `callgraph files`,
lists every file and the classes, methods and functions it contains.

Roots are the trunks of the trees: functions and methods that no *other* class
calls, i.e. the top-level callers and entry points. A method called only from
within its own class still counts as an entry point; module-level functions
are roots only when nothing calls them. The trees are then built from the
calls each function records.

## Install

```sh
python -m venv env
env/bin/pip install -e ".[test]"
```

This installs the `callgraph` package and a `callgraph` command.

## Command

Running `callgraph` analyzes every `.py` file under the directory where it is
run (default: `.`), ignoring hidden and virtualenv directories (`--all`
includes them):

```console
$ callgraph -d tests/files
📁 tests/files · 5 definitions · 4 roots · 1 explicit connection

▶ Example.takes_params

▶ start
├── ◆ Example.somethingelse
│   ├── ◆ Example.something
│   ├── ◆ Example.takes_params
│   └── ◆ ThingTwo.two
└── ◆ Example.something

▶ ThingThree.baz
└── ◆ ThingTwo.two

▶ ThingThree.start_cycle
└── ◆ ThingThree.call_cycle
    └── ◆ ContainsCycle.zed
        └── ◆ ThingThree.call_cycle  ↻ (cycle → back to ThingThree.call_cycle)

▶ root   ◆ method   ƒ function   ↻ cycle
```

Nodes are marked with icons — `▶` roots, `◆` methods, `ƒ` functions — and
colored (class names in magenta, roots in cyan, cycles in yellow) when the
output is a terminal; `--no-color` drops the colors but keeps the icons.

The HTML export renders the trees as collapsible branches: every node with
calls becomes a foldable row (click it to collapse or expand).

Recursive (mutual) call chains are detected and shown as a loop: the repeated
node is marked `(cycle → back to …)` naming the node it loops back to, and
the tree stops there instead of recursing forever. The same marker appears in
the HTML export.

Options:

| flag              | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `-d, --directory` | directory to analyze (default: current directory)            |
| `-r, --root NAME` | only show trees for this root (repeatable; accepts a plain name like `start` or a dotted `ClassName.method` like `ThingThree.baz`) |
| `-c, --config PATH` | path to an explicit-connections config file (default: `callgraph.json` in the analyzed directory, if present) |
| `-H, --html PATH` | also write an HTML page with the call trees                  |
| `--all`           | include hidden and virtualenv directories                    |
| `--no-color`      | disable colored output                                       |
| `--light`         | render the HTML output with a light theme (dark by default)  |

`python -m callgraph` is equivalent to `callgraph`.

## Files report

`callgraph files` is the second report: instead of the call trees it lists,
file by file, the classes and methods the file contains (plus its module-level
functions) — a plain inventory, no roots and no calls. Each file gets a tree,
shown like the call trees: classes with a collapsible method list and
functions as leaves.

```console
$ callgraph files -d tests/files
📁 tests/files · 2 files · 5 definitions · 8 methods
▶ example.py
├── ◆ ThingTwo
│   └── ◦ two
├── ◆ Example
│   ├── ◦ something
│   ├── ◦ somethingelse
│   └── ◦ takes_params
└── ƒ start

▶ more_examples.py
├── ◆ ThingThree
│   ├── ◦ baz
│   ├── ◦ call_cycle
│   └── ◦ start_cycle
└── ◆ ContainsCycle
    └── ◦ zed

▶ file   ◆ class   ◦ method   ƒ function
```

The HTML export renders the same listing: one tree per file, with each class
as a collapsible row (click it to collapse or expand).

Options:

| flag              | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `-d, --directory` | directory to analyze (default: current directory)            |
| `-H, --html PATH` | also write an HTML page listing the files to PATH            |
| `--all`           | include hidden and virtualenv directories                    |
| `--no-color`      | disable colored output                                       |
| `--light`         | render the HTML output with a light theme (dark by default)  |

Library use:

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
files = callgraph.group_by_file(definitions, 'tests/files')
print(callgraph.count_methods(files))  # 8
callgraph.save_files(files, 'files.html')
callgraph.save_files(files, 'files_light.html', light=True)  # light theme
```

## Diffing: highlight what changed

`callgraph diff` answers "which call trees did my working changes touch?":
it runs `git diff` (by default the working tree — staged + unstaged — versus
`HEAD`; pass a ref like `HEAD~1` or `main` to compare against anything else),
maps the changed lines onto the parsed definitions, lists the changed
functions and methods, then prints the call trees with every changed node
highlighted (reversed text in the terminal, an outline ring in the HTML
export). Untracked `.py` files count as fully changed.

In the HTML export of a diff, every branch starts collapsed except the ones
leading to — and containing — a changed node, so the change stays visible
in context without scrolling past untouched subtrees.

```console
$ callgraph diff
📁 . · 5 definitions · 1 changed

changed functions:
  src/callgraph/tree.py  ◆ Example.somethingelse

▶ start
├── ◆ Example.somethingelse   (highlighted)
...
```

The command accepts the same `-d`, `-r`, `-c`, `-H`, `--all`, `--no-color`
and `--light` flags as the main command. A change inside a method's body is
reported as `ClassName.method`; a change in the class body itself
(attributes, docstring, decorators) is reported under the class's own name,
and highlights every node under it in the trees.

Library use:

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
changes = callgraph.changed_lines()          # {repo-relative path: {lines}}
entries, labels = callgraph.changed_functions(definitions, changes)
```

## Explicit connections

Some calls are impossible to detect through static analysis: metaprogramming
(`getattr` dispatch, dynamic imports, plugin registries) hides call chains
from the AST. A JSON config file lets you declare those connections
explicitly, so they count for root detection and show up in the trees.

A `callgraph.json` in the analyzed directory is picked up automatically;
`--config PATH` points at a file elsewhere. The format maps caller names to
lists of callee names — plain names for module-level functions, dotted
`ClassName.method` names for methods:

```json
{
  "connections": {
    "start": ["Example.something"]
  }
}
```

The example above is what `tests/files/callgraph.json` contains: `start`
reaches `Example.something` through `getattr(Example(), 'something')()`,
which static analysis can't see, so the connection is declared here instead.
Without it, `Example.something` would wrongly show up as an entry point.

Connections with unknown callers or callees are reported as warnings and
skipped; a malformed config file is an error.

Library use:

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
connections = callgraph.load_config('tests/files/callgraph.json')
callgraph.apply_connections(definitions, connections)
print(callgraph.find_roots(definitions))
# => ['Example.takes_params', 'start', 'ThingThree.baz', 'ThingThree.start_cycle']
```

## Library

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
print(callgraph.find_roots(definitions))
# => ['Example.something', 'Example.takes_params', 'start',
#     'ThingThree.baz', 'ThingThree.start_cycle']

tree = callgraph.find_class('start', definitions)
callgraph.save_tree(tree, 'tree_example.html')
callgraph.save_tree(tree, 'tree_example_light.html', light=True)  # light theme
```

## Development

```sh
just test     # run the test suite
just install  # editable install with test extras
just analyze  # run the CLI on the current directory
```
