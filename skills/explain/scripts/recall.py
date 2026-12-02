#!/usr/bin/env python3
"""Find earlier Kompreni walkthroughs, and the lessons they record, and say how fresh they are.

    python recall.py --repo . [--file PATH]... [--topic TEXT] [--kind KIND] [--text TEXT]
                     [--lessons] [--json]

Scans the repository for walkthroughs (any tracked or untracked, non-ignored ``.qmd``
or ``.md`` whose YAML front matter has a ``kompreni:`` block with ``kind: walkthrough``),
so walkthroughs written with ``out=`` are found too. Nothing is stored: every run reads
the front matter afresh, so there is no index to go stale. Outside git, it reads
``kompreni/walkthroughs/``.

Filters combine with AND:

* ``--file PATH`` (repeatable): the walkthrough's ``files`` include PATH, or a file
  inside the folder PATH. Any one of several ``--file`` values is enough.
* ``--topic TEXT`` and ``--kind gotcha|pattern|technique``: a lesson matches both
  (case-insensitive substring of its topic). Only matching lessons are shown.
* ``--text TEXT``: a case-insensitive substring of the title, summary, focus, or a
  lesson's topic or summary.

Walkthroughs of the same committed range (``base`` and ``tip``), such as a key-excerpt
walkthrough and a code tour of one change, are shown as one entry.

Freshness: a walkthrough describes the code as it was at its ``tip``. Each entry says
whether that tip is in this repository, whether it is in the history of HEAD, and how
many later commits touched its files (per matched file with ``--file``), and flags
files that have since been deleted or renamed.

``--lessons`` lists only the lessons (from ``Useful elsewhere``), each with its sources.
``--json`` prints the same as JSON.

Front matter that can't be read is reported as ``skipped: <path>: <reason>``, never
guessed at. Exit status: 0 = something matched, 1 = nothing matched, 2 = bad usage.
Standard library only; needs git on PATH for freshness.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_refs import clean_path, front_matter_end  # noqa: E402

DEFAULT_DIR = "kompreni/walkthroughs"
KINDS = ("gotcha", "pattern", "technique")
KEY = re.compile(r"^(?P<key>[A-Za-z_][\w-]*)\s*:(?:\s+(?P<value>.*?))?\s*$")


class ParseError(Exception):
    pass


# --- A reader for the small part of YAML that walkthrough front matter uses ---------

def strip_comment(text):
    """Drop a trailing ` # comment` outside quotes."""
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == "\\" and quote == '"':
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or text[i - 1] in " \t"):
            return text[:i].rstrip()
    return text


class Flow:
    """Parses one scalar, quoted string, flow list or flow map from a string."""

    def __init__(self, text):
        self.s, self.i = text, 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def value(self, stops=""):
        self.ws()
        if self.i >= len(self.s):
            return ""
        ch = self.s[self.i]
        if ch == '"':
            return self.double()
        if ch == "'":
            return self.single()
        if ch == "[":
            return self.seq()
        if ch == "{":
            return self.mapping()
        start = self.i
        while self.i < len(self.s) and self.s[self.i] not in stops:
            self.i += 1
        return self.s[start:self.i].strip()

    def double(self):
        out, self.i = [], self.i + 1
        escapes = {'"': '"', "\\": "\\", "/": "/", "n": "\n", "t": "\t"}
        while self.i < len(self.s):
            ch = self.s[self.i]
            if ch == "\\":
                nxt = self.s[self.i + 1:self.i + 2]
                if nxt not in escapes:
                    raise ParseError(f"unsupported escape \\{nxt} in a quoted string")
                out.append(escapes[nxt])
                self.i += 2
                continue
            if ch == '"':
                self.i += 1
                return "".join(out)
            out.append(ch)
            self.i += 1
        raise ParseError("unclosed double-quoted string")

    def single(self):
        out, self.i = [], self.i + 1
        while self.i < len(self.s):
            if self.s[self.i] == "'":
                if self.s[self.i + 1:self.i + 2] == "'":
                    out.append("'")
                    self.i += 2
                    continue
                self.i += 1
                return "".join(out)
            out.append(self.s[self.i])
            self.i += 1
        raise ParseError("unclosed single-quoted string")

    def seq(self):
        self.i += 1
        items = []
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise ParseError("unclosed [ list")
            if self.s[self.i] == "]":
                self.i += 1
                return items
            items.append(self.value(",]"))
            self.ws()
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1

    def mapping(self):
        self.i += 1
        out = {}
        while True:
            self.ws()
            if self.i >= len(self.s):
                raise ParseError("unclosed { map")
            if self.s[self.i] == "}":
                self.i += 1
                return out
            key = self.value(":,}")
            self.ws()
            if self.i >= len(self.s) or self.s[self.i] != ":":
                raise ParseError(f"expected ':' after {key!r} in a {{ }} map")
            self.i += 1
            out[key] = self.value(",}")
            self.ws()
            if self.i < len(self.s) and self.s[self.i] == ",":
                self.i += 1

    def done(self):
        self.ws()
        if self.i != len(self.s):
            raise ParseError(f"unexpected text after a value: {self.s[self.i:]!r}")


def scalar(text):
    """A whole inline value: quoted, flow, or plain."""
    text = strip_comment(text.strip())
    if text.startswith(("|", ">")):
        raise ParseError("block scalar needs following lines")
    f = Flow(text)
    v = f.value()
    f.done()
    return v


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def block(lines, i, parent_indent):
    """Read the block nested under a key whose own indent is parent_indent.
    Returns (value, next index). Handles block lists, block maps and block scalars."""
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return None, i
    first = lines[i]
    ind = indent_of(first)
    if first.lstrip().startswith("- ") or first.strip() == "-":
        if ind < parent_indent:
            return None, i
        items = []
        while i < len(lines):
            line = lines[i]
            if not line.strip() or line.lstrip().startswith("#"):
                i += 1
                continue
            if indent_of(line) != ind or not (line.lstrip().startswith("- ") or line.strip() == "-"):
                break
            rest = line.lstrip()[2:]
            m = KEY.match(rest.strip())
            if m and not rest.strip().startswith(("{", "[", '"', "'")):
                # A block map as a list item: "- key: v" then "  key: v" lines.
                item_lines = [" " * (ind + 2) + rest.strip()]
                i += 1
                while i < len(lines) and (not lines[i].strip() or indent_of(lines[i]) > ind):
                    item_lines.append(lines[i])
                    i += 1
                item, _ = mapping_block(item_lines, 0, ind + 2)
                items.append(item)
            else:
                items.append(scalar(rest))
                i += 1
        return items, i
    if ind <= parent_indent:
        return None, i
    return mapping_block(lines, i, ind)


def block_scalar(lines, i, style, parent_indent):
    """Collect a | or > block scalar's lines."""
    parts = []
    while i < len(lines) and (not lines[i].strip() or indent_of(lines[i]) > parent_indent):
        parts.append(lines[i].strip())
        i += 1
    while parts and not parts[-1]:
        parts.pop()
    joiner = "\n" if style.startswith("|") else " "
    return joiner.join(parts), i


