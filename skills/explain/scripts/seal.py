#!/usr/bin/env python3
"""Fingerprint the code a walkthrough covers, and seal a walkthrough to the commit its code landed in.

    python seal.py fingerprint --repo . [--ref TREE-OR-COMMIT] FILE...
    python seal.py seal --repo . [--commit C] [--dry-run] (--all | WALKTHROUGH...)

``fingerprint`` prints the ``blobs: {path: <git blob sha>, ...}`` line for a walkthrough's
front matter: a hash of each file's contents (``deleted`` for a file that isn't there).
With ``--ref`` the hashes come from that tree or commit; without it, from the working tree,
using the same line-ending conversions as ``git add``, so they match the committed blob.

``seal`` rewrites a walkthrough written against uncommitted changes (``dirty: true``) once
that code has been committed. It finds the commit in which every covered file has exactly the
recorded contents (or takes ``--commit``, which must match), then edits:

* the front matter: ``dirty: false``, ``tip`` = that commit, that commit and any others that
  touched the files added to ``commits``;
* the body: the drift note is removed, and ``@HEAD`` in a snippet's location becomes the base;
* permalinks: if ``origin`` is a GitHub URL and the commit is on a remote branch, inline-code
  references in prose become links to that commit. A walkthrough that was committed from the
  start only gets these links (run ``seal`` again after pushing).

The edit is written to a temporary file next to the original and checked with
``check_refs.py --ref <commit>``; the original is replaced only if the check passes.
A walkthrough whose files are not all committed, or were committed with different contents,
is refused, and nothing is written. A walkthrough without ``blobs`` can only be sealed with
``--commit``, and the checker passing at that commit is then the only verification.

Exit status: 0 = everything asked for was done (or nothing needed doing), 1 = something couldn't
be sealed, 2 = bad usage. Standard library only; needs git on PATH.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recall  # noqa: E402
from check_refs import FENCE, MDLINK, PLAIN, clean_path, front_matter_end  # noqa: E402

DRIFT_TITLE = "References point at uncommitted code"
GITHUB = re.compile(r"github\.com[:/](?P<owner>[^/\s]+)/(?P<repo>[^/\s]+?)(?:\.git)?/?$")
CODE_REF = re.compile(r"`(?P<ref>[^`\s]+)`")
HEAD_REF = re.compile(r"@HEAD(?:~\d+|\^)*")
PLAIN_KEY = re.compile(r"^[\w./\-]+$")


def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout


# --- Fingerprints ---------------------------------------------------------------------------

def blob_map(repo, files, ref=None):
    """{path: blob sha or 'deleted'} from a tree or commit, or from the working tree."""
    files = [clean_path(f) for f in files]
    out = {}
    if ref:
        code, tree = git(repo, "ls-tree", "-r", ref, "--", *files)
        if code != 0:
            raise ValueError(f"git ls-tree {ref} failed")
        have = {}
        for line in tree.splitlines():
            meta, _, name = line.partition("\t")
            have[clean_path(name.strip('"'))] = meta.split()[2]
        return {f: have.get(f, "deleted") for f in files}
    for f in files:
        if (repo / f).is_file():
            code, sha = git(repo, "hash-object", "--", f)
            out[f] = sha.strip() if code == 0 else "deleted"
        else:
            out[f] = "deleted"
    return out


def fmt_blobs(blobs):
    def key(p):
        return p if PLAIN_KEY.match(p) else '"' + p.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return "blobs: {" + ", ".join(f"{key(p)}: {v}" for p, v in blobs.items()) + "}"


# --- Reading and editing a walkthrough ---------------------------------------------------------

def read_walkthrough(path):
    text = Path(path).read_text(encoding="utf-8")
    lines = text.split("\n")
    end = front_matter_end([ln.rstrip("\r") for ln in lines])
    if not end:
        raise ValueError("no front matter")
    top = recall.parse_front_matter([ln.rstrip("\r") for ln in lines[1:end - 1]])
    if top is None or top["kompreni"].get("kind") != "walkthrough":
        raise ValueError("not a Kompreni walkthrough")
    return lines, end, top["kompreni"]


def key_extent(lines, end, key):
    """(first, last+1) line indexes of a top-level key of the kompreni: block (indent 2), or None."""
    start = None
    for i in range(1, end - 1):
        if re.match(rf"^  {key}\s*:", lines[i]):
            start = i
            break
    if start is None:
        return None
    stop = start + 1
    while stop < end - 1 and (not lines[stop].strip() or lines[stop].startswith("   ")
                              or lines[stop].startswith("  -")):
        stop += 1
    return start, stop


def set_key(lines, end, key, value_text):
    ext = key_extent(lines, end, key)
    if ext is None:
        raise ValueError(f"front matter has no kompreni.{key}")
    lines[ext[0]:ext[1]] = [f"  {key}: {value_text}"]
    return end - (ext[1] - ext[0]) + 1


def remove_drift_note(lines, end):
    """Remove the drift callout (qmd) or alert (md) from the body. Returns True if one was found."""
    for i in range(end, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("::: ") and DRIFT_TITLE in stripped:
            j = i + 1
            while j < len(lines) and lines[j].strip() != ":::":
                j += 1
            stop = j + 1
        elif stripped == "> [!WARNING]":
            j = i
            while j < len(lines) and lines[j].lstrip().startswith(">"):
                j += 1
            if DRIFT_TITLE not in "\n".join(lines[i:j]):
                continue
            stop = j
        else:
            continue
        if stop < len(lines) and not lines[stop].strip():
            stop += 1
        del lines[i:stop]
        return True
    return False


def rewrite_head_refs(lines, end, base):
    """@HEAD in a code block's location -> @<base>. Returns how many were rewritten."""
    n = 0
    for i in range(end, len(lines)):
        m = FENCE.match(lines[i].rstrip("\r"))
        if m and HEAD_REF.search(m.group(3)):
            lines[i], k = HEAD_REF.subn("@" + base[:7], lines[i])
            n += k
    return n


