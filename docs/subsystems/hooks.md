---
title: Three hooks: what each one sees and why they stay separate
type: subsystem
created: 2026-09-24
updated: 2026-12-30
sources:
  - code: plugin/hooks/
verified_at: b0f7067
---

# Hooks

The manifest `plugin/hooks/hooks.json` registers three command hooks. All three share the rules in
[[hooks-never-fix]]: they name things, never edit, never fail, and say nothing when there
is nothing specific to say.

| Event | Script | Sees | Says |
|---|---|---|---|
| SessionStart (`startup\|resume\|compact\|clear`) | docs-notice.py | everything the other two cannot | stale and problem pages, furthest behind first; an outdated linter copy; once per repo without a wiki, the setup hint |
| PreToolUse + PostToolUse on Bash | docs-after-commit.py | commits **this Bash call** made | pages whose sources are in that commit, new files no page covers, and what to check |
| PreToolUse `Edit\|Write\|MultiEdit` | docs-before-edit.py | the file about to change | the ⚠️ paragraphs of pages covering that file |

## Why three and not one

The commit hook only fires for commits the agent makes through Bash. It cannot see a
commit typed in a terminal, a `git pull` of a teammate's work, a merge from another
worktree or branch, or drift that predates the wiki. gwiroman had 24 merges in its last
200 commits and three worktrees, so that blind spot is not theoretical. SessionStart is the
net under it: it runs the vendored linter with `--json` and reads counts.

The edit hook is the reading side. The other two say which pages went stale *after* the
fact. A wiki full of "this bit us" notes is worth nothing if the page is not open when the
code is touched, and usually it is not, so the ⚠️ lines come to the edit instead.

## Mechanics worth knowing

- The session hook calls the target repo's own `.claude/scripts/docs-lint.py`, not the
  plugin's own copy, with a 30 s timeout (`plugin/hooks/docs-notice.py:47`). A linter
  slower than that means the hook silently says nothing. That happened; see [[lint]]
- A trap is a paragraph that **starts** with `⚠️`. A page that says "each issue lives as a
  `⚠️` paragraph" is prose about traps, and showing it before an edit was noise (seen in
  an end-to-end setup)
- The edit hook skips `⚠️` inside fenced code blocks (examples, not traps) and cuts each
  trap at 300 characters; the page holds the rest. One 1,000-character trap made a
  1,280-character message before
> ⚠️ Plain stdout from a SessionStart hook reaches **only the agent**; the user never sees
> it. Only `systemMessage` is shown on screen. Until 1.10.0 the stale-pages notice was
> plain output: the author's own project showed "31 pages stale" to agents for weeks, the
> user never saw it, and `/docs-sync`, which the user runs, was never run. Now the user
> gets one line as `systemMessage` when the state changed since it was last shown, and the
> agent gets the full list as `additionalContext` every session.

- Since 1.11.0 the session hook also runs on `compact` and `clear`. Sessions in the field
  ran for days, compacted and never restarted, and never heard it again
- In a repository with no wiki, the Bash hook records HEAD too and, at the agent's first
  commit there, tells the agent to ask the user once whether to start a wiki that grows
  as you work (`/project-docs-setup --lite`). Not where a docs site owns `docs/`, not in
  a repository with under five files, never twice (`offer-asked`, hashed keys)
- In grow mode (`docs-mode: grow` in the contract) the commit hook names every touched
  file no page covers yet, not only new ones, and asks for a short page when the task is
  done
- The Bash hook adds two checks after every call, both said to the user and the agent:
  a command matching the repository's `release-commands:` line (a deploy moves no
  commit, yet it is when `/docs-sync` is due), and 10 code commits since the docs state was
  last reported (`notice-head` in `CLAUDE_PLUGIN_DATA`, marked by both hooks). It rides on
  the Bash hook rather than UserPromptSubmit: no extra process, and it works on turns that
  another session started

> ⚠️ Plugin behaviour that lives in a long-lived session needs a trigger inside the
> session. gwiroman had one server deploy and eight app releases in three days with no
> `/docs-sync`; every hook worked as designed and none spoke at the moment that mattered.
> The field report is in `docs/raw/2026-10-26_gwiroman-field-report.md`.

