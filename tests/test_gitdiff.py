import io
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from callgraph import gitdiff
from callgraph.analysis import find_definitions
from callgraph.cli import main


# The callgraph tool only follows attribute-style calls (``Helper.run()``),
# so the fixture wires start → Helper.run that way — the same style
# tests/files/example.py uses.
REPO_SOURCE = (
    "class Helper:\n"        # line 1
    "    def run(self):\n"   # line 2
    "        return 1\n"     # line 3
    "\n"                     # line 4
    "def start():\n"         # line 5
    "    Helper.run()\n"     # line 6
)

REPO_CHANGED = REPO_SOURCE.replace("return 1", "return 42")


def _git(args, cwd):
    subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True,
        env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
             "GIT_CONFIG_SYSTEM": "/dev/null"},
    )


def _commit_all(cwd, message):
    _git(["add", "-A"], cwd)
    _git(["-c", "user.name=test", "-c", "user.email=test@example.com",
          "-c", "commit.gpgsign=false", "commit", "-qm", message], cwd)


def _make_repo(tmpdir):
    """A tiny committed repo: ``start`` calls ``Helper.run`` in ``a.py``."""
    with open(os.path.join(tmpdir, "a.py"), "w") as f:
        f.write(REPO_SOURCE)
    _git(["init", "-q"], tmpdir)
    _commit_all(tmpdir, "init")
    return tmpdir


class ParseDiffTest(unittest.TestCase):
    def test_added_lines_are_collected(self):
        # -U0 diffs carry no context lines: the whole new-side range of a
        # hunk is added or modified.
        text = (
            "diff --git a/x.py b/x.py\n"
            "--- a/x.py\n"
            "+++ b/x.py\n"
            "@@ -2 +2,2 @@\n+added\n+more\n"
        )
        self.assertEqual(gitdiff._parse_diff(text), {"x.py": {2, 3}})

    def test_pure_deletion_marks_the_gap_boundaries(self):
        text = (
            "diff --git a/x.py b/x.py\n"
            "--- a/x.py\n"
            "+++ b/x.py\n"
            "@@ -4,2 +4,0 @@\n-deleted\n-gone\n"
        )
        self.assertEqual(gitdiff._parse_diff(text), {"x.py": {3, 4}})

    def test_new_file_has_no_old_side(self):
        text = (
            "diff --git a/new.py b/new.py\n"
            "new file mode 100644\n"
            "--- /dev/null\n"
            "+++ b/new.py\n"
            "@@ -0,0 +1,2 @@\n+def f():\n+    pass\n"
        )
        self.assertEqual(gitdiff._parse_diff(text), {"new.py": {1, 2}})

    def test_deleted_file_contributes_nothing(self):
        text = (
            "diff --git a/gone.py b/gone.py\n"
            "--- a/gone.py\n"
            "+++ /dev/null\n"
            "@@ -1 +0,0 @@\n-def f():\n"
        )
        self.assertEqual(gitdiff._parse_diff(text), {})

    def test_files_without_hunks_are_dropped(self):
        text = (
            "diff --git a/x.py b/x.py\n"
            "old mode 100644\n"
            "new mode 100755\n"
        )
        self.assertEqual(gitdiff._parse_diff(text), {})


class LabelChangedTest(unittest.TestCase):
    def test_exact_and_class_prefix_matching(self):
        changed = {"Example", "start"}
        self.assertTrue(gitdiff.label_changed("start", changed))
        self.assertTrue(gitdiff.label_changed("Example.method", changed))
        self.assertTrue(gitdiff.label_changed("Example", changed))
        self.assertFalse(gitdiff.label_changed("other", changed))
        self.assertFalse(gitdiff.label_changed("Examplex.method", changed))


class ChangedFunctionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = _make_repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _definitions(self):
        return find_definitions(os.path.join(self.repo, "a.py"))

    def test_changed_line_maps_to_the_method(self):
        # Line 3 is inside Helper.run()'s body.
        changes = {"a.py": {3}}
        entries, labels = gitdiff.changed_functions(
            self._definitions(), changes, self.repo
        )
        self.assertEqual(entries, [{"file": "a.py", "name": "Helper.run",
                                    "type": "method"}])
        self.assertEqual(labels, {"Helper.run"})

    def test_changed_line_maps_to_a_function(self):
        # Line 6 (the Helper.run() call) is inside start()'s body.
        entries, labels = gitdiff.changed_functions(
            self._definitions(), {"a.py": {6}}, self.repo
        )
        self.assertEqual(entries, [{"file": "a.py", "name": "start",
                                    "type": "function"}])
        self.assertEqual(labels, {"start"})

    def test_change_outside_every_definition_matches_nothing(self):
        entries, labels = gitdiff.changed_functions(
            self._definitions(), {"a.py": {99}}, self.repo
        )
        self.assertEqual(entries, [])
        self.assertEqual(labels, set())

    def test_method_and_class_level_changes(self):
        path = os.path.join(self.repo, "b.py")
        with open(path, "w") as f:
            f.write(
                "class Example:\n"       # line 1
                "    attr = 1\n"         # line 2
                "\n"                     # line 3
                "    def method(self):\n"  # line 4
                "        return 2\n"     # line 5
            )
        definitions = find_definitions(path)

        entries, _ = gitdiff.changed_functions(definitions, {"b.py": {2}}, self.repo)
        self.assertEqual(entries, [{"file": "b.py", "name": "Example",
                                    "type": "class"}])

        entries, _ = gitdiff.changed_functions(definitions, {"b.py": {5}}, self.repo)
        self.assertEqual(entries, [{"file": "b.py", "name": "Example.method",
                                    "type": "method"}])

        # Both a method line and a class-body line changed.
        entries, labels = gitdiff.changed_functions(
            definitions, {"b.py": {2, 5}}, self.repo
        )
        self.assertEqual(
            sorted(e["name"] for e in entries), ["Example", "Example.method"]
        )
        self.assertEqual(labels, {"Example", "Example.method"})

    def test_other_files_are_ignored(self):
        entries, _ = gitdiff.changed_functions(
            self._definitions(), {"other.py": {1, 2, 3, 4, 5}}, self.repo
        )
        self.assertEqual(entries, [])


class DiffCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = _make_repo(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["diff", "--no-color", "-d", self.repo, *argv])
        return code, out.getvalue(), err.getvalue()

    def test_uncommitted_change_is_listed_and_trees_render(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write(REPO_CHANGED)
        code, out, _ = self._run([])
        self.assertEqual(code, 0)
        self.assertIn("changed function", out)
        self.assertIn("a.py", out)
        self.assertIn("Helper.run", out)
        # The tree still renders with the root.
        self.assertIn("start", out)

    def test_clean_repo_reports_no_changes(self):
        code, out, _ = self._run([])
        self.assertEqual(code, 0)
        self.assertIn("No changed functions.", out)
        self.assertIn("0 changed", out)

    def test_ref_argument_compares_against_a_base(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write(REPO_CHANGED)
        _commit_all(self.repo, "change Helper.run")
        code, out, _ = self._run(["HEAD~1"])
        self.assertEqual(code, 0)
        self.assertIn("Helper.run", out)
        # ...and against HEAD itself there is nothing left to report.
        code, out, _ = self._run([])
        self.assertEqual(code, 0)
        self.assertIn("No changed functions.", out)

    def test_untracked_python_file_counts_as_changed(self):
        with open(os.path.join(self.repo, "fresh.py"), "w") as f:
            f.write("def brand_new():\n    return 1\n")
        code, out, _ = self._run([])
        self.assertEqual(code, 0)
        self.assertIn("brand_new", out)
        self.assertIn("fresh.py", out)

    def test_staged_change_is_seen(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write(REPO_SOURCE.replace("return 1", "return 7"))
        _git(["add", "a.py"], self.repo)
        code, out, _ = self._run([])
        self.assertEqual(code, 0)
        self.assertIn("Helper.run", out)

    def test_not_a_git_repo_errors(self):
        with tempfile.TemporaryDirectory() as plain:
            with open(os.path.join(plain, "a.py"), "w") as f:
                f.write("def f():\n    pass\n")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["diff", "--no-color", "-d", plain])
        self.assertEqual(code, 2)
        self.assertIn("not a git repository", err.getvalue())

    def test_html_output_marks_changed_nodes(self):
        with open(os.path.join(self.repo, "a.py"), "w") as f:
            f.write(REPO_CHANGED)
        html_path = os.path.join(self.repo, "trees.html")
        code, _, _ = self._run(["--html", html_path])
        self.assertEqual(code, 0)
        with open(html_path) as f:
            html = f.read()
        self.assertIn('<h3 class="method changed">Helper.run</h3>', html)
        self.assertIn("changed-mark", html)

    def test_missing_directory_errors(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["diff", "--no-color", "-d", "does/not/exist"])
        self.assertEqual(code, 2)


# A slightly richer fixture for the committed diff example: two classes with
# call chains plus two module-level entries, so the HTML shows several trees,
# one changed branch left expanded and the untouched ones collapsed.
DIFF_EXAMPLE_SOURCE = (
    "class Formatter:\n"             # line 1
    "    def compose(self):\n"       # line 2
    "        return self.clean()\n"  # line 3  <- the changed line
    "\n"                             # line 4
    "    def clean(self):\n"         # line 5
    "        return 1\n"             # line 6
    "\n"                             # line 7
    "class Report:\n"                # line 8
    "    def build(self):\n"         # line 9
    "        return self.rows()\n"   # line 10
    "\n"                             # line 11
    "    def rows(self):\n"          # line 12
    "        return []\n"            # line 13
    "\n"                             # line 14
    "def start():\n"                 # line 15
    "    Formatter.compose()\n"      # line 16
    "\n"                             # line 17
    "def render():\n"                # line 18
    "    Report.build()\n"           # line 19
)

DIFF_EXAMPLE_CHANGED = DIFF_EXAMPLE_SOURCE.replace(
    "return self.clean()", "return self.clean().strip()"
)


class DiffExampleAssetTest(unittest.TestCase):
    """Writes the diff HTML example to tests/assets for eyeballing."""

    def test_diff_example_html(self):
        import pathlib
        import lxml.etree
        import cssselect

        assets_path = os.path.join('tests', 'assets', 'diff_example.html')
        with tempfile.TemporaryDirectory() as tmpdir:
            source = os.path.join(tmpdir, "example.py")
            with open(source, "w") as f:
                f.write(DIFF_EXAMPLE_SOURCE)
            _git(["init", "-q"], tmpdir)
            _commit_all(tmpdir, "init")
            with open(source, "w") as f:
                f.write(DIFF_EXAMPLE_CHANGED)

            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["diff", "--no-color", "-d", tmpdir,
                             "--html", assets_path])
        self.assertEqual(code, 0)
        self.assertIn("Formatter.compose", out.getvalue())

        self.assertTrue(os.path.exists(assets_path))
        doc = lxml.etree.fromstring(pathlib.Path(assets_path).read_text())

        # The changed method keeps its highlight...
        self.assertEqual(
            [h3.text for h3 in doc.cssselect('h3.changed')],
            ['Formatter.compose'],
        )
        # ...and its branch stays expanded, so the change is visible in
        # context (clean, its callee, is shown below it).
        open_labels = [d.cssselect('summary h3')[0].text
                       for d in doc.cssselect('details[open]')]
        self.assertEqual(open_labels, ['Formatter.compose'])
        # Untouched branches collapse.
        collapsed_labels = [d.cssselect('summary h3')[0].text
                            for d in doc.cssselect('details:not([open])')]
        self.assertEqual(collapsed_labels, ['Report.build'])
        # Every tree is still rendered.
        self.assertEqual(
            [h2.text for h2 in doc.cssselect('h2')],
            ['Formatter.clean', 'Report.rows', 'start', 'render'],
        )


if __name__ == "__main__":
    unittest.main()
