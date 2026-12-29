import contextlib
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from callgraph.cli import main


class CliTest(unittest.TestCase):
    def _run(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_main_analyzes_directory(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files'])
        self.assertEqual(code, 0)
        self.assertIn('5 definitions', out)
        self.assertIn('start', out)
        self.assertIn('Example.somethingelse', out)

    def test_cycle_is_shown_as_a_loop(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files'])
        self.assertEqual(code, 0)
        self.assertIn('ThingThree.start_cycle', out)
        self.assertIn('ThingThree.call_cycle', out)
        self.assertIn('ContainsCycle.zed', out)
        self.assertIn('(cycle → back to ThingThree.call_cycle)', out)

    def test_root_filter_accepts_plain_and_dotted_names(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files',
                               '--root', 'start'])
        self.assertEqual(code, 0)
        self.assertIn('start', out)
        self.assertNotIn('ThingThree.baz', out)

        code, out = self._run(['--no-color', '--directory', 'tests/files',
                               '--root', 'ThingThree.baz'])
        self.assertEqual(code, 0)
        self.assertIn('ThingThree.baz', out)
        self.assertNotIn('start', out.split('5 definitions')[-1])

    def test_root_filter_matches_method_name(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files',
                               '--root', 'baz'])
        self.assertEqual(code, 0)
        self.assertIn('ThingThree.baz', out)

    def test_root_filter_with_no_match(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files',
                               '--root', 'notafunction'])
        self.assertEqual(code, 2)

    def test_missing_directory_errors(self):
        code, _ = self._run(['--directory', 'does/not/exist'])
        self.assertEqual(code, 2)

    def test_html_output(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'trees.html')
            code, out = self._run(['--no-color', '--directory', 'tests/files',
                                   '--html', path])
            self.assertEqual(code, 0)
            self.assertIn('HTML written', out)
            html = open(path).read()
            self.assertIn('<title>Call trees</title>', html)
            self.assertIn('start', html)
            self.assertIn('Example.somethingelse', html)
            self.assertIn('(cycle → back to ThingThree.call_cycle)', html)

    def test_html_output_is_dark_by_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'trees.html')
            code, _ = self._run(['--no-color', '--directory', 'tests/files',
                                 '--html', path])
            self.assertEqual(code, 0)
            html = open(path).read()
            self.assertIn('<body>', html)
            self.assertNotIn('<body class="light">', html)

    def test_html_output_light_theme(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, 'trees.html')
            code, _ = self._run(['--no-color', '--directory', 'tests/files',
                                 '--html', path, '--light'])
            self.assertEqual(code, 0)
            html = open(path).read()
            self.assertIn('<body class="light">', html)
            self.assertIn('body.light', html)
            self.assertIn('start', html)

    def test_virtualenv_directories_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'real.py'), 'w') as f:
                f.write('def real_function():\n    return 1\n')
            os.makedirs(os.path.join(tmpdir, 'env'))
            with open(os.path.join(tmpdir, 'env', 'fake.py'), 'w') as f:
                f.write('def fake_function():\n    return 2\n')

            code, out = self._run(['--no-color', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('1 definitions', out)
            self.assertIn('real_function', out)
            self.assertNotIn('fake_function', out)

            code, out = self._run(['--no-color', '--all', '--directory', tmpdir])
            self.assertIn('fake_function', out)

    def test_broken_file_is_skipped_with_warning(self):
        import warnings
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'good.py'), 'w') as f:
                f.write('def good_function():\n    return 1\n')
            with open(os.path.join(tmpdir, 'bad.py'), 'w') as f:
                f.write('def bad_function(:\n    pass\n')

            with contextlib.redirect_stderr(io.StringIO()):
                code, out = self._run(['--no-color', '--directory', tmpdir])
            self.assertEqual(code, 0)
            self.assertIn('good_function', out)


if __name__ == '__main__':
    unittest.main()
