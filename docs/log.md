# Work log

Append-only. Newest entries at the bottom.

---

## [2026-09-24] setup | docs/ wiki scaffolded

- Categories: concepts - architecture - subsystems - decisions - operations
- Baseline commit: `9c0fca8`
- Created: `docs/{CLAUDE,index,log}.md`, `raw/`, 4 `.claude/commands/docs-*`,
  and `.claude/scripts/docs-lint.py`

- Seeded from the code, no prior documents. 9 pages: page-states, layout, lint, scaffold,
  hooks, vendored-linter, hooks-never-fix, release, testing
- Traps carried in from the 2026-09-24 handoff (quotepath, topo-order, per-page git log
  timeout, marketplace version, plugin identifier rename) now live as ⚠️ lines, so the
  pre-edit hook surfaces them
- `reference` and `history` categories dropped: no lookup tables, this file is the history

## [2026-09-24] plugin | 1.0.0 -> 1.3.3, all three hooks seen live

Handed over from the gwiroman session at `953e21c` with four open items: hooks never
seen in a real session, a 15.5 s lint, a PreToolUse idea, and no users. 24 commits later:

- **Pre-edit hook** (1.1.0, `1e696af`): PreToolUse on Edit/Write shows the ⚠️ paragraphs
  of the pages covering the file, once per file per session, no git calls. First live
  run showed traps cut off at the line wrap; fixed to join the paragraph (1.2.1)
- **One name** (1.2.0, `9c0fca8`): plugin identifier is `llm-project-docs`, same as the
  repo and marketplace. Old installs need one reinstall. The skill stays
  `/project-docs-setup` because it names the action
- **All three hooks confirmed live** in this repository, including SessionStart on
  `resume`. A restarted session keeps its `session_id`, so re-probing the edit hook needs
  its marker file deleted -- recorded in [[hooks]]
- **This wiki** (`1f4c282`): scaffolded with the plugin's own script; the handoff traps
  became ⚠️ paragraphs. Pages named by the commit hook were checked after each release
- **The 15.5 s was the filesystem**, not the walk: the same gwiroman checkout lints in
  0.2 s on ext4. `git gc` on gwiroman 16.4 -> 4.6 s; batching `cat-file` and `git show`
  in `lint.py` (1.2.2, `70f1eb5`) 4.6 -> 2.1 s, 70 -> 12 git processes, output
  identical line for line. Recorded in [[lint]]
- **Linter upgrade path** (1.3.0, `4c96848`): `LINT_VERSION` in `lint.py`; the session
  hook says when a repo's copy is older and prints the exact re-copy command;
  `scaffold.py --lint-only` re-copies that file only. 1.3.1 fixed the command to the
  hook's own scaffold (a `find` could pick an older cached version) and made every
  invocation `python3`
- **Setup rerun is safe** (1.3.2, `599db05`): Step 0 stops on an existing
  `docs/CLAUDE.md` and routes to `--lint-only`, a new category, or `/docs-status`
- **README**: defines "wiki" once, says what ends up in `docs/` and who opens it when,
  read end to end and eight stale or misordered spots fixed
- Korean fork in gwiroman synced three times today (batching, `LINT_VERSION`, python3);
  still string-only diff, same output
- Tests grew from 7 to 12 cases; every new one was checked by breaking the code it pins

Open: no external user yet, Windows-native `python3` untested, remaining 2.1 s on
gwiroman is 12 process starts on the 9p mount and only moving the repo fixes it.

## [2026-09-25] first external report | commit hook silent on chained commands

- A user on another project chained `git add && git commit && git push` and the commit
  hook never fired: `if: "Bash(git commit *)"` in hooks.json only matches a command that
  starts with `git commit`. The round-trip test calls the script directly and could not
  see it
- 1.3.4 (`2ec125b`): the script decides. Command mentions `git ... commit` and HEAD
  differs from the last commit reported in this session. Tests now drive the hook with
  the chained form and check dedup and the non-commit case; both guards were mutated
  and caught. Recorded as a ⚠️ in [[hooks]]
- Same day: README leads with "the agent that changed the code updates the docs, in the
  same turn"; demo.gif is one real turn drawn as the TUI (`3973bb6`)

## [2026-10-01] directory | live in the official Claude plugin directory

- Submitted 2026-09-30 from claude.ai/directory/manage: Claude Code only (the apps do not
  run hooks), auto-publish on, GitHub push webhook connected
