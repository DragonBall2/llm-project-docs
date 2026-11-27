"""Is a docs/ wiki actually following the code? Read from git history only.

    python3 tools/wiki_health.py <repo> [--window 10] [--since 2026-10-01] [--json]

Not part of the plugin. It measures, for one repository that ran /project-docs-setup:

- size: pages and `> ⚠️` traps at setup and now
- follow-through: each time a commit changed code that a page cites, was that page
  touched within the next N commits (default 10), and was its `verified_at` moved?
- body edits that left `verified_at` where it was (the gap 1.9.0 targeted)
- the linter's verdict now (stale / unverified / problems)

Sources are taken from the pages as they are now, not as they were at each commit; a page
added later counts only for commits after it existed.
"""
from __future__ import annotations

import argparse, importlib.util, json, re, subprocess, sys
from collections import defaultdict
from pathlib import Path

LINT = Path(__file__).resolve().parent.parent / "plugin/scripts/lint.py"
spec = importlib.util.spec_from_file_location("lint", LINT)
lint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lint)


def git(root: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=false", *a],
                          capture_output=True, text=True, check=True).stdout


def is_code(path: str) -> bool:
    return not (path.startswith(("docs/", ".claude/")) or path == "CLAUDE.md")


def is_page(path: str) -> bool:
    p = Path(path)
    return (path.startswith("docs/") and p.suffix == ".md" and p.stem not in lint.META_PAGES
            and "raw" not in p.parts)


def pages_at(root: Path, ref: str) -> tuple[int, int]:
    """(pages, ⚠️ traps) in docs/ at a commit."""
    files = [f for f in git(root, "ls-tree", "-r", "--name-only", ref, "--", "docs").splitlines() if is_page(f)]
    traps = 0
    for line in git(root, "grep", "-h", "-E", r"^>\s*⚠", ref, "--", "docs").splitlines() if files else []:
        traps += 1
    return len(files), traps


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--window", type=int, default=10, help="commits after a code change to look for the page update")
    ap.add_argument("--since", help="only code changes on or after this date (YYYY-MM-DD)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    root = Path(git(Path(a.repo), "rev-parse", "--show-toplevel").strip())

    setup = git(root, "log", "--diff-filter=A", "--format=%H %cs", "--", "docs/CLAUDE.md").split()
    if not setup:
        print("no docs/CLAUDE.md in history: setup never ran here", file=sys.stderr)
        return 1
    setup_sha, setup_day = setup[-2], setup[-1]

    # Current pages and what they cite.
    cites: dict[str, list[str]] = {}
    for p in (root / "docs").rglob("*.md"):
        rel = p.relative_to(root).as_posix()
        if is_page(rel):
            cites[rel] = lint.code_sources(lint.frontmatter(p.read_text(encoding="utf-8", errors="replace")) or "")

    def pages_for(code_file: str) -> list[str]:
        return [pg for pg, srcs in cites.items()
                if any(code_file == s.rstrip("/") or code_file.startswith(s.rstrip("/") + "/") for s in srcs)]

    # One walk: files per commit, plus which page files had verified_at / body lines changed.
    log = git(root, "log", "--reverse", "--topo-order", "-U0", "--format=@@WH@@%H %cs",
              "-p", f"{setup_sha}..HEAD")
    commits: list[dict] = []
    for chunk in log.split("@@WH@@")[1:]:
        head, _, rest = chunk.partition("\n")
        sha, day = head.split()
        c = {"sha": sha, "day": day, "files": set(), "stamped": set(), "body": set()}
        cur = None
        for line in rest.splitlines():
            m = re.match(r"^diff --git a/(.+?) b/(.+)$", line)
            if m:
                cur = m.group(2)
                c["files"].add(cur)
                continue
            if cur and is_page(cur) and line[:1] in "+-" and not line.startswith(("+++", "---")):
                if re.match(r"^[+-]verified_at:", line):
                    c["stamped"].add(cur)
                elif not re.match(r"^[+-](updated|created|title|type):", line):
                    c["body"].add(cur)
        commits.append(c)

    # Follow-through per (code commit, page it cites).
    events = followed = stamped = 0
    per_month: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for i, c in enumerate(commits):
        if a.since and c["day"] < a.since:
            continue
        hit = {pg for f in c["files"] if is_code(f) for pg in pages_for(f)}
        later = commits[i:i + 1 + a.window]
        for pg in hit:
            if not any(pg in x["files"] for x in commits[:i + 1]) and not git(
                    root, "ls-tree", "--name-only", c["sha"], "--", pg).strip():
                continue  # page did not exist yet
            events += 1
            f = any(pg in x["files"] for x in later)
            s = any(pg in x["stamped"] for x in later)
            followed += f
            stamped += s
            m = per_month[c["day"][:7]]
            m[0] += 1; m[1] += f; m[2] += s

    body_edits = sum(len(c["body"]) for c in commits)
    body_unstamped = sum(len(c["body"] - c["stamped"]) for c in commits)
    pages0, traps0 = pages_at(root, setup_sha)
    pages1, traps1 = pages_at(root, "HEAD")
    verdict = json.loads(subprocess.run([sys.executable, str(LINT), "--root", str(root), "--json"],
                                        capture_output=True, text=True).stdout or "{}")
    code_commits = sum(any(is_code(f) for f in c["files"]) for c in commits)
    docs_commits = sum(any(is_page(f) for f in c["files"]) for c in commits)
    out = {
        "repo": root.name, "setup": f"{setup_sha[:7]} {setup_day}",
        "commits_since_setup": len(commits), "code_commits": code_commits, "page_commits": docs_commits,
        "pages": [pages0, pages1], "traps": [traps0, traps1],
        "code_changes_citing_a_page": events,
        "page_touched_within_window": followed, "verified_at_moved_within_window": stamped,
        "page_body_edits": body_edits, "body_edits_without_moving_verified_at": body_unstamped,
        "stale_now": verdict.get("stale"), "unverified_now": verdict.get("unverified"),
        "problems_now": verdict.get("problems"),
        "by_month": {k: dict(zip(("events", "touched", "stamped"), v)) for k, v in sorted(per_month.items())},
    }
    if a.json:
        print(json.dumps(out, ensure_ascii=False))
        return 0
    pct = lambda n, d: f"{n}/{d} ({100 * n // d}%)" if d else "0/0"
    print(f"{out['repo']}: set up {out['setup']}, {len(commits)} commits since "
          f"({code_commits} touch code, {docs_commits} touch pages)")
    print(f"  pages {pages0} -> {pages1}, ⚠️ traps {traps0} -> {traps1}")
    print(f"  code change cites a page, page touched within {a.window} commits: {pct(followed, events)}")
    print(f"  ... and verified_at moved:                                {pct(stamped, events)}")
    print(f"  page body edits that left verified_at:                    {pct(body_unstamped, body_edits)}")
    print(f"  now: {out['stale_now']} stale, {out['unverified_now']} unverified, {out['problems_now']} problems")
    for k, v in out["by_month"].items():
        print(f"    {k}: {pct(v['touched'], v['events'])} touched, {pct(v['stamped'], v['events'])} stamped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