def mapping_block(lines, i, ind):
    out = {}
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if indent_of(line) < ind:
            break
        if indent_of(line) > ind:
            raise ParseError(f"unexpected indentation: {line.strip()!r}")
        m = KEY.match(line.strip())
        if not m:
            raise ParseError(f"expected 'key: value', got {line.strip()!r}")
        key, value = m.group("key"), strip_comment(m.group("value") or "")
        i += 1
        if value in ("|", "|-", ">", ">-"):
            out[key], i = block_scalar(lines, i, value, ind)
        elif value:
            out[key] = scalar(value)
        else:
            out[key], i = block(lines, i, ind)
    return out, i


def parse_front_matter(lines):
    """The title, date and kompreni block of a front matter (the lines between the --- fences).
    Returns None when there's no top-level kompreni: key. Raises ParseError when it can't be read."""
    if not any(re.match(r"^kompreni\s*:", line) for line in lines):
        return None
    top, i = {}, 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.startswith((" ", "#")):
            i += 1
            continue
        m = KEY.match(line)
        if not m:
            i += 1
            continue
        key, value = m.group("key"), m.group("value")
        i += 1
        if key == "kompreni":
            if value:
                raise ParseError("kompreni: must be a block of keys")
            top["kompreni"], i = block(lines, i, 0)
        elif key in ("title", "date") and value:
            top[key] = scalar(value)
    k = top.get("kompreni")
    if not isinstance(k, dict):
        raise ParseError("kompreni: is empty or not a block of keys")
    for field in ("files", "commits", "lessons", "related"):
        if field in k and k[field] in ("", None):
            k[field] = []
        if field in k and not isinstance(k[field], list):
            raise ParseError(f"kompreni.{field} should be a list")
    if "blobs" in k:
        if k["blobs"] in ("", None):
            k["blobs"] = {}
        if not isinstance(k["blobs"], dict):
            raise ParseError("kompreni.blobs should be a map of path: blob sha (or deleted)")
        k["blobs"] = {clean_path(str(p)): str(v) for p, v in k["blobs"].items()}
    if "dirty" in k:
        k["dirty"] = str(k["dirty"]).lower() == "true"
    for lesson in k.get("lessons", []):
        if not isinstance(lesson, dict) or "summary" not in lesson:
            raise ParseError("each of kompreni.lessons needs kind, topic and summary")
    k["files"] = [clean_path(str(f)) for f in k.get("files", [])]
    return top


