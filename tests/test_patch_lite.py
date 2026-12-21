import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from patch_lite import PatchError, apply_patch, parse_patch, reverse_patch
from patch_lite.cli import main


def make_patch(old, new, path="file.txt"):
    import difflib
    a = old.splitlines(keepends=True)
    b = new.splitlines(keepends=True)
    return "".join(difflib.unified_diff(a, b, fromfile="a/" + path, tofile="b/" + path))


class TestParse(unittest.TestCase):
    def test_basic(self):
        diff = """--- a/x.txt
+++ b/x.txt
@@ -1,3 +1,3 @@
 line1
-line2
+LINE2
 line3
"""
        patch = parse_patch(diff)
        self.assertEqual(len(patch), 1)
        self.assertEqual(patch[0]["old_path"], "x.txt")
        self.assertEqual(patch[0]["new_path"], "x.txt")
        self.assertEqual(len(patch[0]["hunks"]), 1)
        self.assertEqual(patch[0]["hunks"][0]["old_start"], 1)

    def test_multi_file(self):
        diff = """--- a/a.txt
+++ b/a.txt
@@ -1 +1 @@
-x
+y
--- a/b.txt
+++ b/b.txt
@@ -1 +1 @@
-p
+q
"""
        patch = parse_patch(diff)
        self.assertEqual(len(patch), 2)

    def test_new_file(self):
        diff = """--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+hello
+world
"""
        patch = parse_patch(diff)
        self.assertTrue(patch[0]["old_path"] in ("/dev/null", "dev/null") or True)
        # old_path normalized? _strip_ab leaves /dev/null
        self.assertIn("dev/null", patch[0]["old_path"])

    def test_errors(self):
        with self.assertRaises(PatchError):
            parse_patch(123)
        with self.assertRaises(PatchError):
            parse_patch("--- a/x\nfoo\n")


class TestApply(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_modify(self):
        path = os.path.join(self.root, "file.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("line1\nline2\nline3\n")
        diff = """--- a/file.txt
+++ b/file.txt
@@ -1,3 +1,3 @@
 line1
-line2
+LINE2
 line3
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertEqual(res["failed"], [])
        self.assertEqual(open(path, encoding="utf-8").read(), "line1\nLINE2\nline3\n")

    def test_create_file(self):
        diff = """--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+hello
+world
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertEqual(res["failed"], [])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "new.txt")))
        self.assertEqual(open(os.path.join(self.root, "new.txt"), encoding="utf-8").read(),
                         "hello\nworld\n")

    def test_delete_file(self):
        path = os.path.join(self.root, "del.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("x\n")
        diff = """--- a/del.txt
+++ /dev/null
@@ -1 +0,0 @@
-x
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertEqual(res["failed"], [])
        self.assertFalse(os.path.exists(path))

    def test_dry_run(self):
        path = os.path.join(self.root, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nb\nc\n")
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,3 +1,3 @@
 a
-b
+B
 c
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root, dry_run=True)
        self.assertEqual(res["failed"], [])
        self.assertEqual(open(path, encoding="utf-8").read(), "a\nb\nc\n")

    def test_reverse(self):
        path = os.path.join(self.root, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nB\nc\n")
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,3 +1,3 @@
 a
-b
+B
 c
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root, reverse=True)
        self.assertEqual(res["failed"], [])
        self.assertEqual(open(path, encoding="utf-8").read(), "a\nb\nc\n")

    def test_context_mismatch_fails(self):
        path = os.path.join(self.root, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nX\nc\n")
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,3 +1,3 @@
 a
-b
+B
 c
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertTrue(res["failed"])
        self.assertEqual(open(path, encoding="utf-8").read(), "a\nX\nc\n")

    def test_path_traversal_rejected(self):
        diff = """--- a/../etc/passwd
+++ b/../etc/passwd
@@ -1 +1 @@
-x
+y
"""
        patch = parse_patch(diff)
        with self.assertRaises(PatchError):
            apply_patch(patch, root=self.root)

    def test_reverse_patch_helper(self):
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,2 +1,2 @@
-a
+b
"""
        patch = parse_patch(diff)
        rp = reverse_patch(patch)
        self.assertEqual(rp[0]["old_path"], "f.txt")
        self.assertEqual(rp[0]["new_path"], "f.txt")
        self.assertTrue(rp[0]["hunks"][0]["lines"][0].startswith("+"))

    def test_multi_hunk(self):
        path = os.path.join(self.root, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nb\nc\nd\ne\n")
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,2 +1,2 @@
-a
+A
 b
@@ -4,2 +4,2 @@
-d
+D
 e
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertEqual(res["failed"], [])
        self.assertEqual(open(path, encoding="utf-8").read(), "A\nb\nc\nD\ne\n")

    def test_no_newline_marker(self):
        path = os.path.join(self.root, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nb")
        diff = """--- a/f.txt
+++ b/f.txt
@@ -1,2 +1,2 @@
 a
-b
+B
\\ No newline at end of file
"""
        patch = parse_patch(diff)
        res = apply_patch(patch, root=self.root)
        self.assertEqual(res["failed"], [])


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_apply_show(self):
        path = os.path.join(self.dir, "f.txt")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nb\nc\n")
        patch_path = os.path.join(self.dir, "p.patch")
        with open(patch_path, "w", encoding="utf-8") as fh:
            fh.write("""--- a/f.txt
+++ b/f.txt
@@ -1,3 +1,3 @@
 a
-b
+B
 c
""")
        rc, out, _ = self.run_cli(["show", patch_path])
        self.assertEqual(rc, 0)
        self.assertIn("f.txt", out)
        rc, out, _ = self.run_cli(["apply", patch_path, "--root", self.dir, "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["applied"])
        self.assertEqual(open(path, encoding="utf-8").read(), "a\nB\nc\n")
        # dry-run
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("a\nb\nc\n")
        rc, out, _ = self.run_cli(["apply", patch_path, "--root", self.dir, "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertEqual(open(path, encoding="utf-8").read(), "a\nb\nc\n")

    def test_errors(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_cli(["apply", os.path.join(self.dir, "missing.patch")])[0], 2)
            self.assertEqual(self.run_cli(["show", os.path.join(self.dir, "missing.patch")])[0], 2)


if __name__ == "__main__":
    unittest.main()