def origin_slug(repo):
    code, url = git(repo, "remote", "get-url", "origin")
    m = GITHUB.search(url.strip()) if code == 0 else None
    return (m["owner"], m["repo"]) if m else None


def on_remote(repo, commit):
    code, out = git(repo, "branch", "-r", "--contains", commit)
    return code == 0 and bool(out.strip())


def add_permalinks(lines, end, owner, repo_name, commit):
    """Turn `path:a-b` in prose into [`path:a-b`](permalink). Returns how many were linked."""
    base = f"https://github.com/{owner}/{repo_name}/blob/{commit}/"
    n, fence = 0, None

    def link(m):
        nonlocal n
        pm = PLAIN.fullmatch(m["ref"])
        if not pm:
            return m.group(0)
        a, b = pm["a"], pm["b"]
        n += 1
        frag = f"#L{a}" + (f"-L{b}" if b else "")
        return f"[`{m['ref']}`]({base}{clean_path(pm['path'])}{frag})"

    for i in range(end, len(lines)):
        raw = lines[i].rstrip("\r")
        fm = FENCE.match(raw)
        if fence:
            if fm and fm.group(2)[0] == fence[0] and len(fm.group(2)) >= len(fence) and not fm.group(3).strip():
                fence = None
            continue
        if fm:
            fence = fm.group(2)
            continue
        pieces, pos = [], 0
        for lm in MDLINK.finditer(raw):  # leave existing links alone
            pieces.append(CODE_REF.sub(link, raw[pos:lm.start()]))
            pieces.append(lm.group(0))
            pos = lm.end()
        pieces.append(CODE_REF.sub(link, raw[pos:]))
        new = "".join(pieces)
        if new != raw:
            lines[i] = new + lines[i][len(raw):]
    return n


def run_checker(repo, path, commit):
    script = Path(__file__).resolve().parent / "check_refs.py"
    p = subprocess.run([sys.executable, str(script), "--repo", str(repo), "--file", str(path), "--ref", commit],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout + p.stderr).strip()


# --- Sealing -------------------------------------------------------------------------------------

