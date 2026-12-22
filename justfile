python := "env/bin/python"

test:
    {{python}} -m unittest discover

setup:
    python -m venv env
    {{python}} -m pip install -e ".[test]"

install:
    {{python}} -m pip install -e ".[test]"

analyze:
    {{python}} -m callgraph
