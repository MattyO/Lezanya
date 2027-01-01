"""callgraph — static analysis of Python source files.

Parses Python files to find module-level functions and classes, computes
call trees and writes HTML/JSON reports. It also ships a second report
(:func:`group_by_file` / :func:`save_files`) that lists every file and the
classes, methods and functions it contains.
"""
from .model import cls, funct
from .analysis import (
    calc_info,
    call_names,
    find_definitions,
    find_definitions_in_directory,
    find_roots,
    flatten,
    get_names,
    is_called,
)
from .config import (
    CONFIG_FILENAME,
    ConfigError,
    apply_connections,
    find_config,
    load_config,
)
from .files import count_methods, group_by_file, save_files
from .tree import (
    find_class,
    read_definitions_directory,
    save_definitions,
    save_definitions_json,
    save_tree,
    save_trees,
    tree_label,
)
from .ast_dump import print_ast
from .gitdiff import (
    GitError,
    changed_functions,
    changed_lines,
    label_changed,
    repo_root,
)

__version__ = '0.1.0'

__all__ = [
    'cls',
    'funct',
    'calc_info',
    'call_names',
    'find_definitions',
    'find_definitions_in_directory',
    'find_roots',
    'find_class',
    'flatten',
    'get_names',
    'count_methods',
    'group_by_file',
    'save_files',
    'is_called',
    'print_ast',
    'read_definitions_directory',
    'save_definitions',
    'save_definitions_json',
    'save_tree',
    'save_trees',
    'tree_label',
    'CONFIG_FILENAME',
    'ConfigError',
    'apply_connections',
    'find_config',
    'load_config',
    'GitError',
    'changed_functions',
    'changed_lines',
    'label_changed',
    'repo_root',
]
