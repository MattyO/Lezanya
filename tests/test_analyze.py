import ast
import unittest
import pathlib
import os
import json

import callgraph as analyze
from callgraph import funct, cls

class AnalyseTest(unittest.TestCase):
    def test_function_equality(self):
        self.assertTrue(funct('test') == funct('test'))

    def test_function_not_equal(self):
        self.assertFalse(funct('test') ==  funct('not test'))

    def test_class_funcaiton_names(self):
        self.assertEqual(cls("Test", funct("one"), funct('two')).function_names(), ['one', 'two'])


    def test_class_equality(self):
        self.assertTrue(cls('ThingTwo') == cls('ThingTwo'))

    def test_class_not_equal(self):
        self.assertFalse(cls('ThingOne') == cls('ThingTwo'))

    def test_class_equality_with_function(self):
        self.assertTrue(cls('ThingTwo', funct('one')) == cls('ThingTwo', funct('one')))

    def test_class_equality_with_functions(self):
        self.assertTrue(cls('ThingTwo', funct('one'), funct('two')) == cls('ThingTwo', funct('one'), funct('two')))

    def test_function_in(self):
        self.assertIn(funct('test'), [funct('test')])

    def test_find_definitions_in_directory(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        self.assertIn(funct('start'), definitions)
        self.assertIn(cls('Example', funct('something'), funct('somethingelse'), funct('takes_params')), definitions)
        self.assertIn(cls('ThingThree', funct('baz'), funct('call_cycle'), funct('start_cycle')), definitions)


    def test_find_definitions(self):
        definitions = analyze.find_definitions('tests/files/example.py')

        self.assertIn(funct('start'), definitions)
        self.assertIn(cls('ThingTwo', funct('two')), definitions)
        self.assertIn(cls('Example', funct('something'), funct('somethingelse'), funct('takes_params')), definitions)

    def test_find_definitions_calls(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        e_def = next(d for d in definitions if isinstance(d, cls) and d.name == 'Example')

        somethingelse_funct = next(f for f in e_def.functs if f.name == 'somethingelse')
        self.assertIn('two', somethingelse_funct.calls)
        self.assertIn('something', somethingelse_funct.calls)
        self.assertIn('takes_params', somethingelse_funct.calls)

    def test_get_names(self):
        example_file = open("tests/files/example.py", 'r')
        nodes = ast.parse(example_file.read()).body
        example_file.close()

        self.assertEqual(analyze.get_names(nodes[0].body[0]), [] )

    def test_get_name_not_blank(self):
        example_file = open("tests/files/example.py", 'r')
        nodes = ast.parse(example_file.read()).body
        example_file.close()

        self.assertIn('two', analyze.get_names(nodes[1].body[2]))
        self.assertIn('something', analyze.get_names(nodes[1].body[2]))
        self.assertIn('takes_params', analyze.get_names(nodes[1].body[2]))

    def test_get_name_is_not_recursive(self):
        example_file = open("tests/files/example.py", 'r')
        nodes = ast.parse(example_file.read()).body
        example_file.close()

        self.assertIn('somethingelse', analyze.get_names(nodes[2]))


    def test_get_funct_name(self):
        self.assertEqual(cls("Example", funct('testtest')).get_funct('testtest'), funct('testtest'))
        self.assertEqual(cls("Example", funct('testtest')).get_funct('nothere'), None)

    def test_find_class(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        self.assertEqual(cls('Example', funct('somethingelse')), analyze.find_class('somethingelse', definitions))

    def test_find_class_return_none_when_no_match(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        self.assertEqual(None, analyze.find_class('notafunction', definitions))

    def test_find_class_returns_functions(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        self.assertEqual(funct('start'), analyze.find_class('start', definitions))

    def test_find_class_follows_function_class_calls(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        found_funct = analyze.find_class('start', definitions)

        self.assertEqual(found_funct.name, 'start')
        self.assertEqual(len(found_funct.calls), 1)
        self.assertEqual(found_funct.calls[0], cls('Example', funct('somethingelse')))

    def test_find_class_is_recursive(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        found_class = analyze.find_class('somethingelse', definitions)
        self.assertEqual(len(found_class.calls), 3)
        self.assertIn(cls('ThingTwo', funct('two')), found_class.calls)
        self.assertIn(cls('Example', funct('something')), found_class.calls)
        self.assertIn(cls('Example', funct('takes_params')), found_class.calls)


    def test_calls_link_to_their_parent(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        found_class = analyze.find_class('somethingelse', definitions)
        self.assertEqual(cls('Example', funct('somethingelse')), found_class.calls[0].parent)

    def test_ancestors(self):
        definitions = analyze.find_definitions('tests/files/example.py')
        found_class = analyze.find_class('start', definitions)
        somethingelse = next(
            c for c in found_class.calls
            if isinstance(c, cls) and c.name == 'Example'
        )
        two_node = next(
            c for c in somethingelse.calls
            if isinstance(c, cls) and c.name == 'ThingTwo'
        )
        ancestors = two_node.ancestors()
        self.assertEqual(ancestors[0], funct('start'))
        self.assertEqual(ancestors[1], cls('Example', funct('somethingelse')))
        self.assertEqual(ancestors[2], cls("ThingTwo", funct("two")))


    def test_cycles_short_circit(self):
        definitions = analyze.find_definitions('tests/files/more_examples.py')
        found_class = analyze.find_class('zed', definitions)
        self.assertEqual(len(found_class.calls), 1)
        self.assertEqual(cls('ThingThree', funct('call_cycle')), found_class.calls[0])
        self.assertTrue(found_class.calls[0].calls[0].cycle)
        self.assertEqual(cls("ContainsCycle", funct('zed')), found_class.calls[0].calls[0])
        self.assertEqual([], found_class.calls[0].calls[0].calls)

    def test_cycle_target_names_the_loop_back(self):
        definitions = analyze.find_definitions('tests/files/more_examples.py')
        # Rooted at zed, the loop comes back around to zed itself.
        found_class = analyze.find_class('zed', definitions)
        loop_node = found_class.calls[0].calls[0]
        self.assertTrue(loop_node.cycle)
        self.assertEqual('ContainsCycle.zed', loop_node.cycle_target)

        # Rooted at start_cycle, the loop comes back to call_cycle.
        found_class = analyze.find_class('start_cycle', definitions)
        loop_node = found_class.calls[0].calls[0].calls[0]
        self.assertTrue(loop_node.cycle)
        self.assertEqual('ThingThree.call_cycle', loop_node.cycle_target)

    def test_cycle_reachable_from_a_root(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        self.assertIn('ThingThree.start_cycle', analyze.find_roots(definitions))

        found_class = analyze.find_class('start_cycle', definitions)
        self.assertEqual('ThingThree.start_cycle', analyze.tree_label(found_class))

        call_cycle = found_class.calls[0]
        self.assertEqual('ThingThree.call_cycle', analyze.tree_label(call_cycle))
        zed = call_cycle.calls[0]
        self.assertEqual('ContainsCycle.zed', analyze.tree_label(zed))

        loop_node = zed.calls[0]
        self.assertTrue(loop_node.cycle)
        self.assertEqual('ThingThree.call_cycle', loop_node.cycle_target)
        self.assertEqual([], loop_node.calls)

    def test_create_definitions_files(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            test_files_name = os.path.join(tmpdir, 'def_file.html')

            definitions = analyze.find_definitions_in_directory('tests/files')
            analyze.save_definitions(definitions, test_files_name)

            doc = lxml.etree.fromstring(pathlib.Path(test_files_name).read_text())
            results = doc.cssselect('div.class_def h2')
            example_element_h2 = next(filter(lambda r: r.text == "Example", results), None)

            self.assertEqual(example_element_h2.text, "Example")

            method_list_elements = example_element_h2.getparent().cssselect("ul li")
            method_list_elements_text = [m.text for m in method_list_elements]

            self.assertIn('something', method_list_elements_text)
            self.assertIn('somethingelse', method_list_elements_text)

            self.assertTrue(os.path.exists(test_files_name))

    def test_create_graph_file(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            test_files_name = os.path.join(tmpdir, 'tree_file.html')

            definitions = analyze.find_definitions_in_directory('tests/files')
            tree = analyze.find_class('start', definitions)
            analyze.save_tree(tree, test_files_name)

            doc = lxml.etree.fromstring(pathlib.Path(test_files_name).read_text())
            first_call_h2_element = doc.cssselect('div.class_def h2')
            self.assertEqual(first_call_h2_element[0].text.strip(), "start")
            second_call_h3_element = first_call_h2_element[0].getparent().cssselect("div.calls h3")
            self.assertEqual(second_call_h3_element[0].text.strip(), 'Example.somethingelse')
            # Branches with calls are collapsible: the heading sits in a
            # summary inside a details, and the child nodes live in the
            # div.calls sibling of that summary.
            somethingelse_details = second_call_h3_element[0].getparent().getparent()
            self.assertEqual(somethingelse_details.tag, 'details')
            third_call_h3_elements = somethingelse_details.cssselect("div.calls h3")
            third_call_h3_texts = [h3.text.strip() for h3 in third_call_h3_elements]
            self.assertIn('ThingTwo.two', third_call_h3_texts)

            self.assertTrue(os.path.exists(test_files_name))

    def test_save_tree_light_option(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            definitions = analyze.find_definitions_in_directory('tests/files')
            tree = analyze.find_class('start', definitions)

            light_path = os.path.join(tmpdir, 'tree_light.html')
            analyze.save_tree(tree, light_path, light=True)
            doc = lxml.etree.fromstring(pathlib.Path(light_path).read_text())
            self.assertEqual(doc.cssselect('body')[0].get('class'), 'light')

            dark_path = os.path.join(tmpdir, 'tree_dark.html')
            analyze.save_tree(tree, dark_path)
            doc = lxml.etree.fromstring(pathlib.Path(dark_path).read_text())
            self.assertIsNone(doc.cssselect('body')[0].get('class'))

    def test_save_trees_light_option(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            definitions = analyze.find_definitions_in_directory('tests/files')
            trees = [analyze.find_class(root, definitions)
                     for root in analyze.find_roots(definitions)]

            light_path = os.path.join(tmpdir, 'trees_light.html')
            analyze.save_trees(trees, light_path, light=True)
            doc = lxml.etree.fromstring(pathlib.Path(light_path).read_text())
            self.assertEqual(doc.cssselect('body')[0].get('class'), 'light')

    def _mock_tree(self):
        """A hand-built tree, no parsing needed:

        main
        ├── Middle.go ── Leaf.work
        ├── Side.run ── Side.aux
        └── helper
        """
        leaf_work = cls('Leaf', funct('work'))
        middle_go = cls('Middle', funct('go'))
        middle_go.set_calls([leaf_work])
        side_aux = cls('Side', funct('aux'))
        side_run = cls('Side', funct('run'))
        side_run.set_calls([side_aux])
        helper = funct('helper')
        main = funct('main')
        main.set_calls([middle_go, side_run, helper])
        return main

    def test_branches_are_collapsible(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'tree.html')
            analyze.save_tree(self._mock_tree(), path)
            doc = lxml.etree.fromstring(pathlib.Path(path).read_text())

            # Branches with calls become details elements, open by default.
            details = doc.cssselect('details')
            self.assertEqual(len(details), 2)
            self.assertTrue(all(d.get('open') == 'open' for d in details))
            self.assertTrue(all(d.cssselect('summary h3') for d in details))

            # Leaves without calls stay plain headings.
            self.assertEqual(
                [h3.text for h3 in doc.cssselect('h3')],
                ['Middle.go', 'Leaf.work', 'Side.run', 'Side.aux', 'helper'],
            )

    def test_diff_collapses_every_branch_but_the_changed_one(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'diff.html')
            analyze.save_tree(self._mock_tree(), path, changed={'Middle.go'})
            doc = lxml.etree.fromstring(pathlib.Path(path).read_text())

            # Everything collapses except the branch containing the change.
            open_labels = [d.cssselect('summary h3')[0].text
                           for d in doc.cssselect('details[open]')]
            self.assertEqual(open_labels, ['Middle.go'])
            collapsed_labels = [d.cssselect('summary h3')[0].text
                                for d in doc.cssselect('details:not([open])')]
            self.assertEqual(collapsed_labels, ['Side.run'])

            # The changed node keeps its highlight; the untouched branch
            # does not.
            self.assertEqual(
                [h3.text for h3 in doc.cssselect('h3.changed')], ['Middle.go'],
            )

    def test_diff_expands_the_whole_branch_under_a_changed_class(self):
        import tempfile
        import lxml.etree
        import cssselect
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'diff.html')
            # A class-level change highlights every node under the class...
            analyze.save_tree(self._mock_tree(), path, changed={'Middle'})
            doc = lxml.etree.fromstring(pathlib.Path(path).read_text())

            self.assertEqual(
                [h3.text for h3 in doc.cssselect('h3.changed')], ['Middle.go'],
            )
            # ...and expands its whole branch, leaving others collapsed.
            open_labels = [d.cssselect('summary h3')[0].text
                           for d in doc.cssselect('details[open]')]
            self.assertEqual(open_labels, ['Middle.go'])

    def test_create_large_tree_example(self):
        import lxml.etree
        import cssselect

        assets_path = os.path.join('tests', 'assets', 'tree_example.html')

        definitions = analyze.find_definitions_in_directory('tests/large_files')
        roots = analyze.find_roots(definitions)
        self.assertIn('main', roots)
        # Methods called only from within their own class are entry points.
        self.assertIn('Pipeline.prepare', roots)
        self.assertIn('Storage.read', roots)
        # Methods called from another class are not roots.
        self.assertNotIn('Pipeline.run', roots)
        self.assertNotIn('Formatter.compose', roots)

        tree = analyze.find_class('main', definitions)

        def count_nodes(node):
            return 1 + sum(count_nodes(child) for child in node.calls)

        small_definitions = analyze.find_definitions_in_directory('tests/files')
        small_tree = analyze.find_class('start', small_definitions)
        self.assertGreater(count_nodes(tree), count_nodes(small_tree))

        analyze.save_tree(tree, assets_path)
        self.assertTrue(os.path.exists(assets_path))

        doc = lxml.etree.fromstring(pathlib.Path(assets_path).read_text())
        root_element = doc.cssselect('div.class_def h2')
        self.assertEqual(root_element[0].text.strip(), 'main')

        branch_texts = [h3.text.strip() for h3 in doc.cssselect('div.class_def h3')]
        self.assertEqual(len(branch_texts), count_nodes(tree) - 1)
        for expected in ['Pipeline.run', 'Formatter.compose',
                         'Validator.validate_all', 'Storage.open_connection']:
            self.assertIn(expected, branch_texts)

    def test_class_to_dict(self):
        self.assertEqual(
            cls('testclass', funct('foo', calls=['one']), funct('bar'), from_file='testfile.py').to_dict(),
            {   'name':'testclass',
                'type': 'class',
                'from_file': 'testfile.py',
                 'info': {},
                'functions': [
                    {'name':'foo', 'type':'function', 'calls': ['one'], 'from_file': None, 'info': {} },

                    {'name':'bar', 'type':'function', 'calls': [], 'from_file': None, 'info': {}}
                ]
            }
        )
    def test_funct_to_dict(self):
        self.assertEqual(
            funct('testfunct', calls=['one', 'foo', 'bar'], from_file='testfile.py').to_dict(),
            {'name':'testfunct', 'type':'function', 'calls': ['one', 'foo', 'bar'], 'from_file':'testfile.py', 'info': {}}
        )

    def test_write_definitions_to_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            test_files_name = os.path.join(tmpdir, 'definitions.def')
            definitions = analyze.find_definitions_in_directory('tests/files')
            analyze.save_definitions_json(definitions, test_files_name)

            def_json = json.loads(pathlib.Path(test_files_name).read_text())

            self.assertEqual(
                sorted(i['name'] for i in def_json),
                sorted(['ThingTwo', 'Example', 'start', 'ThingThree', 'ContainsCycle'])
            )

    def test_read_defs_from_files(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            test_files_name = os.path.join(tmpdir, 'definitions.def')
            definitions = analyze.find_definitions_in_directory('tests/files')
            analyze.save_definitions_json(definitions, test_files_name)
            hydrated_defs = analyze.read_definitions_directory(tmpdir)

            self.assertEqual(hydrated_defs, definitions)

    def test_find_roots(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        self.assertTrue('start' in analyze.find_roots(definitions))

    def test_find_roots_treat_same_class_calls_as_entry_points(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        roots = analyze.find_roots(definitions)
        # 'something' and 'takes_params' are called only by Example.somethingelse —
        # the same class — so they stay entry points.
        self.assertIn('Example.something', roots)
        self.assertIn('Example.takes_params', roots)
        # 'somethingelse' is called by start, a module-level function: not a root.
        self.assertNotIn('Example.somethingelse', roots)
        # 'two' and 'zed' are called by other classes: not roots.
        self.assertNotIn('ThingTwo.two', roots)
        self.assertNotIn('ContainsCycle.zed', roots)
        # 'call_cycle' is called within ThingThree but also by ContainsCycle.zed:
        # another class calls it, so it is not a root.
        self.assertNotIn('ThingThree.call_cycle', roots)
        self.assertEqual(roots, ['Example.something', 'Example.takes_params', 'start',
                                 'ThingThree.baz', 'ThingThree.start_cycle'])

    def test_is_called_can_exclude_a_class(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        # 'something' is called only by Example.somethingelse — the same class.
        self.assertTrue(analyze.is_called('something', definitions))
        self.assertFalse(analyze.is_called('something', definitions, exclude_class='Example'))
        # 'two' is also called by ThingThree.baz — a different class.
        self.assertTrue(analyze.is_called('two', definitions, exclude_class='Example'))

    #def test_find_orphans(self):
    #    definitions = analyze.find_definitions_in_directory('tests/files')
    #    self.assertEqual(analyze.find_orphans(definitions), ['Exampe.something'])


    def test_call_names(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        thing_two = next(d for d in definitions if isinstance(d, cls) and d.name == 'ThingTwo')
        start_funct = next(d for d in definitions if isinstance(d, funct) and d.name == 'start')
        self.assertEqual(analyze.call_names(thing_two), [('ThingTwo', 'two')])
        self.assertEqual(analyze.call_names(start_funct), [(None, 'start')])

    def test_is_called(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        self.assertTrue(analyze.is_called('two', definitions))
        self.assertTrue(analyze.is_called('somethingelse', definitions))
        self.assertFalse(analyze.is_called('start', definitions))
        self.assertFalse(analyze.is_called('notafuncation', definitions))






