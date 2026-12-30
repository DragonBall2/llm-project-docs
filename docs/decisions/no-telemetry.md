---
title: Why the plugin does not report its own usage
type: decision
created: 2026-12-30
updated: 2026-12-30
sources:
  - code: PRIVACY.md
verified_at: 066cbea
---

# Decision: no telemetry

The directory's usage export cannot say whether a wiki stays maintained after setup, or
whether a setup was `--lite` or full. Having the plugin report that would answer it. It
does not, on purpose.

**Why**: `PRIVACY.md` and the README promise no network calls and nothing leaving the
machine. The hooks run on every Bash call and every edit in other people's repositories,
so that promise is a large part of why they can be trusted. Better numbers are not worth
breaking it.

**Instead**:

- the directory's own export, with its limits ([[release]])
- `tools/wiki_health.py` on repositories we can read ([[testing]])
- GitHub issues, linked at the end of every setup

> ⚠️ Adding any network call to a hook or script breaks a published promise. It is a
> decision for the user, and `PRIVACY.md` and the README would have to change first.
