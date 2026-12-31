import contextlib
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

import callgraph as analyze
from callgraph.files import count_methods, group_by_file, save_files
from callgraph.cli import main


class GroupByFileTest(unittest.TestCase):
    def test_groups_definitions_by_file(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')

        # tests/files holds example.py and more_examples.py (__init__.py is empty).
        self.assertEqual(
            [f['path'] for f in files],
            ['example.py', 'more_examples.py']
        )

        example = next(f for f in files if f['path'] == 'example.py')
        classes = [node.name for node in example['nodes'] if node.is_class()]
        functions = [node.name for node in example['nodes'] if not node.is_class()]
        self.assertEqual(classes, ['ThingTwo', 'Example'])
        self.assertEqual(functions, ['start'])

        more_examples = next(f for f in files if f['path'] == 'more_examples.py')
        classes = [node.name for node in more_examples['nodes'] if node.is_class()]
        self.assertEqual(classes, ['ThingThree', 'ContainsCycle'])

    def test_nodes_keep_source_order(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        example = next(
            f for f in group_by_file(definitions, 'tests/files')
            if f['path'] == 'example.py'
        )
        # ThingTwo and Example are classes, then start — in file order.
        self.assertEqual(
            [node.name for node in example['nodes']],
            ['ThingTwo', 'Example', 'start']
        )
        example_class = example['nodes'][1]
        self.assertEqual(
            [m.name for m in example_class.functs],
            ['something', 'somethingelse', 'takes_params']
        )

    def test_paths_are_relative_to_the_directory(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')
        for f in files:
            self.assertNotIn(os.sep, f['path'])
            self.assertTrue(f['path'].endswith('.py'))

    def test_definitions_without_a_file_are_skipped(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        definitions.append(analyze.funct('hand_made'))
        files = group_by_file(definitions, 'tests/files')
        all_nodes = [node.name for f in files for node in f['nodes']]
        self.assertNotIn('hand_made', all_nodes)

    def test_count_methods(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')
        # two + Example (3) + ThingThree (3) + ContainsCycle (1)
        self.assertEqual(count_methods(files), 8)

    def test_save_files_writes_html(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'files.html')
            save_files(files, path)

            with open(path) as f:
                html = f.read()
            self.assertIn('<title>Files</title>', html)
            self.assertIn('example.py', html)
            self.assertIn('more_examples.py', html)
            self.assertIn('Example', html)
            self.assertIn('somethingelse', html)
            self.assertIn('start', html)

    def test_save_files_creates_parent_directories(self):
        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'nested', 'dir', 'files.html')
            save_files(files, path)
            self.assertTrue(os.path.exists(path))


class FilesCommandTest(unittest.TestCase):
    def _run(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_lists_files_classes_methods_and_functions(self):
        code, out = self._run(['files', '--no-color', '--directory', 'tests/files'])
        self.assertEqual(code, 0)
        self.assertIn('2 files', out)
        self.assertIn('5 definitions', out)
        self.assertIn('8 methods', out)
        self.assertIn('example.py', out)
        self.assertIn('more_examples.py', out)
        self.assertIn('ThingTwo', out)
        self.assertIn('Example', out)
        self.assertIn('somethingelse', out)
        self.assertIn('baz', out)
        self.assertIn('start', out)

    def test_empty_init_module_is_not_listed(self):
        code, out = self._run(['files', '--no-color', '--directory', 'tests/files'])
        self.assertEqual(code, 0)
        self.assertNotIn('__init__.py', out)

    def test_virtualenv_directories_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'real.py'), 'w') as f:
                f.write('class Real:\n    def work(self):\n        return 1\n')
            os.makedirs(os.path.join(tmpdir, 'env'))
            with open(os.path.join(tmpdir, 'env', 'fake.py'), 'w') as f:
                f.write('class Fake:\n    def fake(self):\n        return 2\n')

            code, out = self._run(['files', '--no-color', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('real.py', out)
            self.assertNotIn('fake.py', out)

            code, out = self._run(['files', '--no-color', '--all', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('fake.py', out)

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            code, out = self._run(['files', '--no-color', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('No files found', out)

    def test_missing_directory_errors(self):
        code, _ = self._run(['files', '--directory', 'does/not/exist'])
        self.assertEqual(code, 2)

    def test_html_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'files.html')
            code, out = self._run(['files', '--no-color', '--directory', 'tests/files',
                                   '--html', path])
            self.assertEqual(code, 0)
            self.assertIn('HTML written', out)
            with open(path) as f:
                html = f.read()
            self.assertIn('<title>Files</title>', html)
            self.assertIn('example.py', html)
            self.assertIn('Example', html)
            self.assertIn('somethingelse', html)
            self.assertIn('start', html)

    def test_html_output_is_dark_by_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'files.html')
            code, _ = self._run(['files', '--no-color', '--directory', 'tests/files',
                                 '--html', path])
            self.assertEqual(code, 0)
            with open(path) as f:
                html = f.read()
            self.assertIn('<body>', html)
            self.assertNotIn('<body class="light">', html)

    def test_html_output_light_theme(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'files.html')
            code, _ = self._run(['files', '--no-color', '--directory', 'tests/files',
                                 '--html', path, '--light'])
            self.assertEqual(code, 0)
            with open(path) as f:
                html = f.read()
            self.assertIn('<body class="light">', html)
            self.assertIn('example.py', html)

    def test_html_is_written_even_without_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'files.html')
            code, _ = self._run(['files', '--no-color', '--directory', tmpdir,
                                 '--html', path])
            self.assertEqual(code, 0)
            with open(path) as f:
                html = f.read()
            self.assertIn('<title>Files</title>', html)

    def test_broken_file_is_skipped_with_warning(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'good.py'), 'w') as f:
                f.write('class Good:\n    def work(self):\n        return 1\n')
            with open(os.path.join(tmpdir, 'bad.py'), 'w') as f:
                f.write('def bad_function(:\n    pass\n')

            with contextlib.redirect_stderr(io.StringIO()):
                code, out = self._run(['files', '--no-color', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('good.py', out)
            self.assertIn('Good', out)


class FilesExampleAssetTest(unittest.TestCase):
    """Writes the files report example to tests/assets for eyeballing."""

    def test_files_example_html(self):
        import pathlib
        import lxml.etree
        import cssselect

        assets_path = os.path.join('tests', 'assets', 'files_example.html')

        definitions = analyze.find_definitions_in_directory('tests/files')
        files = group_by_file(definitions, 'tests/files')
        save_files(files, assets_path)

        self.assertTrue(os.path.exists(assets_path))
        doc = lxml.etree.fromstring(pathlib.Path(assets_path).read_text())

        # One tree per file, in report order.
        trees = [(h2.text, t) for t in doc.cssselect('div.class_def.tree')
                 for h2 in t.cssselect('h2')]
        self.assertEqual([name for name, _ in trees],
                         ['example.py', 'more_examples.py'])

        # Classes render as open collapsible rows listing their methods.
        example = trees[0][1]
        class_labels = [summary.cssselect('h3.file-class')[0].text
                        for summary in example.cssselect('details summary')]
        self.assertEqual(class_labels, ['ThingTwo', 'Example'])
        self.assertEqual(
            [h3.text for h3 in example.cssselect('details h3.file-method')],
            ['two', 'something', 'somethingelse', 'takes_params']
        )
        # Module-level functions render as plain leaves.
        self.assertEqual(
            [h3.text for h3 in example.cssselect('h3.fn')],
            ['start']
        )

        more_examples = trees[1][1]
        class_labels = [summary.cssselect('h3.file-class')[0].text
                        for summary in more_examples.cssselect('details summary')]
        self.assertEqual(class_labels, ['ThingThree', 'ContainsCycle'])
        self.assertEqual(
            [h3.text for h3 in more_examples.cssselect('details h3.file-method')],
            ['baz', 'call_cycle', 'start_cycle', 'zed']
        )

        # Normal (non-diff) mode starts every class row expanded.
        self.assertEqual(doc.cssselect('details:not([open])'), [])


if __name__ == '__main__':
    unittest.main()
