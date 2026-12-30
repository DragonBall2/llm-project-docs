"""What was said in this repository's Claude Code sessions, as plain text.

    python3 tools/transcript_text.py --out <file outside the repo> [--since 2026-12-30T14:00]
    python3 tools/transcript_text.py --self-check

Used by /docs-harvest; not part of the plugin. Keeps what the user typed (U) and what the
agent wrote (A). Drops tool calls and results, thinking, compaction summaries, subagents
and messages from other sessions. Times are UTC, as in the transcript.

The output is a private conversation: it refuses to write inside the repository.
"""
from __future__ import annotations

import argparse, json, re, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def texts(files: list[Path], since: str = "") -> list[tuple[str, str, str]]:
    out, seen = [], set()
    for f in files:
        for line in f.open(encoding="utf-8", errors="replace"):
            try:
                d = json.loads(line)
            except ValueError:
                continue  # a session still writing its last line
            if d.get("type") not in ("user", "assistant") or d.get("uuid") in seen:
                continue
            if d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            if (d.get("origin") or {}).get("kind", "human") != "human":
                continue
            seen.add(d.get("uuid"))  # a resumed session repeats earlier messages
            when = d.get("timestamp", "")[:16]
            if when < since:
                continue
            c = d["message"]["content"]
            t = c if isinstance(c, str) else "\n".join(b.get("text", "") for b in c if b.get("type") == "text")
            t = re.sub(r"<system-reminder>.*?</system-reminder>", "", t, flags=re.S).strip()
            if t:
                out.append((when, "U" if d["type"] == "user" else "A", t))
    return sorted(out, key=lambda x: x[0])


def self_check() -> None:
    def row(uuid, kind, content, **kw):
        return json.dumps({"type": kind, "uuid": uuid, "timestamp": kw.pop("ts", "2026-01-02T00:00:00Z"),
                           "message": {"content": content}, **kw})
    rows = [row("1", "user", "old", ts="2026-01-01T00:00:00Z"),
            row("2", "user", "keep <system-reminder>x</system-reminder>", origin={"kind": "human"}),
            row("2", "user", "repeated"), row("3", "user", "peer", origin={"kind": "peer"}),
            row("4", "user", "summary", isCompactSummary=True), row("5", "user", [{"type": "tool_result"}]),
            row("6", "assistant", [{"type": "thinking", "thinking": "t"}, {"type": "text", "text": "said"}]),
            '{"type": "user", "uu']
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "s.jsonl"
        p.write_text("\n".join(rows), encoding="utf-8")
        got = [(k, t) for _, k, t in texts([p], "2026-01-02")]
    assert got == [("U", "keep"), ("A", "said")], got
    print("ok")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--since", default="", help="UTC, YYYY-MM-DD or YYYY-MM-DDTHH:MM")
    ap.add_argument("--self-check", action="store_true")
    a = ap.parse_args()
    if a.self_check:
        self_check()
        return 0
    if not a.out:
        ap.error("--out is required")
    out = Path(a.out).resolve()
    if out.is_relative_to(ROOT):
        print("refusing to write a conversation inside the repository", file=sys.stderr)
        return 1
    # ponytail: sessions opened in a worktree or subfolder have their own folder and are not read
    folder = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
    files = sorted(folder.glob("*.jsonl"))
    if not files:
        print(f"no transcripts in {folder}", file=sys.stderr)
        return 1
    rows = texts(files, a.since)
    out.write_text("\n\n".join(f"[{w}] {k}: {t}" for w, k, t in rows), encoding="utf-8")
    out.chmod(0o600)
    print(f"{len(files)} session(s), {len(rows)} messages, {sum(len(t) for *_, t in rows)} chars"
          + (f", {rows[0][0]} to {rows[-1][0]} UTC" if rows else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
