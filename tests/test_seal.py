"""Tests for skills/explain/scripts/seal.py. Run: python -m unittest discover tests"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "explain" / "scripts"
SCRIPT = SCRIPTS / "seal.py"
RECALL = SCRIPTS / "recall.py"
sys.path.insert(0, str(SCRIPTS))
import seal  # noqa: E402

OLD = "def f(x):\n    return x + 1\n\n\ndef g(y):\n    return y * 2\n"
NEW = "def f(x):\n    return x + 2\n\n\ndef g(y):\n    return y * 2\n"
OTHER = "VALUE = 1\nNAME = 'a'\n"
SHA = "3b18e5100000000000000000000000000000000a"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def put(repo, rel, text):
    f = repo / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, newline="\n")


def run(script, repo, *args):
    p = subprocess.run([sys.executable, str(script), *args[:1], "--repo", str(repo), *args[1:]]
                       if script == SCRIPT else [sys.executable, str(script), "--repo", str(repo), *args],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def commit(repo, msg, *paths):
    git(repo, "add", *(paths or ["."]))
    git(repo, "commit", "-qm", msg)
    return git(repo, "rev-parse", "HEAD")


QMD_BODY = """
# Overview

::: {.callout-warning title="References point at uncommitted code"}
Written before the changes were committed.
:::

