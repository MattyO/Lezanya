"""AST dump helper (used to render a rich tree of a file's AST)."""
import ast


def print_ast(node, tree, field_name=None):
    """Add ``node``'s structure to a ``rich.tree.Tree`` object.

    Recursively walks the node's children and adds them as nested branches.
    """
    node_name = getattr(node, 'name', str(node))
    if field_name is None:
        field_name = ""
    else:
        field_name += ':'

    this_node = tree.add(f'{field_name}{node_name}:{type(node)}')

    for field in node._fields:
        sub_field = getattr(node, field)

        if sub_field is None:
            pass

        elif isinstance(sub_field, list):
            if len(sub_field) > 0:
                collection_node = this_node.add(field)
            else:
                continue

            for n in sub_field:
                print_ast(n, collection_node, field_name=None)

        elif not isinstance(sub_field, ast.AST):
            this_node.add(f"{sub_field}:{type(sub_field)}")

        else:
            print_ast(sub_field, this_node, field_name=field)
