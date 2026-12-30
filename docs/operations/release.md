---
title: Releasing a version and getting it into the running plugin
type: operation
created: 2026-09-24
updated: 2026-12-30
sources:
  - code: .claude-plugin/marketplace.json
  - code: plugin/.claude-plugin/plugin.json
  - code: .github/workflows/test.yml
verified_at: a7ea889
---

# Release

The plugin is installed from the marketplace cache, so **a source edit is not live** until
it has been pushed and the plugin updated. This is the sequence that actually worked.

## Features go through a branch first

A push to `main` is a release for everyone who installed from the GitHub marketplace; the
official directory no longer takes new versions (see below). So a new feature is built on
a branch, run with `claude --plugin-dir <repo>/plugin` in real projects for a while, and
merged only when the user says so. Fixes can go straight to `main` after the suites.

> ⚠️ Before bumping `LINT_VERSION`, ask who the session hook will tell to re-copy and
> what they gain. 1.13.0 bumped it for diagrams and told every existing wiki to re-copy
> for a feature none of them used; it was withdrawn in 1.13.1.

## Steps

1. Run `python3 tests/test_roundtrip.py`. It is the whole test suite; see [[testing]]
2. Bump the version in **both** manifests: `plugin/.claude-plugin/plugin.json` and
   `.claude-plugin/marketplace.json`. If the linter's behaviour changed, also bump
   `LINT_VERSION` inside it, or repositories with the old copy are never told
3. Commit and push `main`. CI runs the round trip on Python 3.10 and 3.12
4. Refresh the marketplace, then update the plugin, then restart the session:

```
claude plugin marketplace update llm-project-docs
claude plugin update llm-project-docs@llm-project-docs
```

> ⚠️ The version `/plugin update` compares is the one in **the marketplace manifest**, not
> the plugin manifest. Bumping only the plugin manifest produces "no update available" against a
> pushed commit. It happened on 2026-09-24.

> ⚠️ `/plugin update` from the UI does not refresh the marketplace clone first. If the
> clone in `~/.claude/plugins/marketplaces/llm-project-docs` is behind, the update reports
> "Plugin not found". Refresh the marketplace first, as above.

Before a release, both `claude plugin validate ./plugin --strict` and
`claude plugin validate . --strict` must pass; the official directory runs the same check.
CI runs both in a `validate` job on every push.

> ⚠️ That job installs Claude Code from npm, which declares `engines: node >=22`. On
> Node 20 the validator exits 1 before checking anything, and the job failed silently from
> `6db51c3` to `d446ff6` while the plugin itself was clean. If the job fails, reproduce it
> with a fresh clone and an empty `HOME` before suspecting the manifest.

## The official directory

Submitted 2026-09-30 from a personal claude.ai account, listed on Claude Code only (hooks
do not run in the apps). Auto-publish is on and a GitHub push webhook tells the directory
about every push to `main`. Run the round trip and the strict validator before pushing,
not after.

> ⚠️ Since 2026-11-06 a push to `main` does **not** reach directory users. The directory
> refuses any version with hooks or scripts unless the publisher is a Verified
> organization, and this one is not. 1.13.0 and 1.13.1 were refused; directory users stay
> on 1.12.0 (`f773bd2`). Installs from the GitHub marketplace still update.

There is no separate directory edition without hooks: the hooks are what keeps the pages
current, so an edition without them would drop the point of the plugin. Nor are scripts
to be moved into Markdown for the agent to recreate; that evades the policy.

> ⚠️ The listing's links are not edited in the portal; it reads them from `plugin/.claude-plugin/plugin.json`:
> `homepage`, `repository`, `license`, `documentationUrl`, `supportUrl`,
> `privacyPolicyUrl`. The portal cannot render `icon.svg` either (it shows the first
> letter), so a 1024px PNG from `assets/icon-1024.png` was uploaded there by hand. It was
> not reviewed in time and the portal deleted it (seen 2026-10-07, "Expired"), so the
> letter stays until it is uploaded again and approved.

The first version was held for a human policy review because the hooks run Python, which
the validator cannot follow. Later versions, such as 1.8.0, were published by the scan
alone, until the policy above.

Check: `~/.claude/plugins/cache/llm-project-docs/llm-project-docs/<version>/hooks/` holds
the files you expect. Hooks load at session start, so restart after updating.

### Reading the usage numbers

- "Active accounts" counts accounts that **invoked a skill**, in practice those that ran
  setup. Hooks firing are not counted, and setup runs once per repository, so a wiki in
  daily use can show no activity. Read it as setups started, not as users
- An install made on claude.ai syncs to that account's Claude Code. Do not conclude that
  those installers have no git repository; that was assumed once (2026-10-03) and wrong
- Installs from the GitHub marketplace, the author's own included, are not in the export

The numbers themselves go in `docs/log.md`. Why there is nothing finer: [[no-telemetry]].

## Identifier change in 1.2.0

The plugin was `project-docs-setup@llm-project-docs` up to 1.1.0. Installs under the old
identifier cannot update (the name is gone from the marketplace); uninstall and install
under `llm-project-docs@llm-project-docs`. Scaffolded repositories are unaffected, they do
not depend on the plugin ([[layout]]).

## Pushing workflows

The GitHub token needs the `workflow` scope to push `.github/workflows/`. It was added
with `gh auth refresh -h github.com -s workflow`. `gh` is not on PATH in every shell here;
the public API works without it for checking CI.

## After a commit, process the hook's list, not your own

> ⚠️ When the commit hook names pages, move `verified_at` on exactly those pages after
> reading them. Picking the list by hand is how `vendored-linter` and `page-states` went
> stale here: `49f4351`, `a19aa87` and `f23a73c` changed their sources, and the pages
> stamped afterwards were a hand-made list that left them out.

## The gwiroman fork

`/mnt/d/yj/Projects/gwiroman/.claude/scripts/docs-lint.py` is a copy of the linter with
Korean output strings and identical logic, synced by hand. After any change to the linter,
diff against it and port the change, including the `LINT_VERSION` bump: the hook on that
repository compares the number, and a fork left behind would be told to re-copy the
English original. `LINT_VERSION` 2 (1.6.0), 3 (1.7.0) and 4 (1.11.0) were ported with it; the fork stays string-only. In sync as of 2026-10-05 (equal line count, 365).

## Repository git identity

The repo has a local `user.name` / `user.email` and there is none globally. A fresh clone
fails its first commit until it is set again.
