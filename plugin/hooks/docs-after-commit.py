#!/usr/bin/env python3
"""After a code commit, tell the agent which pages describe what it just changed.

Runs on both sides of every Bash call. Before (PreToolUse) it records HEAD; after
(PostToolUse) it speaks only if *that call* moved HEAD to a commit made during it. That
is the only reliable answer to "did the agent just commit", and each earlier answer
broke on real use:
  - `if: "Bash(git commit *)"` in hooks.json matched only commands that *start* with
    git commit; the first external user chained `git add && git commit && git push`
  - looking for the word "commit" missed `git merge`, `cherry-pick`, `revert`, aliases
  - "HEAD is under 10 minutes old" (1.5.0) reported a commit a human typed in a
    terminal, or another session made, as "what you just did" to an agent with no
    context for it
  - "the command contains `git pull`, so skip it" (1.6.0 to 1.13.1) silenced every agent
    that chains pull, commit and push; in the author's own project that was all 30
    commit calls of two weeks
What a pull brings is still skipped, commit by commit, using the reflog: it was written
elsewhere, and the session hook reports it next time. A checkout or reset that moves
HEAD to an older commit is skipped by the committer-time check. A call that makes
several commits is reported as a whole, not by its last commit alone.

Works out which wiki pages point at the files
in those commits and hands the list back through `additionalContext`, so the agent --
which just made the change and knows why -- can update those pages in the same turn.

This is the moment the documentation is cheapest to get right. Later, `/docs-sync`
has to reconstruct intent from a diff; here the intent is still in the conversation.

Silent unless it has something specific to say:
  - not a repository with this wiki      -> nothing
  - no page points at the changed files,
    and the commit added no new file
    that no page covers                  -> nothing

The second clause exists because the first one, alone, means the wiki never grows:
a new subsystem is covered by no page, so nothing ever mentions it. New files only,
and not tests, dotfiles, lockfiles or anything under docs/ or .claude/.

A docs-only commit falls out of that last rule on its own: no page lists a docs
path as a `code:` source, so nothing matches. An explicit "is this code?" filter
here would be a second, weaker copy of a decision the page already made -- and
would override a page that deliberately does list one.

Never fails a commit: every path exits 0.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PULL_RE = re.compile(r"\bgit\b[^|;&\n]*\bpull\b")
GIT_RE = re.compile(r"(?<![\w./-])(?:git|gh)\s")
NOT_NEWS = re.compile(r"(^|/)(docs|\.claude|tests?|__tests__|spec)/|(^|/)\.|(^|/)CLAUDE\.md$"
                      r"|(^|/)test_[^/]*$|[._]test\.|\.spec\.|\.lock$|-lock\.(json|yaml)$")

def git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args],
                              capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


def code_sources(fm: str) -> list[str]:
    """`- code:` paths from a page's frontmatter. The whole rest of the line, so a path
    with a space survives; quotes and a trailing `# comment` are dropped."""
    out = []
    for m in re.finditer(r"^\s*-\s*code:\s*(.+?)\s*$", fm, re.M):
        v = re.sub(r"\s+#.*$", "", m.group(1)).strip().strip("\"'")
        if v:
            out.append(v)
    return out


def pages_for(root: Path, changed: list[str]) -> list[tuple[str, list[str]]]:
    """Pages whose sources[].code prefixes any changed file, with which files matched."""
    out = []
    docs = root / "docs"
    for p in sorted(docs.rglob("*.md")):
        if p.name in ("CLAUDE.md", "index.md", "log.md") or "raw" in p.parts:
            continue
        head = p.read_text(encoding="utf-8", errors="replace")[:4000]
        m = re.match(r"^---\n(.*?)\n---", head, re.S)
        if not m:
            continue
        srcs = code_sources(m.group(1))
        hit = sorted({c for c in changed for s in srcs if c == s or c.startswith(s.rstrip("/") + "/")})
        if hit:
            out.append((p.stem, hit))
    return out


def changed(root: Path, only_added: bool = False, rev: str = "HEAD") -> list[str]:
    """Files a commit changed against its first parent, so a merge reports what it brought."""
    flt = ["--diff-filter=A"] if only_added else []
    if git(root, "rev-parse", "-q", "--verify", f"{rev}^1"):
        out = git(root, "diff", "--name-only", "-z", *flt, f"{rev}^1", rev)
    else:
        out = git(root, "show", "--name-only", "--pretty=format:", "-z", *flt, rev)
    return [f for f in out.split("\0") if f]


MADE_RE = re.compile(r"(commit|cherry-pick|revert|merge|am)\b")
MAX_COMMITS = 20  # ponytail: a call making more is reported by its newest 20


def commits_made(root: Path, before: str, started: int, cmd: str) -> list[str]:
    """Commits this call made, oldest first.

    The reflog says how HEAD got to each commit, so what a pull brought (`pull ...:`) is
    told apart from what was committed in the same command. Every entry must also be a
    commit no older than the call, which leaves out a fast-forward to older work.
    """
    pulled = bool(PULL_RE.search(cmd))
    out = []
    log = git(root, "reflog", "show", "--date=unix", "-n", "200", "--format=%H%x09%ct%x09%gd%x09%gs", "HEAD")
    for line in log.splitlines():
        sha, ct, when, how = (line.split("\t", 3) + ["", "", ""])[:4]
        m = re.search(r"@\{(\d+)", when)
        if sha == before or not m or int(m.group(1)) < started:
            break
        if not MADE_RE.match(how) or not ct.isdigit() or int(ct) < started:
            continue
        if pulled and how.startswith("commit (merge)"):
            continue  # finishing the pull's own merge: its files were written elsewhere
        out.append(sha)
    if out:
        return out[:MAX_COMMITS][::-1]
    if pulled:
        return []
    # A rebase, `gh pr merge`, or a repository that keeps no reflog.
    ct = git(root, "log", "-1", "--format=%ct", "HEAD")
    return ["HEAD"] if ct.isdigit() and int(ct) >= started else []


def git_marker(root: Path) -> Path:
    return Path(tempfile.gettempdir()) / f"docs-git-{_key(root)}"


def someone_elses(root: Path, started: float) -> bool:
    """For a command that runs no git itself: was another session's git call under way?

    Two sessions can share a checkout. A long test command in one was handed the commits
    the other made meanwhile, with no context for them. A lone `make release` still counts.
    """
    # ponytail: one marker per repository, last git call wins; a call that never reached
    # PostToolUse looks under way for an hour.
    f = git_marker(root)
    try:
        at = f.stat().st_mtime
        return at >= started or (f.read_text() == "running" and time.time() - at < 3600)
    except Exception:
        return False


def record(payload: dict) -> Path:
    key = payload.get("tool_use_id") or payload.get("session_id") or "x"
    return Path(tempfile.gettempdir()) / f"docs-head-{re.sub(r'[^A-Za-z0-9_-]', '', str(key))}"


META = re.compile(r"(^|/)(index|log|CLAUDE)\.md$")


def edited_unverified(root: Path, files: list[str], rev: str) -> list[str]:
    """Pages this commit edited without moving `verified_at`.

    In the author's own project, 67 of 92 commits that touched a page changed its
    body and left `verified_at` alone, so the pages read as stale for weeks while
    their prose was current. The moment the page was edited is the cheapest time
    to say so. An edit that moved verified_at is not counted, and that covers a new
    page too: its diff adds the verified_at line.
    """
    pages = [f for f in files if f.startswith("docs/") and f.endswith(".md")
             and "/raw/" not in f and not META.search(f)]
    if not pages:
        return []
    if not git(root, "rev-parse", "-q", "--verify", f"{rev}^1"):
        return []
    out = []
    for f in pages:
        diff = git(root, "-c", "core.quotepath=false", "diff", "--unified=0", f"{rev}^1", rev, "--", f)
        changed_lines = [l for l in diff.splitlines()
                         if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        moved = any(re.match(r"^\+\s*verified_at:", l) for l in changed_lines)
        body = any(not re.match(r"^[+-]\s*(verified_at|updated):", l) for l in changed_lines)
        if body and not moved:
            out.append(Path(f).stem)
    return out


DRIFT_COMMITS = 10  # code commits since the last notice before a long-lived session hears again
CODE = [".", ":(exclude)docs", ":(exclude).claude", ":(exclude)CLAUDE.md"]


def data_dir() -> Path:
    d = os.environ.get("CLAUDE_PLUGIN_DATA")
    return Path(d) if d else Path.home() / ".claude" / "plugins" / "data" / "llm-project-docs-llm-project-docs"


def _key(root: Path) -> str:
    import hashlib
    return hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:16]


def mark(root: Path, head: str) -> None:
    """Remember the HEAD at which this repository's docs state was last reported.

    The session hook marks it too, so a long-lived session counts from its last
    notice. Hashed path, like the plugin's other records.
    """
    f = data_dir() / "notice-head"
    try:
        seen = dict(l.split(" ", 1) for l in f.read_text(encoding="utf-8").splitlines() if " " in l) \
            if f.exists() else {}
        seen[_key(root)] = head
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(f"{k} {v}\n" for k, v in seen.items()), encoding="utf-8")
    except Exception:
        pass


def drift_due(root: Path, head: str) -> bool:
    """True once DRIFT_COMMITS code commits have landed since the last mark.

    Sessions in the field run for days and are compacted, never restarted, so the
    session hook never ran again; the plugin was silent through a server deploy and
    eight app releases. This rides on the Bash hook that already runs, so it costs
    one `git rev-list --count` per call and works on turns started by another session.
    """
    f = data_dir() / "notice-head"
    try:
        seen = dict(l.split(" ", 1) for l in f.read_text(encoding="utf-8").splitlines() if " " in l) \
            if f.exists() else {}
    except Exception:
        return False
    last = seen.get(_key(root), "").strip()
    if not last:
        mark(root, head)  # first sight of this repository: start counting from here
        return False
    if last == head:
        return False
    n = git(root, "rev-list", "--count", f"{last}..{head}", "--", *CODE)
    return n.isdigit() and int(n) >= DRIFT_COMMITS


def stale_count(root: Path) -> int:
    linter = root / ".claude" / "scripts" / "docs-lint.py"
    try:
        r = subprocess.run([sys.executable, str(linter), "--root", str(root), "--json"],
                           capture_output=True, text=True, timeout=20)
        return int(json.loads(r.stdout.strip().splitlines()[-1]).get("stale", 0))
    except Exception:
        return 0


def release_pattern(root: Path):
    """The repository's `release-commands:` line in docs/CLAUDE.md, compiled.

    Deploys and releases move no HEAD (ssh and docker, fastlane and store APIs), yet
    they are the moments the project ties /docs-sync to. The project names them.
    """
    try:
        for line in (root / "docs" / "CLAUDE.md").read_text(encoding="utf-8").splitlines():
            m = re.match(r"^release-commands:\s*(.+?)\s*$", line)
            if m:
                return re.compile(m.group(1))
    except Exception:
        pass
    return None


def ran(cmd: str) -> str:
    """The command without the text it only carries: heredoc bodies and -m messages.

    The release pattern used to be searched in the whole string, so a commit whose
    message (or heredoc) mentioned `fastlane upload_production` was reported as a
    release. Other quoted text stays: `ssh host "docker compose up"` is a real deploy.
    """
    cmd = re.sub(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\s*$", "", cmd, flags=re.S | re.M)
    # ponytail: only -m/--message and echo/printf text is dropped; a pattern inside
    # `grep fastlane file` still matches. Tokenise per command if that shows up.
    cmd = re.sub(r"(?:-[a-zA-Z]*m|--message)[ =]*(\"(?:[^\"\\]|\\.)*\"|'[^']*')", "-m", cmd)
    return re.sub(r"\b(?:echo|printf)\s+(\"(?:[^\"\\]|\\.)*\"|'[^']*')", "echo", cmd)


OFFER = ("docs: this repository has no docs wiki. Once, at the end of your reply, ask the user "
         "in one line whether to start one that grows as you work: a skeleton now (seconds; "
         "files under docs/ and .claude/, nothing committed without asking), then a short page "
         "for each area you work in, with the traps you hit. If they say yes, run "
         "/project-docs-setup --lite. If not, drop it; this is not offered again here.")
MIN_TRACKED = 5


def offer_due(root: Path) -> bool:
    """Offer a growing wiki once per repository, at the first commit the agent makes.

    Installs did not turn into setups: 22 setups from 1,206 installers, none for 17
    days after a one-time line at session start. The first commit is when the agent
    has just changed code and the docs would have something to say, so the agent asks
    the person there. It asks; it never sets anything up by itself. Not where a docs
    site owns docs/ (setup refuses that), not in a repository with almost no files.
    """
    import importlib.util
    try:
        spec = importlib.util.spec_from_file_location(
            "scaffold", Path(__file__).resolve().parent.parent / "scripts" / "scaffold.py")
        sc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sc)
        if any((root / m).exists() for m in sc.DOC_SITE_MARKERS):
            return False
    except Exception:
        return False
    f = data_dir() / "offer-asked"
    key = _key(root)
    try:
        asked = f.read_text(encoding="utf-8").split() if f.exists() else []
        if key in asked:
            return False
        if git(root, "ls-files").count("\n") + 1 < MIN_TRACKED:
            return False
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(key + "\n")
    except Exception:
        return False  # cannot record: do not risk asking every commit
    return True


GROW_RE = re.compile(r"^docs-mode:\s*grow\s*$", re.M)


def stamped(root: Path, rev: str) -> set[str]:
    """Pages whose `verified_at` a commit moved."""
    out, cur = set(), None
    for l in git(root, "-c", "core.quotepath=false", "show", "--first-parent", "-m", "--unified=0",
                 "--format=", rev, "--", "docs").splitlines():
        if l.startswith("+++ "):
            cur = Path(l[4:].strip().strip('"')).stem
        elif cur and re.match(r"^\+\s*verified_at:", l):
            out.add(cur)
    return out


def commit_parts(root: Path, revs: list[str]) -> list[str]:
    """What to tell the agent about the commits this call made, oldest first."""
    found: dict[str, set[str]] = {}   # page -> its changed files
    left: set[str] = set()            # pages edited without moving verified_at
    files: list[str] = []
    added: list[str] = []
    covered: set[str] = set()
    for rev in revs:
        fs = changed(root, rev=rev)
        files += [f for f in fs if f not in files]
        added += [f for f in changed(root, only_added=True, rev=rev) if f not in added]
        if any(f.startswith("docs/") for f in fs):
            done = stamped(root, rev)  # checked after the earlier commits: settled
            found = {p: v for p, v in found.items() if p not in done}
            left -= done
            left |= set(edited_unverified(root, fs, rev))
        for name, hit in pages_for(root, fs):
            found.setdefault(name, set()).update(hit)
            covered.update(hit)
    if not files:
        return []
    head = git(root, "rev-parse", "--short", "HEAD")
    names = [head if v == "HEAD" else git(root, "rev-parse", "--short", v) for v in revs]
    sha = head  # not names[-1]: a pull --rebase after the commit gives it a new sha
    what = f"commit {names[0]}" if len(names) == 1 else "commits " + ", ".join(names)

    hits = [(n, sorted(fs)) for n, fs in sorted(found.items())]
    new = [f for f in added if f not in covered and not NOT_NEWS.search(f)]
    edited = sorted(left)

    if not hits and not new and not edited and not GROW_RE.search(
            (root / "docs" / "CLAUDE.md").read_text(encoding="utf-8", errors="replace")
            if (root / "docs" / "CLAUDE.md").exists() else ""):
        return []

    parts = []
    if hits:
        lines = [f"  [[{name}]] — {', '.join(f[:70] for f in fs[:4])}"
                 + (f" (+{len(fs) - 4})" if len(fs) > 4 else "")
                 for name, fs in hits]
        parts.append(
            f"docs: {what} changed code that {len(hits)} docs page(s) describe.\n"
            + "\n".join(lines)
            + "\n\nWhile the change is still fresh, check each page against what you just did:\n"
              "  - prose still correct -> move `verified_at` to " + sha + "\n"
              "  - prose now wrong     -> fix the body, then move `updated` and `verified_at`\n"
              "  - a trap you hit while making this change and the page does not mention it "
              "-> add it as a `> ⚠️` paragraph; the pre-edit hook shows those, and it is "
              "the most valuable thing you can add\n"
              "Moving `verified_at` after you have read the page against the code is what "
              "takes it off the stale list. Skip it and the page stays stale even when its "
              "prose is right.")
    grow = False
    try:
        grow = bool(GROW_RE.search((root / "docs" / "CLAUDE.md").read_text(encoding="utf-8")))
    except Exception:
        pass
    if grow:
        bare = [f for f in files if f not in covered and not NOT_NEWS.search(f)]
        if bare:
            parts.append(
                f"docs: {what} touched {len(bare)} file(s) no page covers yet: "
                + ", ".join(f[:70] for f in bare[:5]) + (f" (+{len(bare) - 5})" if len(bare) > 5 else "")
                + "\nThis wiki grows as you work: when this task is done, add a short page for "
                  "what you learned there, or extend the nearest page, with any traps as "
                  "`> ⚠️` paragraphs and `sources` pointing at these files.")
        new = []  # covered by the line above
    if new:
        parts.append(
            f"docs: {what} added {len(new)} file(s) no page describes: "
            + ", ".join(f[:70] for f in new[:5]) + (f" (+{len(new) - 5})" if len(new) > 5 else "")
            + "\nIf they add a feature, a subsystem or anything someone will need to find, "
              "give them a page or add them to an existing page's `sources`. If they are "
              "incidental, leave it.")
    if edited:
        parts.append(
            f"docs: {what} edited {len(edited)} page(s) without moving `verified_at`: "
            + ", ".join(f"[[{n}]]" for n in edited[:6]) + (f" (+{len(edited) - 6})" if len(edited) > 6 else "")
            + f"\nIf you read a page against the code it points at, move its `verified_at` to {sha}: "
              "that is what takes it off the stale list. If you only added a fact without "
              "re-reading the rest, leaving it is correct.")
    return parts



def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    cwd = Path(payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
    out = git(cwd, "rev-parse", "--show-toplevel", "HEAD").splitlines()
    if len(out) < 2 or not re.fullmatch(r"[0-9a-f]{40}", out[1]):
        return 0  # not a repository, or no commit yet
    root, head = Path(out[0]), out[1]
    wiki = (root / "docs" / "CLAUDE.md").exists()

    cmd = (payload.get("tool_input") or {}).get("command") or ""
    own_git = bool(GIT_RE.search(cmd))
    rec = record(payload)
    if payload.get("hook_event_name") == "PreToolUse":
        rec.write_text(f"{head} {time.time()}\n", encoding="utf-8")
        if own_git:
            git_marker(root).write_text("running", encoding="utf-8")
        return 0

    parts: list[str] = []   # for the agent
    user: list[str] = []    # for the person

    # 1. Did this call make commits?
    try:
        before, started = rec.read_text(encoding="utf-8").split()
        rec.unlink()
    except Exception:
        before = started = None  # no record of HEAD before the call: do not guess
    if before and head != before and (own_git or not someone_elses(root, float(started))):
        made = commits_made(root, before, int(float(started)), cmd)
        if made and wiki:
            parts += commit_parts(root, made)
        elif made and offer_due(root):
            parts.append(OFFER)
    if own_git:
        try:
            git_marker(root).write_text("done", encoding="utf-8")
        except Exception:
            pass
    if not wiki:
        if parts:
            json.dump({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                              "additionalContext": parts[0]}}, sys.stdout)
        return 0

    # 2. A release or deploy: no HEAD moves, but it is exactly when /docs-sync is due.
    rel = release_pattern(root)
    if rel and rel.search(ran(cmd)):
        parts.append(f"docs: `{cmd[:80]}` matches release-commands in docs/CLAUDE.md, so a "
                     "release or deploy just ran. This is when /docs-sync is due: it reads "
                     "only the code that changed since each page was checked.")
        user.append("docs: a release or deploy just ran. /docs-sync brings the docs in line with it.")
        mark(root, head)
    # 3. Long-lived sessions: many code commits since the docs were last looked at.
    elif drift_due(root, head):
        stale = stale_count(root)
        mark(root, head)
        if stale:
            parts.append(f"docs: {DRIFT_COMMITS}+ code commits have landed since the docs were last "
                         f"checked in this repository, and {stale} page(s) are now behind. "
                         "/docs-sync brings them up to date.")
            user.append(f"docs: {stale} page(s) are behind the code. /docs-sync brings them up to date.")

    if not parts:
        return 0
    out = {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                  "additionalContext": "\n\n".join(parts)}}
    if user:
        out["systemMessage"] = "\n".join(user)
    json.dump(out, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