def read_record(path, rel):
    """(record, None), (None, reason) or (None, None) for a file that isn't a walkthrough."""
    try:
        with open(path, encoding="utf-8") as fh:
            head = []
            for n, line in enumerate(fh):
                head.append(line.rstrip("\r\n"))
                if n and line.strip() in ("---", "..."):
                    break
                if n > 2000:
                    break
    except (OSError, UnicodeDecodeError) as e:
        return None, f"can't read ({e.__class__.__name__})"
    end = front_matter_end(head)
    if not end:
        return None, None
    try:
        top = parse_front_matter(head[1:end - 1])
    except ParseError as e:
        return None, str(e)
    if top is None or top["kompreni"].get("kind") != "walkthrough":
        return None, None
    k = top["kompreni"]
    return {"path": rel, "title": top.get("title", ""), "date": str(top.get("date", "")), **k}, None


# --- Finding walkthroughs ------------------------------------------------------------

def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout


def candidates(repo):
    code, out = git(repo, "ls-files", "-co", "--exclude-standard", "-z", "--", "*.qmd", "*.md")
    if code == 0:
        return sorted({clean_path(p) for p in out.split("\0") if p}), True
    folder = repo / DEFAULT_DIR
    found = [p for p in folder.rglob("*") if p.suffix.lower() in (".qmd", ".md")] if folder.is_dir() else []
    return sorted(clean_path(str(p.relative_to(repo))) for p in found), False


def load(repo):
    records, skipped = [], []
    paths, in_git = candidates(repo)
    for rel in paths:
        full = repo / rel
        if not full.is_file():
            continue
        rec, reason = read_record(full, rel)
        if reason:
            skipped.append({"path": rel, "reason": reason})
        elif rec:
            records.append(rec)
    return records, skipped, in_git


# --- Filtering and grouping ------------------------------------------------------------

def file_matches(record_files, wanted):
    hits = []
    for f in record_files:
        for w in wanted:
            if w in ("", ".") or f == w or f.startswith(w.rstrip("/") + "/"):
                hits.append(f)
                break
    return hits


def lesson_matches(lesson, topic, kind):
    if kind and str(lesson.get("kind", "")).lower() != kind:
        return False
    if topic and topic.lower() not in str(lesson.get("topic", "")).lower():
        return False
    return True