def seal_one(repo, path, commit_arg, dry_run, quiet_pending=False):
    """Returns (ok, message). ok=False means it couldn't be sealed."""
    try:
        rel = clean_path(str(Path(path).resolve().relative_to(repo)))
    except ValueError:
        rel = clean_path(str(path))
    try:
        lines, end, k = read_walkthrough(path)
    except (OSError, ValueError, recall.ParseError) as e:
        return False, f"{rel}: not sealed: {e}"
    tip, files, blobs = str(k.get("tip") or ""), k.get("files", []), k.get("blobs")
    dirty = bool(k.get("dirty"))
    notes = []

    if dirty:
        if commit_arg:
            code, full = git(repo, "rev-parse", "--verify", "-q", f"{commit_arg}^{{commit}}")
            if code != 0:
                return False, f"{rel}: not sealed: {commit_arg} isn't a commit in this repository"
            commit = full.strip()
            if blobs:
                have = blob_map(repo, files, commit)
                bad = [p for p in blobs if have.get(p) != blobs[p]]
                if bad:
                    return False, (f"{rel}: not sealed: at {commit[:7]} these files differ from what the "
                                   f"walkthrough describes: {', '.join(bad)}")
            else:
                notes.append("no blobs recorded: only the reference check at that commit verifies this")
        else:
            if not blobs:
                return False, (f"{rel}: not sealed: it has no kompreni.blobs, so the commit can't be found; "
                               "pass --commit <sha>")
            if not tip or git(repo, "cat-file", "-e", f"{tip}^{{commit}}")[0] != 0:
                return False, f"{rel}: not sealed: its tip isn't in this repository"
            commit, pending, diverged = recall.find_landing(repo, tip, blobs)
            if not commit:
                why = []
                if diverged:
                    why.append("committed with different contents (the code changed after the walkthrough "
                               "was written): " + ", ".join(diverged))
                if pending:
                    why.append("not committed yet: " + ", ".join(pending))
                tag = "diverged" if diverged else "pending"
                return False, f"{rel}: not sealed ({tag}): " + "; ".join(why or ["no commit matches"])
    else:
        commit = tip
        if not commit:
            return False, f"{rel}: not sealed: no tip recorded"

    out = list(lines)
    e = end
    if dirty:
        base = str(k.get("base") or "")
        old_commits = [str(c) for c in k.get("commits", [])]
        code, revs = git(repo, "rev-list", "--reverse", "--no-merges", f"{tip}..{commit}", "--", *files)
        new_commits = old_commits + [c for c in revs.split() if c not in old_commits]
        e = set_key(out, e, "dirty", "false")
        e = set_key(out, e, "tip", commit)
        e = set_key(out, e, "commits", "[" + ", ".join(new_commits) + "]")
        if remove_drift_note(out, e):
            notes.append("drift note removed")
        if base:
            rewrite_head_refs(out, e, base)

    slug = origin_slug(repo)
    if slug and on_remote(repo, commit):
        n = add_permalinks(out, e, slug[0], slug[1], commit)
        if n:
            notes.append(f"{n} link{'s' if n != 1 else ''} added")
    elif slug:
        notes.append("commit not pushed yet: run seal again after pushing to add GitHub links")
    elif not dirty:
        notes.append("no GitHub origin: nothing to link to")

    if out == lines:
        return True, f"{rel}: already up to date" + (f" ({'; '.join(notes)})" if notes else "")
    if dry_run:
        return True, f"{rel}: would be sealed to {commit[:7]}" + (f" ({'; '.join(notes)})" if notes else "")

    target = Path(path)
    tmp = target.with_name(target.stem + ".seal-tmp" + target.suffix)
    tmp.write_text("\n".join(out), encoding="utf-8", newline="")
    code, report = run_checker(repo, tmp, commit)
    if code != 0:
        tmp.unlink(missing_ok=True)
        return False, f"{rel}: not sealed: the reference check at {commit[:7]} failed, file left unchanged\n{report}"
    tmp.replace(target)
    verb = f"sealed to {commit[:7]}" if dirty else "updated"
    return True, f"{rel}: {verb}" + (f" ({'; '.join(notes)})" if notes else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    fp = sub.add_parser("fingerprint", help="print the blobs: line for FILE...")
    fp.add_argument("--repo", default=".")
    fp.add_argument("--ref", help="read from this tree or commit instead of the working tree")
    fp.add_argument("files", nargs="+", metavar="FILE")
    sl = sub.add_parser("seal", help="seal walkthroughs whose code has been committed")
    sl.add_argument("--repo", default=".")
    sl.add_argument("--commit", help="the commit to seal to (default: found from blobs)")
    sl.add_argument("--dry-run", action="store_true", help="say what would change; write nothing")
    sl.add_argument("--all", action="store_true", help="every walkthrough in the repository")
    sl.add_argument("files", nargs="*", metavar="WALKTHROUGH")
    args = ap.parse_args(argv)
    repo = Path(args.repo).resolve()
    if not repo.is_dir() or git(repo, "rev-parse", "--git-dir")[0] != 0:
        print(f"error: {repo} is not a git repository", file=sys.stderr)
        return 2

    if args.cmd == "fingerprint":
        try:
            print(fmt_blobs(blob_map(repo, args.files, args.ref)))
        except ValueError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        return 0

    if args.all == bool(args.files):
        print("error: give --all or one or more walkthrough paths", file=sys.stderr)
        return 2
    if args.all and args.commit:
        print("error: --commit goes with named walkthroughs, not --all", file=sys.stderr)
        return 2
    if args.all:
        records, skipped, _ = recall.load(repo)
        paths = [repo / r["path"] for r in records]
        for s in skipped:
            print(f"skipped: {s['path']}: {s['reason']}")
    else:
        paths = [Path(p) if Path(p).is_absolute() else Path.cwd() / p for p in args.files]
    failed = False
    for path in paths:
        if not path.is_file():
            print(f"error: {path} doesn't exist")
            failed = True
            continue
        ok, msg = seal_one(repo, path, args.commit, args.dry_run)
        if not ok and args.all and "(pending)" in msg:
            msg = msg.replace("not sealed (pending)", "waiting for a commit")
            ok = True
        print(msg)
        failed = failed or not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