- Prep: `claude plugin validate --strict` clean on plugin and marketplace (command
  frontmatter, marketplace description, homepage/repository/license, plugin README, icon),
  `PRIVACY.md`, and a CI `validate` job running the same check
- Held for human review because the hooks run Python; the only finding was "Uses hooks --
  information only". Approved and published v1.3.6 (`0fdac27`) 2026-10-01
- From here a push to `main` that passes the checks is a release within minutes; see
  [[release]]

## [2026-10-03] directory day one | 759 installs, 12 active -> setup hint (1.4.0)

- First day of usage data: 759 installs from 756 accounts, 0 uninstalls, 12 active.
  Installs came from the claude.ai plugin page (417), Cowork plugin search (209) and the
  Claude Code desktop browser (132); claude.ai installs sync to Claude Code
- The gap: installing does nothing until `/project-docs-setup` runs in a repository, and
  every hook was silent without a wiki, so no one was told the next step
- 1.4.0 (`7eb24ea`): the session hook shows the user one line, once per git repository
  with code and no wiki. See [[hooks]] and the exception noted in [[hooks-never-fix]]

## [2026-10-03] usage baseline before the setup hint (CSV, data through 2026-10-01)

All on v1.3.6, before 1.4.0 shipped the setup hint. Kept as the baseline to compare with.

| | claude.ai | Cowork | Claude Code desktop | total |
|---|---|---|---|---|
| installs | 418 | 209 | 132 | 759 |
| active accounts | 5 | 3 | 4 | 12 |

- 3,957 sessions loaded the plugin (4,939 loads), 0 load, install or command errors
  across Claude Code 2.1.280-2.1.287. 14 invocations in total
- 894 enables, 23 disables, 0 uninstalls
- So people were in Claude Code sessions with the plugin loaded; almost none ran setup.
  The gap is activation, not reach

## [2026-10-05] 1.5.0 | three ways the docs could silently fail to follow the code

Asked "can the docs fail to update in a repo that has the plugin, a wiki and git?" and
reproduced three that could be fixed:

- A session opened in a subfolder: the session hook used that folder as the root and
  said nothing. It now resolves the root with git, like the other two hooks
- Commits made without the word "commit" (`git merge`, `cherry-pick`, `revert`,
  `gh pr merge`, aliases) passed the commit hook by. It now asks whether HEAD was
  committed in the last 10 minutes; merges are diffed against the first parent
- New code no page covers: the wiki could be corrected but never grow. The commit hook
  now names files a commit added that no page covers
- And one that was mine: `vendored-linter` and `page-states` were stale because the pages
  stamped after `49f4351`, `a19aa87` and `f23a73c` were a hand-picked list. Both were
  read and stamped; the trap is in [[release]]

Left as designed: commits typed in a terminal (the next session reports them), an agent
that ignores the notice (hooks point, they never edit), no `/docs-sync` after a pull.

## [2026-10-05] 1.6.0 | four ways real repositories broke it

Reproduced on throwaway repositories before fixing:

- **Squash or rebase merge, shallow clone**: a page verified on a branch pointed at a
  commit the repository no longer had, so the linter failed it on every run. Now
  unverified with a hint. `LINT_VERSION` 2, ported to the gwiroman fork (`ccf5fc7` there)
- **A commit someone else made, reported as the agent's**: 1.5.0's "HEAD under 10 minutes
  old" fired on a terminal commit followed by an agent `git status`. The commit hook now
  records HEAD before each Bash call and reports only a commit that call made
- **`.claude/` gitignored**: the linter and commands were never committed. The scaffold
  warns and prints `.gitignore` lines that keep them; the procedure asks first
- **`docs/` owned by a site generator**: setup now stops instead of mixing in

Checked and fine: CRLF checkouts (Python reads universal newlines), git worktrees, the
hooks' cost (70-85 ms per Bash call on ext4).

Seen while porting: gwiroman has 22 of 33 pages stale. Not this plugin's bug, but the
plainest evidence yet that pointing at pages is not the same as pages getting updated.

## [2026-10-06] 1.7.0 | scenario run and end-to-end setups

53 scripted scenarios (`tests/scenarios.py`, now in CI) and five headless
`/project-docs-setup` runs on small repositories: no docs, a long SPEC.md, an already
scaffolded repo, no git, an MkDocs site.