- The session hook names up to three problems from the linter's `problem_list` instead of
  only counting them, and gives no setup hint where a doc-site generator owns `docs/`
  (it reads the scaffold's own marker list, so the hint and the refusal cannot disagree)
- The session hook's one exception to silence is the setup hint. Day one in the directory:
  756 accounts installed, 12 used it, because installing does nothing until setup runs in a
  repo and every hook is silent without a wiki. The hint goes out as `systemMessage` (to
  the user, not the agent, so the agent never starts a setup unasked), only in a git repo
  with at least 5 tracked files and no `docs/CLAUDE.md`, once per repository. The record
  lives in `CLAUDE_PLUGIN_DATA` as hashed paths; if it cannot be written, nothing is shown.
  Seen live 2026-10-03 on v2.1.288: the user sees `SessionStart:startup says: <message>`
  under the session banner, and the agent did not act on it
- The commit hook runs on both sides of every Bash call. Before, it records HEAD (keyed by
  `tool_use_id`); after, it reports every commit that call made: reflog entries since the
  record whose action is a commit, merge, cherry-pick or revert, and whose committer time
  is not older than the record. Each earlier rule broke on real use: an
  `if:` pattern missed chained commands, the word "commit" missed merges and
  cherry-picks, and "HEAD under 10 minutes old" (1.5.0 only) reported a commit typed in
  a terminal as the agent's own. What a `git pull` brings is skipped, since it was written
  elsewhere. A merge is diffed against its first parent. A page whose `verified_at` a
  later commit of the same call moved is settled and not named

> ⚠️ Do not skip a call because its command contains `git pull`. 1.6.0 to 1.13.1 did, and
> agents that chain pull, commit and push never heard anything: in gwiroman all 30 commit
> calls from 2026-12-17 to 12-30, and 8 pages went stale. Silence looks the same as
> "nothing to say", so nobody noticed for weeks. Judge each commit by its reflog entry.

- Two sessions can share one checkout, and a long command in one sees the other's commits
  move HEAD. For a command that runs no git itself, the hook stays silent if another git
  call was under way (`docs-git-<hash>` in the temp dir). Two overlapping calls that both
  run git are still both told

- It names pages a commit **edited without moving `verified_at`** (1.9.0), docs-only
  commits included. In gwiroman, 67 of 92 page-touching commits did exactly that and 31
  of 33 pages read stale while their prose was current. An edit that moves
  `verified_at` is silent, and so is a new page, whose diff adds the line

> ⚠️ Say what an action is for, not only when not to do it. The commit notice used to end
> with "do not move `verified_at` without checking"; after it, agents edited docs 69% of
> the time and moved the sha 33%. It now says moving it is what takes the page off the
> stale list.

- It also names files the commit **added** that no page covers. Without that, the wiki
  could only ever be corrected, never grown: a new subsystem matches no page's sources, so
  nothing mentioned it. Tests, dotfiles, lockfiles and anything under `docs/` or
  `.claude/` are left out, and an edit to an existing uncovered file stays silent
- The session hook resolves the repository root with git, like the other two. Before
  1.5.0 it used the folder the session was opened in, so a session opened in a subfolder
  of a repo with a wiki at the root was silent
- The commit hook owns `pages_for()` (`plugin/hooks/docs-after-commit.py:82`),
  the prefix match from changed paths to `sources[].code`. the edit hook imports
  it from the sibling file rather than copying it
- The edit hook makes **no git calls**: edits are far more frequent than commits.
  It scans `docs/` frontmatter and shows a file's traps once per session, tracked in a
  temp file keyed by `session_id` (`plugin/hooks/docs-before-edit.py:79`). Pages that cover
  the file but have no ⚠️ line are not mentioned; the commit hook names them later
- The commit hook does not filter "is this code?". A docs-only commit is silent because
  no page lists a docs path as a `code:` source. A second filter would be a weaker copy of
  a decision the page already made, and would override a page that deliberately lists one

> ⚠️ Do not put the commit test in hooks.json as `if: "Bash(git commit *)"`. That is a
> permission-style pattern and matches a command that *starts* with `git commit`; the first
> external user chained `git add && git commit && git push` and the hook never fired. Tests
> call the script directly, so they could not see it. Decide in the script.

> ⚠️ `${CLAUDE_PLUGIN_ROOT}` is fine in the hooks manifest. It is exported to hook processes.
> It is **not** exported to commands the agent runs via Bash; see [[vendored-linter]].

> ⚠️ The release pattern is searched in the command with heredoc bodies, `-m` messages
> and echo text removed (`ran()`), not in the raw string. gwiroman committed the
> `release-commands:` line itself with a heredoc and was told a release had just run.
> Other quoted text must stay: `ssh host "docker compose up"` is a real deploy.

## Seen live

The edit hook and the commit hook both fired in a real session on 2026-09-24, in this
repository. The first edit-hook run showed each trap cut off mid-sentence: pages wrap
prose at about 90 columns, and the hook took the ⚠️ line alone. It now joins the
continuation lines until a blank line, a new bullet, a heading, or a change of blockquote
marker. The SessionStart hook was seen the same day, naming a page one commit behind, and
its setup hint on 2026-10-03; the linter here runs in well under its 30 s budget.

> ⚠️ A restarted Claude Code session keeps its `session_id`, so the once-per-file guard
> still suppresses traps shown before the restart. To re-probe the edit hook, delete the
> marker file `docs-before-edit-<session_id>` in the temp dir first.

> ⚠️ Trap text in a page is one *paragraph*, not one line. Anything that extracts ⚠️
> lines from a page must gather the wrapped continuation or it ships half sentences.