def text_matches(rec, text):
    text = text.lower()
    fields = [rec.get("title"), rec.get("summary"), rec.get("focus")]
    for lesson in rec.get("lessons", []):
        fields += [lesson.get("topic"), lesson.get("summary")]
    return any(text in str(f).lower() for f in fields if f)


def group(records):
    """Merge walkthroughs of the same committed range into one entry, newest first. Two walkthroughs
    of one range with different `focus` values stay apart; one with no focus joins either."""
    groups = []  # [(range key, focus or None, [records])]
    for rec in sorted(records, key=lambda r: (r["date"], r["path"]), reverse=True):
        rng = (rec.get("base"), rec.get("tip")) if rec.get("base") and rec.get("tip") and not rec.get("dirty") \
            else None
        focus = rec.get("focus") or None
        for i, (g_rng, g_focus, recs) in enumerate(groups):
            if rng and g_rng == rng and (not focus or not g_focus or focus == g_focus):
                recs.append(rec)
                groups[i] = (g_rng, g_focus or focus, recs)
                break
        else:
            groups.append((rng, focus, [rec]))
    entries = []
    for _, _, recs in groups:
        newest = recs[0]
        files, lessons, seen = [], [], {}
        for rec in recs:
            files += [f for f in rec.get("files", []) if f not in files]
            for lesson in rec.get("lessons", []):
                lk = (lesson.get("kind"), lesson.get("topic"), lesson.get("summary"))
                if lk in seen:
                    seen[lk]["sources"].append(rec["path"])
                else:
                    seen[lk] = {**lesson, "sources": [rec["path"]]}
                    lessons.append(seen[lk])
        entry = {k: v for k, v in newest.items() if k not in ("path", "title", "date", "code", "files", "lessons")}
        entry.update({
            "docs": [{"path": r["path"], "title": r["title"], "date": r["date"], "code": r.get("code", "key")}
                     for r in recs],
            "title": newest["title"], "date": newest["date"], "files": files, "lessons": lessons,
        })
        entries.append(entry)
    return entries


# --- Freshness ---------------------------------------------------------------------------

LANDING_CAP = 500


def find_landing(repo, tip, blobs):
    """Find the first commit after `tip`, on the way to HEAD, in which every file in `blobs` has
    exactly the recorded contents (`deleted` = absent). Returns (sha or None, pending, diverged):
    `pending` files no commit since the tip has touched, `diverged` files committed with different
    contents. Reachability from HEAD but not from the tip makes squash and rebase merges work too."""
    paths = list(blobs)
    if not paths:
        return None, [], []
    code, out = git(repo, "rev-list", "--reverse", f"--max-count={LANDING_CAP}", f"{tip}..HEAD", "--", *paths)
    commits = out.split() if code == 0 else []
    last = {}
    for c in commits:
        code, tree = git(repo, "ls-tree", c, "--", *paths)
        if code != 0:
            continue
        have = {}
        for line in tree.splitlines():
            meta, _, name = line.partition("	")
            have[clean_path(name.strip('"'))] = meta.split()[2]
        last = {p: have.get(p, "deleted") for p in paths}
        if last == blobs:
            return c, [], []
    touched = set()
    for c in commits:
        code, names = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-m", "--root", c, "--", *paths)
        touched.update(clean_path(n) for n in names.splitlines())
    pending = [p for p in paths if p not in touched]
    diverged = [p for p in paths if p in touched and last.get(p) != blobs[p]]
    return None, pending, diverged


