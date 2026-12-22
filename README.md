```
import analyze
definitions = analyze.find_definitions_in_directory('tests/files')
print(analyze.find_roots(definitions))

$> ['ThingThree.baz', 'start']

tree = analyze.find_class('start', definitions)
analyze.save_tree(tree, "tree_example.html")
```
