python := "env/bin/python"

test:
    {{python}} -m unittest discover

setup:
    python -m venv env

