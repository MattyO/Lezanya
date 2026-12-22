# callgraph

Static analysis of Python source files: parse a directory of `.py` files, find
module-level functions and classes, and print the **call tree** of every root
function — plus HTML and JSON export.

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
$ callgraph
.: 5 definitions, 2 roots
start
└── Example.somethingelse
    ├── Example.something
    ├── Example.takes_params
    └── ThingTwo.two
ThingThree.baz
└── ThingTwo.two
```

Options:

| flag              | meaning                                                      |
|-------------------|--------------------------------------------------------------|
| `-d, --directory` | directory to analyze (default: current directory)            |
| `-r, --root NAME` | only show trees for this root (repeatable; accepts a plain name like `start` or a dotted `ClassName.method` like `ThingThree.baz`) |
| `-H, --html PATH` | also write an HTML page with the call trees                  |
| `--all`           | include hidden and virtualenv directories                    |
| `--no-color`      | disable colored output                                       |

`python -m callgraph` is equivalent to `callgraph`.

## Library

```python
import callgraph

definitions = callgraph.find_definitions_in_directory('tests/files')
print(callgraph.find_roots(definitions))
# => ['start', 'ThingThree.baz']

tree = callgraph.find_class('start', definitions)
callgraph.save_tree(tree, 'tree_example.html')
```

## Development

```sh
just test     # run the test suite
just install  # editable install with test extras
just analyze  # run the CLI on the current directory
```
