"""Tests for skills/explain/scripts/recall.py. Run: python -m unittest discover tests"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "explain" / "scripts"
SCRIPT = SCRIPTS / "recall.py"
sys.path.insert(0, str(SCRIPTS))
import recall  # noqa: E402


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def run(repo, *args):
    p = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), *args],
                       capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def front(text):
    """Parse a front matter given without its --- fences."""
    return recall.parse_front_matter(text.strip("\n").splitlines())


def walkthrough(title, date, base, tip, files, extra=""):
    return (f'---\ntitle: "{title}"\ndate: {date}\nformat:\n  html:\n    toc: true\n'
            f"kompreni:\n  schema: 1\n  kind: walkthrough\n  summary: \"About {title}.\"\n"
            f"  source: commit\n  base: {base}\n  tip: {tip}\n  dirty: false\n"
            f"  files: [{', '.join(files)}]\n{extra}---\n\n# Body\n")


class ParserTest(unittest.TestCase):
    def test_real_front_matters_parse(self):
        paths = sorted(ROOT.glob("kompreni/walkthroughs/*.qmd")) + sorted(ROOT.glob("examples/*.qmd"))
        self.assertGreaterEqual(len(paths), 4)
        for path in paths:
            rec, reason = recall.read_record(path, path.name)
            self.assertIsNone(reason, path)
            self.assertEqual(rec["kind"], "walkthrough")
            self.assertTrue(rec["files"])
            self.assertEqual(len(rec["tip"]), 40)
            self.assertIs(rec["dirty"], False)
            for lesson in rec.get("lessons", []):
                self.assertEqual(set(lesson), {"kind", "topic", "summary"})

    def test_quoted_strings_and_flow_values(self):
        top = front('title: "Say \\"hi\\"" # comment\ndate: 2026-11-26\nkompreni:\n'
                    "  kind: walkthrough\n  summary: 'It''s fine: really'\n"
                    "  files: [a.py, \"b c.py\", ./d/e.py]\n"
                    "  snapshot: {tree: abc, head: def}\n  dirty: true\n")
        self.assertEqual(top["title"], 'Say "hi"')
        self.assertEqual(top["date"], "2026-11-26")
        k = top["kompreni"]
        self.assertEqual(k["summary"], "It's fine: really")
        self.assertEqual(k["files"], ["a.py", "b c.py", "d/e.py"])
        self.assertEqual(k["snapshot"], {"tree": "abc", "head": "def"})
        self.assertIs(k["dirty"], True)

    def test_block_lists_and_block_map_items(self):
        k = front("kompreni:\n  kind: walkthrough\n  files:\n    - a.py\n    - b.py\n"
                  "  commits:\n  - abc\n  lessons:\n    - kind: gotcha\n      topic: \"git\"\n"
                  "      summary: >-\n        Long text\n        folded.\n"
                  "    - {kind: pattern, topic: x, summary: \"y, z\"}\n"
                  "  snapshot:\n    tree: t\n    head: h\n")["kompreni"]
        self.assertEqual(k["files"], ["a.py", "b.py"])
        self.assertEqual(k["commits"], ["abc"])
        self.assertEqual(k["lessons"], [{"kind": "gotcha", "topic": "git", "summary": "Long text folded."},
                                        {"kind": "pattern", "topic": "x", "summary": "y, z"}])
        self.assertEqual(k["snapshot"], {"tree": "t", "head": "h"})

    def test_empty_list_and_no_kompreni(self):
        self.assertEqual(front("kompreni:\n  kind: walkthrough\n  commits: []\n")["kompreni"]["commits"], [])
        self.assertIsNone(front("title: x\nformat: html\n"))

    def test_malformed_is_an_error_not_a_guess(self):
        bad = ["kompreni:\n  kind: walkthrough\n  files: [a.py\n",
               'kompreni:\n  kind: walkthrough\n  summary: "unclosed\n',
               "kompreni:\n  kind: walkthrough\n  files: a.py\n",
               "kompreni:\n  kind: walkthrough\n  lessons:\n    - just text\n",
               "kompreni:\n  kind: walkthrough\n    oops: 1\n",
               "kompreni: walkthrough\n"]
        for text in bad:
            with self.assertRaises(recall.ParseError, msg=text):
                front(text)


class RepoTest(unittest.TestCase):
    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "t")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "a.py").write_text("a = 1\n")
        (self.repo / "src" / "b.py").write_text("b = 1\n")
        (self.repo / "c.py").write_text("c = 1\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")
        self.base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "src" / "a.py").write_text("a = 2\n")
        git(self.repo, "commit", "-qam", "change a")
        self.tip = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, msg):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", msg)

    def entries(self, *args):
        code, out, err = run(self.repo, "--json", *args)
        self.assertIn(code, (0, 1), err)
        return json.loads(out)

    def test_finds_walkthroughs_anywhere_and_ignores_other_markdown(self):
        self.write("kompreni/walkthroughs/2026-01-01-a.qmd",
                   walkthrough("Change a", "2026-01-01", self.base, self.tip, ["src/a.py"]))
        self.write("docs/elsewhere.md", walkthrough("Elsewhere", "2026-01-02", self.base, self.base, ["c.py"]))
        self.write("README.md", "---\ntitle: readme\n---\n# Hi\n")
        self.write("notes.md", "# No front matter\n")
        data = self.entries()
        self.assertEqual([e["title"] for e in data["entries"]], ["Elsewhere", "Change a"])
        self.assertEqual(data["skipped"], [])

    def test_ignored_files_left_out(self):
        self.write(".gitignore", "build/\n")
        self.write("build/copy.qmd", walkthrough("Copy", "2026-01-01", self.base, self.tip, ["src/a.py"]))
        self.assertEqual(self.entries()["entries"], [])

    def test_same_range_grouped(self):
        self.write("kompreni/walkthroughs/2026-01-01-a.qmd",
                   walkthrough("Key", "2026-01-01", self.base, self.tip, ["src/a.py"]))
        self.write("kompreni/walkthroughs/2026-01-02-a-tour.qmd",
                   walkthrough("Tour", "2026-01-02", self.base, self.tip, ["src/a.py", "src/b.py"], "  code: all\n"))
        (e,) = self.entries()["entries"]
        self.assertEqual([d["path"] for d in e["docs"]],
                         ["kompreni/walkthroughs/2026-01-02-a-tour.qmd", "kompreni/walkthroughs/2026-01-01-a.qmd"])
        self.assertEqual([d["code"] for d in e["docs"]], ["all", "key"])
        self.assertEqual(e["files"], ["src/a.py", "src/b.py"])
        self.assertEqual(e["title"], "Tour")

    def test_filters(self):
        lessons = ('  lessons:\n    - {kind: gotcha, topic: "pandas 2", summary: "Copy on write."}\n'
                   '    - {kind: technique, topic: "profiling", summary: "Profile first."}\n')
        self.write("w/one.md", walkthrough("One", "2026-01-01", self.base, self.tip, ["src/a.py"], lessons))
        self.write("w/two.md", walkthrough("Two", "2026-01-02", self.base, self.base, ["c.py"]))
        titles = lambda *a: [e["title"] for e in self.entries(*a)["entries"]]  # noqa: E731
        self.assertEqual(titles("--file", "src"), ["One"])
        self.assertEqual(titles("--file", "src/"), ["One"])
        self.assertEqual(titles("--file", "./src/a.py"), ["One"])
        self.assertEqual(titles("--file", "sr"), [])
        self.assertEqual(titles("--file", "c.py", "--file", "src/a.py"), ["Two", "One"])
        self.assertEqual(titles("--topic", "PANDAS"), ["One"])
        self.assertEqual(titles("--kind", "pattern"), [])
        self.assertEqual(titles("--topic", "pandas", "--kind", "technique"), [])
        self.assertEqual(titles("--text", "profile first"), ["One"])
        self.assertEqual(titles("--text", "about two"), ["Two"])
        self.assertEqual(titles("--text", "about two", "--file", "src"), [])
        (e,) = self.entries("--kind", "technique")["entries"]
        self.assertEqual([x["topic"] for x in e["lessons"]], ["profiling"])
        code, out, _ = run(self.repo, "--lessons", "--topic", "pandas")
        self.assertEqual(code, 0)
        self.assertIn("gotcha | pandas 2 | Copy on write.", out)
        self.assertIn("w/one.md", out)
        self.assertEqual(run(self.repo, "--file", "nowhere.py")[0], 1)

    def test_freshness(self):
        self.write("w/a.md", walkthrough("A", "2026-01-01", self.base, self.tip, ["src/a.py", "src/b.py", "c.py"]))
        self.commit("add walkthrough")
        (e,) = self.entries("--file", "src")["entries"]
        self.assertEqual(e["freshness"]["status"], "current")
        self.assertEqual(e["freshness"]["commits_since"], 0)

        (self.repo / "src" / "a.py").write_text("a = 3\n")
        self.commit("change a again")
        git(self.repo, "mv", "src/b.py", "src/bee.py")
        git(self.repo, "rm", "-q", "c.py")
        self.commit("rename b, delete c")
        (e,) = self.entries("--file", "src/a.py", "--file", "src/b.py")["entries"]
        f = e["freshness"]
        self.assertEqual(f["status"], "changed")
        self.assertEqual(f["commits_since"], 2)
        self.assertEqual(e["matched"], ["src/a.py", "src/b.py"])
        self.assertEqual(f["files"]["src/a.py"], {"exists": True, "commits_since": 1})
        self.assertEqual(f["files"]["src/b.py"]["renamed_to"], "src/bee.py")
        self.assertNotIn("c.py", f["files"])  # only matched files with --file
        (e,) = self.entries()["entries"]
        self.assertEqual(e["freshness"]["files"]["c.py"], {"exists": False})
        code, out, _ = run(self.repo)
        self.assertIn("2 later commits touched its files", out)
        self.assertIn("src/b.py -> src/bee.py", out)

    def test_foreign_dirty_and_unmerged(self):
        other = "f" * 40
        self.write("w/foreign.md", walkthrough("Foreign", "2026-01-03", self.base, other, ["x.py"]))
        self.write("w/dirty.md", walkthrough("Dirty", "2026-01-02", self.base, self.tip, ["src/a.py"])
                   .replace("dirty: false", "dirty: true"))
        git(self.repo, "checkout", "-qb", "side")
        (self.repo / "c.py").write_text("c = 2\n")
        git(self.repo, "commit", "-qam", "side change")  # leaves the untracked walkthroughs alone
        side = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "main")
        self.write("w/side.md", walkthrough("Side", "2026-01-01", self.tip, side, ["c.py"]))
        status = {e["title"]: e["freshness"]["status"] for e in self.entries()["entries"]}
        self.assertEqual(status, {"Foreign": "foreign", "Dirty": "dirty", "Side": "unmerged"})
        code, out, _ = run(self.repo)
        self.assertIn("from another repository", out)
        self.assertIn("written against uncommitted changes", out)
        self.assertIn("tip not in HEAD's history", out)

    def blobs_for(self, ref, *files):
        out = {f: git(self.repo, "rev-parse", f"{ref}:{f}") for f in files}
        return "  blobs: {" + ", ".join(f"{k}: {v}" for k, v in out.items()) + "}"+"\n"

    def dirty_record(self, files, blobs_line, tip=None):
        text = walkthrough("Dirty", "2026-02-01", self.base, tip or self.tip, files, extra=blobs_line)
        self.write("kompreni/walkthroughs/d.qmd", text.replace("dirty: false", "dirty: true"))

    def test_dirty_landed_then_changed(self):
        (self.repo / "src" / "a.py").write_text("a = 3\n")
        want = "  blobs: {src/a.py: " + git(self.repo, "hash-object", "src/a.py") + "}"+"\n"
        self.dirty_record(["src/a.py"], want)
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual(f["status"], "dirty")
        self.assertEqual(f["pending"], ["src/a.py"])
        self.assertEqual(f["diverged"], [])
        self.commit("land a")
        landed = git(self.repo, "rev-parse", "HEAD")
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual((f["status"], f["landed"], f["commits_since"]), ("current", landed, 0))
        self.assertIn("seal", f["note"])
        (self.repo / "src" / "a.py").write_text("a = 4\n")
        self.commit("later")
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual((f["status"], f["landed"], f["commits_since"]), ("changed", landed, 1))

    def test_dirty_diverged_and_no_blobs(self):
        (self.repo / "src" / "a.py").write_text("a = 3\n")
        want = "  blobs: {src/a.py: " + git(self.repo, "hash-object", "src/a.py") + "}"+"\n"
        self.dirty_record(["src/a.py"], want)
        (self.repo / "src" / "a.py").write_text("a = 9\n")
        self.commit("different")
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual((f["status"], f["diverged"], f["pending"]), ("dirty", ["src/a.py"], []))
        self.assertNotIn("landed", f)
        self.dirty_record(["src/a.py"], "")
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual(f["status"], "dirty")
        self.assertNotIn("diverged", f)

    def test_squash_merged_branch_is_landed(self):
        git(self.repo, "checkout", "-qb", "feature")
        (self.repo / "src" / "b.py").write_text("b = 2\n")
        self.commit("feature work")
        feature_tip = git(self.repo, "rev-parse", "HEAD")
        blobs = self.blobs_for("HEAD", "src/b.py")
        self.write("kompreni/walkthroughs/f.qmd", walkthrough("Feature", "2026-02-02", self.tip, feature_tip,
                                                                ["src/b.py"], extra=blobs))
        git(self.repo, "checkout", "-q", "main")
        git(self.repo, "merge", "--squash", "feature")
        git(self.repo, "commit", "-qm", "squashed")
        squashed = git(self.repo, "rev-parse", "HEAD")
        f = self.entries()["entries"][0]["freshness"]
        self.assertEqual((f["status"], f["landed"]), ("current", squashed))
        self.assertIn("squash", f["note"])

    def test_blobs_must_be_a_map(self):
        with self.assertRaises(recall.ParseError):
            front("kompreni:\n  kind: walkthrough\n  blobs: [a, b]\n")
        k = front("kompreni:\n  kind: walkthrough\n  blobs: {src/a.py: abc, old.py: deleted}\n")["kompreni"]
        self.assertEqual(k["blobs"], {"src/a.py": "abc", "old.py": "deleted"})

    def test_same_range_different_focus_not_grouped(self):
        self.write("w/one.md", walkthrough("One", "2026-01-01", self.base, self.tip, ["src/a.py"], "  focus: x\n"))
        self.write("w/two.md", walkthrough("Two", "2026-01-01", self.base, self.tip, ["src/a.py"], "  focus: y\n"))
        self.assertEqual(len(self.entries()["entries"]), 2)
        # One with no focus joins a focused one (as in examples/: the code tour has a focus, the walkthrough none).
        self.write("w/three.md", walkthrough("Three", "2026-01-02", self.base, self.tip, ["src/a.py"]))
        self.assertEqual(sorted(len(e["docs"]) for e in self.entries()["entries"]), [1, 2])

    def test_lessons_listed_once_across_entries(self):
        lesson = '  lessons:\n    - {kind: gotcha, topic: git, summary: "Same lesson."}\n'
        self.write("w/one.md", walkthrough("One", "2026-01-01", self.base, self.tip, ["src/a.py"],
                                           "  focus: x\n" + lesson))
        self.write("w/two.md", walkthrough("Two", "2026-01-02", self.base, self.base, ["c.py"], lesson))
        data = json.loads(run(self.repo, "--lessons", "--json")[1])
        (x,) = data["lessons"]
        self.assertEqual(x["sources"], ["w/two.md", "w/one.md"])
        self.assertEqual(x["date"], "2026-01-02")

    def test_dirty_records_not_grouped(self):
        for name in ("one", "two"):
            self.write(f"w/{name}.md", walkthrough(name, "2026-01-01", self.base, self.tip, ["src/a.py"])
                       .replace("dirty: false", "dirty: true"))
        self.assertEqual(len(self.entries()["entries"]), 2)

    def test_unreadable_front_matter_skipped_with_reason(self):
        self.write("w/bad.md", walkthrough("Bad", "2026-01-01", self.base, self.tip, ["src/a.py"])
                   .replace("files: [src/a.py]", "files: [src/a.py"))
        code, out, _ = run(self.repo)
        self.assertEqual(code, 1)
        self.assertIn("skipped: w/bad.md: unclosed [ list", out)
        self.assertEqual(self.entries()["skipped"], [{"path": "w/bad.md", "reason": "unclosed [ list"}])

    def test_outside_git_reads_default_folder(self):
        plain = Path(tempfile.mkdtemp())
        try:
            folder = plain / "kompreni" / "walkthroughs"
            folder.mkdir(parents=True)
            (folder / "a.qmd").write_text(walkthrough("Plain", "2026-01-01", "b", "t", ["a.py"]), encoding="utf-8")
            code, out, _ = run(plain, "--json")
            (e,) = json.loads(out)["entries"]
            self.assertEqual(e["title"], "Plain")
            self.assertEqual(e["freshness"]["status"], "unknown")
        finally:
            shutil.rmtree(plain, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