def freshness(repo, entry, in_git, matched, head_ok):
    f = {"status": "unknown", "commits_since": None, "files": {}}
    tip = str(entry.get("tip") or "")
    if not in_git or not head_ok:
        f["note"] = "not a git repository" if not in_git else "no commits yet"
        return f
    if not tip or git(repo, "cat-file", "-e", f"{tip}^{{commit}}")[0] != 0:
        f["status"] = "foreign"
        f["note"] = "its tip isn't in this repository (written for another repository, or the commits are gone)"
        return f
    in_history = git(repo, "merge-base", "--is-ancestor", tip, "HEAD")[0] == 0
    if not in_history:
        f["status"] = "unmerged"
        f["note"] = ("its tip isn't in the history of HEAD (an unmerged branch, or merged by squash or rebase); "
                     "the code it describes may not be what HEAD has")
    blobs = entry.get("blobs")
    if blobs and (entry.get("dirty") or not in_history):
        landed, pending, diverged = find_landing(repo, tip, blobs)
        if landed:
            f["landed"] = landed
            if entry.get("dirty"):
                f["note"] = (f"written before commit; its code landed unchanged in {short(landed)} "
                             "(`/kompreni:seal` updates it)")
            else:
                f["note"] = f"its code landed unchanged in {short(landed)} via squash or rebase"
            tip = landed
        else:
            f["pending"], f["diverged"] = pending, diverged
    files = entry.get("files", [])
    if files:
        code, out = git(repo, "rev-list", "--count", f"{tip}..HEAD", "--", *files)
        f["commits_since"] = int(out.strip()) if code == 0 and out.strip().isdigit() else None
    renamed = None
    for path in (matched or files):
        info = {"exists": (repo / path).exists()}
        if matched:
            code, out = git(repo, "rev-list", "--count", f"{tip}..HEAD", "--", path)
            info["commits_since"] = int(out.strip()) if code == 0 and out.strip().isdigit() else None
        if not info["exists"]:
            if renamed is None:
                renamed = {}
                code, out = git(repo, "diff", "-M", "--name-status", "--diff-filter=R", tip, "HEAD")
                for line in out.splitlines():
                    parts = line.split("\t")
                    if len(parts) == 3:
                        renamed[parts[1]] = parts[2]
            if path in renamed:
                info["renamed_to"] = renamed[path]
            f["files"][path] = info
        elif matched:
            f["files"][path] = info
    if f["status"] == "unknown" or (f.get("landed") and f["status"] == "unmerged"):
        if entry.get("dirty") and not f.get("landed"):
            f["status"] = "dirty"
            f["note"] = ("written against uncommitted changes; later commits that touched its files "
                         "may include those changes")
        elif f["commits_since"] or any(not i["exists"] for i in f["files"].values()):
            f["status"] = "changed"
        else:
            f["status"] = "current"
    return f


# --- Output ----------------------------------------------------------------------------------

def short(sha):
    return str(sha)[:7] if sha else "?"


def describe(f):
    if f["status"] == "foreign":
        return "from another repository (its tip isn't here)"
    if f["status"] == "unknown":
        return f"freshness unknown ({f.get('note', '')})"
    n = f["commits_since"]
    parts = []
    if f.get("landed"):
        parts.append(f"its code landed in {short(f['landed'])}" + (" (written before commit)"
                     if "written before commit" in f.get("note", "") else " via squash or rebase"))
    elif f["status"] == "unmerged":
        parts.append("tip not in HEAD's history")
    if f["status"] == "dirty":
        parts.append("written against uncommitted changes")
    if f.get("diverged"):
        parts.append("committed with different contents: " + ", ".join(f["diverged"]))
    if f.get("pending"):
        parts.append("not yet committed: " + ", ".join(f["pending"]))
    if n is not None:
        parts.append("no later commits touched its files" if n == 0
                     else f"{n} later commit{'s' if n != 1 else ''} touched its files")
    gone = [p for p, i in f["files"].items() if not i["exists"]]
    if gone:
        parts.append("since deleted or renamed: " + ", ".join(
            f"{p} -> {f['files'][p]['renamed_to']}" if "renamed_to" in f["files"][p] else p for p in gone))
    return "; ".join(parts)


