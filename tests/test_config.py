import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
import io

import callgraph
from callgraph.cli import main
from callgraph.config import (
    CONFIG_FILENAME,
    ConfigError,
    apply_connections,
    find_config,
    load_config,
)


def _write_config(tmpdir, data, text=None):
    path = os.path.join(tmpdir, CONFIG_FILENAME)
    with open(path, 'w') as f:
        f.write(text if text is not None else json.dumps(data))
    return path


class FindConfigTest(unittest.TestCase):
    def test_finds_callgraph_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertIsNone(find_config(tmpdir))
            path = _write_config(tmpdir, {'connections': {}})
            self.assertEqual(find_config(tmpdir), path)


class LoadConfigTest(unittest.TestCase):
    def test_loads_connections(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_config(tmpdir, {
                'connections': {'start': ['Example.something'],
                                'Example.foo': ['bar']}
            })
            self.assertEqual(load_config(path), {
                'start': ['Example.something'],
                'Example.foo': ['bar'],
            })

    def test_missing_connections_key_is_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_config(tmpdir, {})
            self.assertEqual(load_config(path), {})

    def test_invalid_json_raises(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_config(tmpdir, None, text='{not json')
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_missing_file_raises(self):
        with self.assertRaises(ConfigError):
            load_config('/does/not/exist/callgraph.json')

    def test_top_level_must_be_an_object(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_config(tmpdir, None, text='[]')
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_connections_must_map_names_to_lists(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = _write_config(tmpdir, {'connections': {'start': 'Example.x'}})
            with self.assertRaises(ConfigError):
                load_config(path)

            path = _write_config(tmpdir, {'connections': ['start']})
            with self.assertRaises(ConfigError):
                load_config(path)


class ApplyConnectionsTest(unittest.TestCase):
    def _definitions(self):
        return callgraph.find_definitions('tests/files/example.py')

    def test_adds_calls(self):
        definitions = self._definitions()
        start = next(d for d in definitions if isinstance(d, callgraph.funct)
                     and d.name == 'start')
        applied = apply_connections(definitions, {'start': ['Example.takes_params']})
        self.assertEqual(applied, 1)
        self.assertIn('Example.takes_params', start.calls)

    def test_does_not_duplicate_existing_calls(self):
        definitions = self._definitions()
        start = next(d for d in definitions if isinstance(d, callgraph.funct)
                     and d.name == 'start')
        apply_connections(definitions, {'start': ['somethingelse']})
        self.assertEqual(start.calls.count('somethingelse'), 1)

    def test_skips_self_calls(self):
        definitions = self._definitions()
        applied = apply_connections(definitions, {'start': ['start']})
        self.assertEqual(applied, 0)

    def test_unknown_caller_is_reported_and_skipped(self):
        definitions = self._definitions()
        problems = []
        applied = apply_connections(definitions, {'notafunction': ['start']},
                                    warn=problems.append)
        self.assertEqual(applied, 0)
        self.assertEqual(len(problems), 1)
        self.assertIn('notafunction', problems[0])

    def test_unknown_callee_is_reported_and_skipped(self):
        definitions = self._definitions()
        problems = []
        applied = apply_connections(definitions, {'start': ['notafunction']},
                                    warn=problems.append)
        self.assertEqual(applied, 0)
        self.assertEqual(len(problems), 1)
        self.assertIn('notafunction', problems[0])

    def test_configured_connection_changes_roots(self):
        definitions = self._definitions()
        # Without the config, 'something' is only called within its own class
        # and counts as an entry point.
        self.assertIn('Example.something', callgraph.find_roots(definitions))
        apply_connections(definitions, {'start': ['Example.something']})
        # The explicit call from start disqualifies it as a root...
        self.assertNotIn('Example.something', callgraph.find_roots(definitions))
        # ...and it shows up in start's tree.
        tree = callgraph.find_class('start', definitions)
        labels = [callgraph.tree_label(c) for c in tree.calls]
        self.assertIn('Example.something', labels)


class ConfigCliTest(unittest.TestCase):
    def _run(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_config_is_auto_detected(self):
        code, out = self._run(['--no-color', '--directory', 'tests/files'])
        self.assertEqual(code, 0)
        self.assertIn('1 explicit connection', out)

    def test_explicit_config_flag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'mod.py'), 'w') as f:
                f.write(
                    'class Handler:\n'
                    '    def run(self):\n'
                    "        return 'ran'\n"
                    '\n'
                    'def main():\n'
                    "    return getattr(Handler(), 'run')()\n"
                )
            config = _write_config(tmpdir, {'connections': {'main': ['Handler.run']}})

            code, out = self._run(['--no-color', '--directory', tmpdir,
                                   '--config', config])
            self.assertEqual(code, 0)
            self.assertIn('Handler.run', out)
            self.assertIn('1 explicit connection', out)
            # The configured call keeps Handler.run from being a root.
            self.assertNotIn('▶ Handler.run', out)

    def test_unknown_names_warn_but_do_not_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'mod.py'), 'w') as f:
                f.write('def main():\n    return 1\n')
            config = _write_config(tmpdir, {'connections': {'notafunction': ['main']}})

            err = io.StringIO()
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(['--no-color', '--directory', tmpdir, '--config', config])
            self.assertEqual(code, 0)
            self.assertIn('warning:', err.getvalue())
            self.assertIn('notafunction', err.getvalue())

    def test_missing_config_file_errors(self):
        code, _ = self._run(['--no-color', '--directory', 'tests/files',
                             '--config', 'does/not/exist.json'])
        self.assertEqual(code, 2)

    def test_malformed_config_errors(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with open(os.path.join(tmpdir, 'mod.py'), 'w') as f:
                f.write('def main():\n    return 1\n')
            config = _write_config(tmpdir, None, text='{oops')
            code, _ = self._run(['--no-color', '--directory', tmpdir,
                                 '--config', config])
            self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()