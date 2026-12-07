# Training dashboard: conventions for Claude

Copy this into your project's `CLAUDE.md` and edit. It assumes the rules in `RULES.md` of
training-dashboard-rules; section numbers refer to that file.

## Never guess
If you are not certain, say "I don't know" and point to where it can be verified (a doc page, a log, a query).
This covers APIs, field names, thresholds, and causes. Do not fill a gap with a plausible value.

## Before changing code
1. Read the real call sites, tests and live state first (read-only).
2. Write a short plan, then argue against it: what could be wrong, what does it break, what is unverified, what is
   missing. Revise it.
3. Show me the revised plan and wait for a yes before editing, unless I already approved that exact plan.

## TSS and fitness numbers
- Moving time, never elapsed time (RULES 2). Power, then heart rate, then nothing (RULES 3).
- FTP is a dated history; never rewrite old rides with a new FTP.
- A missing TSS is NULL, never 0. An activity with no TSS must not overwrite or claim an existing row.
- TSB is yesterday's CTL minus yesterday's ATL (RULES 4). A test pins this.
- If any threshold was calibrated against a different scale (a reference tool's CTL), say so before reusing it.

## Syncs
- Re-pull a trailing window and upsert. Never delete-then-insert a table another job also writes to.
- Alert on a schema change, on 48 h stale, and on the second consecutive failure, once (RULES 7).
- Report whether an alert was actually delivered; retry a failed one.

## Safety state
- If the "cleared for the full plan" flag is missing or unreadable, treat the athlete as NOT cleared.
- The readiness gate only lowers a day's workout, never raises it above the plan's ceiling. No recovery score, no
  workout. Red beats the quality-session override.

## Tests and commits
- Tests that touch a job's `main()` must stub notifications, pushes and the live database.
- Run the dashboard validator after every edit to the page.
- Read `git diff` for every path before every commit.

## Fill in
- Source of truth for constants (one config file): ...
- Where the live database is (and which copies are stale): ...
- Which reference tool the drift check compares against, and its calibrated band: ...