def print_entries(entries, show_matched):
    for e in entries:
        kinds = " + ".join("code tour" if d["code"] == "all" else "walkthrough" for d in e["docs"])
        print(f"{e['date']}  {e['title']}  [{kinds}]")
        for d in e["docs"]:
            print(f"  {d['path']}")
        if e.get("summary"):
            print(f"  Summary: {e['summary']}")
        rng = f"{short(e.get('base'))}..{short(e.get('tip'))}"
        print(f"  Range {rng} ({e.get('source', '?')}): {describe(e['freshness'])}")
        if show_matched:
            bits = []
            for p in e["matched"]:
                i = e["freshness"]["files"].get(p, {})
                n = i.get("commits_since")
                bits.append(p + ("" if n is None else f" ({n} since)"))
            print(f"  Matched: {', '.join(bits)}")
        for lesson in e["lessons"]:
            print(f"  Lesson ({lesson.get('kind', '?')}, {lesson.get('topic', '?')}): {lesson['summary']}")
        print()


def print_lessons(lessons):
    for lesson in lessons:
        where = ", ".join(lesson["sources"])
        note = "  [from another repository]" if lesson["status"] == "foreign" else ""
        print(f"{lesson.get('kind', '?')} | {lesson.get('topic', '?')} | {lesson['summary']}")
        print(f"    {lesson['date']}  {where}{note}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repository root (default: current directory)")
    ap.add_argument("--file", action="append", default=[], metavar="PATH",
                    help="walkthroughs that cover this file, or a file in this folder (repeatable)")
    ap.add_argument("--topic", help="lessons whose topic contains this text")
    ap.add_argument("--kind", choices=KINDS, help="lessons of this kind")
    ap.add_argument("--text", help="text in the title, summary, focus or a lesson")
    ap.add_argument("--lessons", action="store_true", help="list only the lessons")
    ap.add_argument("--json", action="store_true", help="print JSON")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir():
        print(f"error: {repo} is not a directory", file=sys.stderr)
        return 2
    wanted = [clean_path(w) for w in args.file]

    records, skipped, in_git = load(repo)
    head_ok = in_git and git(repo, "rev-parse", "--verify", "-q", "HEAD")[0] == 0
    entries = []
    for e in group(records):
        matched = file_matches(e["files"], wanted) if wanted else []
        if wanted and not matched:
            continue
        if args.topic or args.kind:
            e["lessons"] = [x for x in e["lessons"] if lesson_matches(x, args.topic, args.kind)]
            if not e["lessons"]:
                continue
        if args.text and not text_matches({**e, "lessons": e["lessons"]}, args.text):
            continue
        e["matched"] = matched
        e["freshness"] = freshness(repo, e, in_git, matched, head_ok)
        entries.append(e)

    if args.lessons:
        lessons, seen = [], {}
        for e in entries:  # newest first, so a lesson recorded twice keeps its newest date and status
            for x in e["lessons"]:
                key = (x.get("kind"), x.get("topic"), x.get("summary"))
                if key in seen:
                    seen[key]["sources"] += [s for s in x["sources"] if s not in seen[key]["sources"]]
                    continue
                seen[key] = {**x, "sources": list(x["sources"]), "date": e["date"],
                             "status": e["freshness"]["status"]}
                lessons.append(seen[key])
        if args.json:
            print(json.dumps({"lessons": lessons, "skipped": skipped}, indent=2))
        else:
            print_lessons(lessons) if lessons else print("No matching lessons.")
            for s in skipped:
                print(f"skipped: {s['path']}: {s['reason']}")
        return 0 if lessons else 1

    if args.json:
        print(json.dumps({"entries": entries, "skipped": skipped}, indent=2))
    else:
        if entries:
            print_entries(entries, bool(wanted))
        else:
            print("No matching walkthroughs." if records else "No Kompreni walkthroughs found.")
        for s in skipped:
            print(f"skipped: {s['path']}: {s['reason']}")
    return 0 if entries else 1


if __name__ == "__main__":
    sys.exit(main())