- The headline: three full setups wrote 25 pages and **0 `⚠️` lines**, so the pre-edit
  hook, the plugin's main reason to exist, never spoke. Nothing told the agent to mark
  traps. The contract, the procedure, the report and the commit advice now do
- The issues line was missing from all three full setups. The report's required ending
  now opens the section instead of closing a list
- A setup told its user to expect "stale by 1" after the docs commit; the contract was
  the source and it was wrong. Fixed in the contract, the skill and [[page-states]]
- One setup emptied `SPEC.md` without asking. Originals now stay until the user says yes
- Plus: no setup hint on doc-site repos, scaffold at the repo root from a subfolder, no
  traps from code fences, traps capped at 300 characters, paths with spaces, problem
  names in the session notice (`LINT_VERSION` 3, gwiroman fork `d4961d0`)
- Worked well: no-git and MkDocs runs stopped in 10-25 s with a clear way forward; the
  three full setups were lint-clean and found two real bugs in the sample code

## [2026-10-06] 1.8.0 | the setup procedure was never read

The 1.7.0 rerun still had no issues line in any of three setups, and one still emptied
`SPEC.md`, although the procedure now said otherwise in bold. The procedure was not being
read: `/project-docs-setup` loads the skill, and the procedure lived in a command file of
the same name that the skill never mentioned. Every procedure change since 1.3.2 had
reached no agent. Merged into `SKILL.md`, command file deleted, required ending stated
before the steps. Checked with `--plugin-dir` **before** pushing: both setups ended with
the issues line, kept `SPEC.md` and asked, and wrote 15 and 6 `⚠️` traps. See [[scaffold]].

## [2026-10-14] 1.9.0 | why the author's own wiki read 31 of 33 stale

Read-only look at gwiroman: 67 of 92 commits that touched a page edited the body and left
`verified_at` alone; after a commit notice agents edited docs 69% of the time but moved
the sha 33%; `/docs-sync` was never run in 20 session notices. The prose was mostly
current, the bookkeeping was not, so the stale list stopped meaning anything. 1.9.0
(`5272c77`) names pages edited without moving `verified_at`, and the commit notice now
says what moving it is for instead of only warning against it. See [[hooks]].

## [2026-10-14] 1.10.0 | the stale notice was invisible to the user

Opening a fresh gwiroman session showed nothing, yet its transcript held the hook's
"28 pages stale" output: plain SessionStart stdout goes only to the agent. The setup
hint had always used `systemMessage` and was visible; the stale notice never was. So the
question "why did you never run /docs-sync after 20 notices" had a wrong premise: the
user saw none of them. 1.10.0 (`6a1d9d4`) shows the user one line when the state changes
and keeps the full list for the agent. See [[hooks]].

## [2026-10-26] 1.11.0 | the field report: long-lived sessions and releases

A gwiroman overseer session reported three days with one server deploy and eight app
releases and no `/docs-sync`; afterwards about 30 pages needed syncing, three server
pages ~100 commits behind. The plugin worked as designed and never spoke at the moments
that mattered (`docs/raw/2026-10-26_gwiroman-field-report.md`). 1.11.0 (`dc78a11`):
SessionStart on compact and clear; the Bash hook says when 10 code commits pile up and
when a declared `release-commands` command runs; `/docs-sync` warns about concurrent
syncs; the linter no longer hides notes past 10. Open from the report: pages that describe
a released version rather than HEAD, and branch-only features. See [[hooks]].

## [2026-11-01] 1.12.0 | start small and grow

Usage through 2026-10-29: 1,302 installs, 1,206 installers, 22 setups, none since
2026-10-12. The user proposed a mode that starts a wiki with no up-front cost and fills it
where work happens, completing it whenever someone wants the whole picture. Built with
one change to the proposal: it is not created in every project automatically. At the
agent's first commit in a repository without a wiki, the agent asks the user once; on yes,
`/project-docs-setup --lite` makes a skeleton and a page in under a minute
(`docs-mode: grow`). The commit hook then names touched files no page covers. A later
`/project-docs-setup --complete` fills only the gaps (`scaffold.py --uncovered`) and keeps
existing pages byte for byte. All three paths were run end to end with `--plugin-dir`
before release, which also caught the skill picking an older scaffold. See [[scaffold]].

## [2026-11-07] plugin | 1.13.1, diagrams withdrawn to a branch

