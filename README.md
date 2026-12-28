# callgraph

Static analysis of Python source files: parse a directory of `.py` files, find
module-level functions and classes, and print the **call tree** of every root
function — plus HTML and JSON export.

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
📁 tests/files · 5 definitions · 5 roots

▶ Example.something

▶ Example.takes_params

▶ start
└── ◆ Example.somethingelse
    ├── ◆ Example.something
    ├── ◆ Example.takes_params
    └── ◆ ThingTwo.two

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

Recursive (mutual) call chains are detected and shown as a loop: the repeated
node is marked `(cycle → back to …)` naming the node it loops back to, and
the tree stops there instead of recursing forever. The same marker appears in
the HTML export.

Options:

| flag              | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `-d, --directory` | directory to analyze (default: current directory)            |
| `-r, --root NAME` | only show trees for this root (repeatable; accepts a plain name like `start` or a dotted `ClassName.method` like `ThingThree.baz`) |
| `-H, --html PATH` | also write an HTML page with the call trees                  |
| `--all`           | include hidden and virtualenv directories                    |
| `--no-color`      | disable colored output                                       |
| `--dark`          | render the HTML output with a dark theme (light by default)  |

`python -m callgraph` is equivalent to `callgraph`.

## Library

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
print(callgraph.find_roots(definitions))
# => ['Example.something', 'Example.takes_params', 'start',
#     'ThingThree.baz', 'ThingThree.start_cycle']

tree = callgraph.find_class('start', definitions)
callgraph.save_tree(tree, 'tree_example.html')
callgraph.save_tree(tree, 'tree_example_dark.html', dark=True)  # dark theme
```

## Development

```sh
just test     # run the test suite
just install  # editable install with test extras
just analyze  # run the CLI on the current directory
```