The fix is at `src/a.py:2` and `src/a.py:1-2`, and an old link [`src/a.py:5`](https://example.com/x).

```{.python filename="src/a.py:1-2"}
def f(x):
    return x + 2
```

```{.python filename="src/a.py:1-2@HEAD"}
def f(x):
    return x + 1
```
"""

MD_BODY = """
# Overview

> [!WARNING]
> **References point at uncommitted code**
> Written before the changes were committed.

The fix is at `src/a.py:2`.

```python src/a.py:1-2
def f(x):
    return x + 2
```
"""


def wt(base, tip, files, blobs=None, dirty=True, commits="[]", qmd=True):
    fm = ("---\ntitle: \"T\"\ndate: 2026-12-01\n"
          + ("format:\n  html:\n    toc: true\n" if qmd else "")
          + f"kompreni:\n  schema: 1\n  kind: walkthrough\n  summary: \"S.\"\n  source: session\n"
            f"  base: {base}\n  tip: {tip}\n  dirty: {'true' if dirty else 'false'}\n  commits: {commits}\n"
            f"  files: [{', '.join(files)}]\n"
          + (f"  {blobs}\n" if blobs else "") + "---\n")
    return fm + (QMD_BODY if qmd else MD_BODY)


class SealTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "core.autocrlf", "false")
        put(self.repo, "src/a.py", OLD)
        put(self.repo, "src/b.py", OTHER)
        self.base = commit(self.repo, "init")
        self.out = self.repo / "kompreni" / "walkthroughs"
        self.out.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def fingerprint(self, *files, ref=None):
        args = ["fingerprint"] + (["--ref", ref] if ref else []) + list(files)
        code, out, err = run(SCRIPT, self.repo, *args)
        self.assertEqual(code, 0, err)
        return out.strip()

    def write(self, name, **kw):
        path = self.out / name
        path.write_text(wt(self.base, kw.pop("tip", self.base), **kw), newline="\n")
        return path

    def seal(self, *args):
        return run(SCRIPT, self.repo, "seal", *args)

    def dirty_walkthrough(self, files=("src/a.py",), name="w.qmd", **kw):
        put(self.repo, "src/a.py", NEW)
        blobs = self.fingerprint(*files)
        return self.write(name, files=list(files), blobs=blobs, qmd=name.endswith(".qmd"), **kw)

    # --- fingerprint ---

    def test_fingerprint_matches_committed_blob_and_deleted(self):
        put(self.repo, "src/a.py", NEW)
        line = self.fingerprint("src/a.py", "src/gone.py")
        sha = commit(self.repo, "change", "src/a.py")
        blob = git(self.repo, "rev-parse", f"{sha}:src/a.py")
        self.assertEqual(line, f"blobs: {{src/a.py: {blob}, src/gone.py: deleted}}")
        self.assertEqual(self.fingerprint("src/a.py", "src/gone.py", ref=sha), line)
        old = git(self.repo, "rev-parse", f"{self.base}:src/a.py")
        self.assertIn(old, self.fingerprint("src/a.py", ref=self.base))

    def test_fingerprint_crlf_with_autocrlf_matches_committed_blob(self):
        git(self.repo, "config", "core.autocrlf", "true")
        (self.repo / "src" / "c.py").write_bytes(b"a = 1\r\nb = 2\r\n")
        line = self.fingerprint("src/c.py")
        sha = commit(self.repo, "crlf", "src/c.py")
        self.assertEqual(line, self.fingerprint("src/c.py", ref=sha))

    # --- sealing ---

    def test_seal_qmd(self):
        path = self.dirty_walkthrough()
        sha = commit(self.repo, "retry", "src/a.py")
        code, out, err = self.seal(str(path))
        self.assertEqual(code, 0, out + err)
        text = path.read_text()
        self.assertIn("dirty: false", text)
        self.assertIn(f"tip: {sha}", text)
        self.assertIn(f"commits: [{sha}]", text)
        self.assertNotIn("References point at uncommitted code", text)
        self.assertNotIn("@HEAD", text)
        self.assertIn(f"@{self.base[:7]}", text)
        self.assertIn("base: " + self.base, text)
        self.assertFalse(list(self.out.glob("*.seal-tmp*")))
        chk = subprocess.run([sys.executable, str(SCRIPTS / "check_refs.py"), "--repo", str(self.repo),
                              "--file", str(path), "--ref", "HEAD"], capture_output=True, text=True)
        self.assertEqual(chk.returncode, 0, chk.stdout)

    def test_seal_md(self):
        path = self.dirty_walkthrough(name="w.md")
        sha = commit(self.repo, "retry", "src/a.py")
        code, out, err = self.seal(str(path))
        self.assertEqual(code, 0, out + err)
        text = path.read_text()
        self.assertIn(f"tip: {sha}", text)
        self.assertNotIn("[!WARNING]", text)
        self.assertNotIn("uncommitted", text)

    def test_refuses_pending_and_diverged_and_leaves_file_alone(self):
        path = self.dirty_walkthrough(files=("src/a.py", "src/b.py"))
        before = path.read_text()
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 1)
        self.assertIn("pending", out)
        self.assertIn("src/a.py", out)
        put(self.repo, "src/a.py", NEW + "# extra\n")
        commit(self.repo, "different", "src/a.py")
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 1)
        self.assertIn("diverged", out)
        self.assertIn("src/a.py", out)
        self.assertEqual(path.read_text(), before)

    def test_commit_mismatch_refused(self):
        path = self.dirty_walkthrough()
        put(self.repo, "src/a.py", NEW + "# extra\n")
        sha = commit(self.repo, "different", "src/a.py")
        code, out, _ = self.seal("--commit", sha, str(path))
        self.assertEqual(code, 1)
        self.assertIn("differ", out)

    def test_second_file_committed_differently_is_diverged(self):
        put(self.repo, "src/a.py", NEW)
        put(self.repo, "src/b.py", OTHER + "X = 1\n")
        path = self.write("w.qmd", files=["src/a.py", "src/b.py"],
                          blobs=self.fingerprint("src/a.py", "src/b.py"))
        commit(self.repo, "a", "src/a.py")
        put(self.repo, "src/b.py", OTHER + "Y = 2\n")
        commit(self.repo, "b differently", "src/b.py")
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 1, out)
        self.assertIn("diverged", out)
        self.assertIn("src/b.py", out)

    def test_landed_in_second_of_two_commits(self):
        put(self.repo, "src/a.py", NEW)
        put(self.repo, "src/b.py", OTHER + "X = 1\n")
        blobs = self.fingerprint("src/a.py", "src/b.py")
        path = self.write("w.qmd", files=["src/a.py", "src/b.py"], blobs=blobs)
        commit(self.repo, "a", "src/a.py")
        second = commit(self.repo, "b", "src/b.py")
        code, out, err = self.seal(str(path))
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"tip: {second}", path.read_text())
        self.assertEqual(path.read_text().count("commits: ["), 1)
        self.assertEqual(len(git(self.repo, "rev-list", f"{self.base}..HEAD").split()), 2)

    def test_idempotent_and_dry_run(self):
        path = self.dirty_walkthrough()
        commit(self.repo, "retry", "src/a.py")
        before = path.read_text()
        code, out, _ = self.seal("--dry-run", str(path))
        self.assertEqual(code, 0)
        self.assertIn("would be sealed", out)
        self.assertEqual(path.read_text(), before)
        self.assertEqual(self.seal(str(path))[0], 0)
        sealed = path.read_text()
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 0)
        self.assertIn("already up to date", out)
        self.assertEqual(path.read_text(), sealed)

    def test_old_walkthrough_without_blobs_needs_commit(self):
        put(self.repo, "src/a.py", NEW)
        path = self.write("w.qmd", files=["src/a.py"])
        sha = commit(self.repo, "retry", "src/a.py")
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 1)
        self.assertIn("--commit", out)
        code, out, err = self.seal("--commit", sha, str(path))
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"tip: {sha}", path.read_text())

    # --- permalinks ---

    def pushed(self):
        if "origin" not in git(self.repo, "remote").split():
            git(self.repo, "remote", "add", "origin", "https://github.com/acme/widgets.git")
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    def test_permalinks_added_when_pushed_only(self):
        path = self.dirty_walkthrough()
        sha = commit(self.repo, "retry", "src/a.py")
        git(self.repo, "remote", "add", "origin", "https://github.com/acme/widgets.git")
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 0)
        self.assertNotIn("github.com/acme", path.read_text())
        self.assertIn("not pushed", out)
        self.pushed()
        code, out, err = self.seal(str(path))
        self.assertEqual(code, 0, out + err)
        text = path.read_text()
        self.assertIn(f"[`src/a.py:2`](https://github.com/acme/widgets/blob/{sha}/src/a.py#L2)", text)
        self.assertIn(f"/src/a.py#L1-L2)", text)
        self.assertIn("[`src/a.py:5`](https://example.com/x)", text)
        self.assertNotIn("[`src/a.py:1-2`](https://github.com/acme/widgets/blob/" + sha + "/src/a.py#L1-L2)\n```", text)
        self.assertEqual(self.seal(str(path))[1].count("already up to date"), 1)

    def test_permalinks_for_already_committed_walkthrough(self):
        put(self.repo, "src/a.py", NEW)
        tip = commit(self.repo, "retry", "src/a.py")
        blobs = self.fingerprint("src/a.py", ref=tip)
        path = self.out / "c.qmd"
        text = wt(self.base, tip, ["src/a.py"], blobs=blobs, dirty=False, commits=f"[{tip}]")
        path.write_text(text.replace(QMD_BODY, QMD_BODY.replace("@HEAD", "@" + self.base[:7]).replace(
            '::: {.callout-warning title="References point at uncommitted code"}\nWritten before the changes were committed.\n:::\n\n', "")),
            newline="\n")
        code, out, _ = self.seal(str(path))
        self.assertEqual(code, 0)
        self.assertIn("already up to date", out)
        self.pushed()
        code, out, err = self.seal(str(path))
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"/blob/{tip}/src/a.py#L2)", path.read_text())

    def test_all_seals_landed_and_waits_for_pending(self):
        done = self.dirty_walkthrough(name="done.qmd")
        put(self.repo, "src/b.py", OTHER + "Y = 2\n")
        waiting = self.write("waiting.qmd", files=["src/b.py"], blobs=self.fingerprint("src/b.py"))
        commit(self.repo, "retry", "src/a.py")
        code, out, err = self.seal("--all")
        self.assertEqual(code, 0, out + err)
        self.assertIn("dirty: false", done.read_text())
        self.assertIn("dirty: true", waiting.read_text())
        self.assertIn("waiting for a commit", out)

    def test_usage(self):
        self.assertEqual(self.seal()[0], 2)


class HeadWarningTest(unittest.TestCase):
    def test_blobs_not_a_map_is_a_parse_error(self):
        import recall
        with self.assertRaises(recall.ParseError):
            recall.parse_front_matter(["kompreni:", "  kind: walkthrough", "  blobs: [a, b]"])


if __name__ == "__main__":
    unittest.main()