1.13.0 bumped `LINT_VERSION` to 5, so every existing wiki was told to re-copy its linter
for a feature it does not use. 1.13.1 is 1.12.0's behaviour; the diagram work lives on
the `diagrams` branch and reaches `main` only after it has been used locally. New
features follow that path from now on (see [[release]]).

## [2026-11-11] usage | 1.12.0 ended the activation drought

Portal CSV 2026-10-13 to 2026-11-11, data through 2026-11-09.

- **Skill invocations: 0 from 10-13 to 10-30, then 93 from 10-31 to 11-09** (about 9 a
  day). 1.12.0 (grow mode, first-commit offer, `--lite`) was pushed 2026-10-31 17:00 UTC;
  the first invocation is that day
- Accounts that ever ran the skill: 22 -> 86, +64 in ten days against 22 in the whole
  first month. Active 7d 43, 28d 66: Claude Code 55, Cowork 11, claude.ai 2
- D1 retention 6 of 62 (9.7%); setup is once per repository, so low by nature
- Installs 574 in 30 days (about 19 a day), cumulative 1,579 by 1,483 accounts.
  0 uninstalls, 100 disables (113 in the previous window), 0 errors in 240,132 loads
- Version table: 1.12.0 on 610 accounts, no 1.13.x yet, so the 1.13.0 re-copy notice
  probably reached few or none
- Not in the CSV: lite vs full, offer-started vs user-started, whether wikis stay
  maintained. GitHub: 0 issues, 0 stars, 0 forks, so no direct feedback yet

## [2026-11-27] measure | does a wiki follow the code? `tools/wiki_health.py`

From git history only. Page touched / `verified_at` moved within 10 commits of a code
change it cites:

| | 2026-08 | 2026-09 | 2026-10 | 2026-11 |
|---|---|---|---|---|
| gwiroman touched | 50% | 61% | 25% | 72% |
| gwiroman stamped | 46% | 45% | 19% | 72% |
| this repo stamped | | 98% | 100% | 100% |

- gwiroman (1,184 commits since setup 2026-08-16): pages 27 -> 35, ⚠️ traps 20 -> 218,
  body edits that left `verified_at` 37%, now 18 stale / 20 unverified
- October is the low point (1,776 events, many from broad directory sources); November
  follows 1.9.0-1.11.0 (name unstamped edits, user-visible notice, drift notice)
- This repo is maintained by the author's agent with the release rule; it is the
  ceiling, not evidence for other users

## [2026-12-30] usage | the 1.12.0 jump settled in November

Portal CSV 2026-10-29 to 2026-11-27, data through 2026-11-25.

- Skill invocations per week: 67, 60, 43, then 21 in the last 5 days (about 4 a day).
  Likely the backlog of already-installed accounts being used up (unverified)
- Accounts that ever ran the skill: 86 -> 139. Active 7d 27 (was 43), 28d 119
- Installs 643 in 30 days (about 21 a day), cumulative 1,915 by 1,820 accounts.
  0 uninstalls, 130 disables, 0 errors in 228,224 loads
- Only 1.12.0 in the version table: the directory refused 1.13.x (see [[release]])

## [2026-12-30] harvest | through 2026-12-30T14:07

First harvest, by hand, from the conversation since 2026-09-24. Agent answers were partly
read by keyword and summary, so some candidates may be missing. It became `/docs-harvest`
(this repository only, `tools/transcript_text.py` reads the transcript).

- 8 new facts proposed, 6 taken; 4 wrong statements found and fixed in [[release]],
  [[scaffold]] and [[hooks]]
- Not taken: keeping the name "docs" rather than "wiki" (the agent's opinion, not decided);
  that a wiki of everyday conversation is out of scope for this plugin

## [2026-12-30] plugin | 1.13.2, commits chained with git pull are reported again

Re-measuring gwiroman (`tools/wiki_health.py --since 2026-12-17`): 4 of 105 code changes
followed by their page, stale 0 -> 8 in two weeks. Its session transcripts showed why: all
30 commit calls also ran `git pull`, and the commit hook skipped any such command.

- Fixed with the reflog; every commit of a call is reported, not the last alone; another
  session sharing the checkout is no longer told (see [[hooks]])
- Also: a release command named in a commit message or heredoc no longer counts as a release
- This corrects the December diagnosis, which blamed broad sources and ignored notices. It
  is not the whole story: in November most commit calls chained a pull too, and pages
  still followed 72% of the time
- Reaches GitHub-marketplace installs only; directory users stay on 1.12.0
