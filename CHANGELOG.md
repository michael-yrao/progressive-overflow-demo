# Changelog

## v0.16.1 — 2026-12-07

- The demo-build test skips itself in a repo whose tracker is not the blank template, so a
  synced learner repo no longer fails CI on it. The demo still builds only from the template.

## v0.16.0 — 2026-12-03

- The fold grades a site rep's stated complexity against the grader's bound or the written
  reference in `bigo.yml`, never against the analyzer.
- A complexity label the pool does not know is queued for cleanup instead of refusing the rep.
- The fold logs what the site saw during each rep (solution viewed, hint shown, wrong and
  too-slow runs), the rating it proposed and the rating you picked to
  `docs/foundations/dsa/mastery/rating_facts.jsonl`.
- Problems you already solved elsewhere go in `docs/foundations/dsa/mastery/prior.yml`
  (`scripts/prior_solves.py`). New intake skips them, and the weekly build seats up to
  `placement_per_week` 📍 placement reps for them.
- `restore_history.py --drop-blank PATH...` drops a blank scaffold stub whose rep was already
  folded upstream.

## v0.15.0 — 2026-11-30

- The dashboard files no longer depend on the day they were generated. `progress.json` and
  `progress-summary.json` stop writing `schedule`, `onSchedule` and `warnings`, and `streak` no
  longer carries `current` or `freezesLeft` (its `frozenDays` lists only gaps bridged before the
  last study day). The site derives today's board, the due counts and the live streak itself from
  `streak.run`, `weeks`, `weekStarts` and each problem's `nextReview`, so it does not need them.
  Warnings now print to the terminal only. Older files that still carry the fields stay valid.
- The summary's `studyDays` and `workload` windows now count back from your newest study day, not
  from `generatedAt`.
- An export whose content has not changed keeps its old `generatedAt` and is not rewritten, so
  regenerating on a later day no longer makes a date-only commit.
- If `gamify.py` cannot read the tracker it now stops with an error (exit code 3) and writes
  nothing, instead of writing an empty dashboard.

## v0.14.0 — 2026-11-30

- The session date follows one rule everywhere: before `session_rollover_hour` local time (in
  your `timezone`), it is still the previous day. Scripts no longer guess from uncommitted changes
  or recent commits, so scripts, hooks and CI always agree on the date. `--date` still corrects a
  date by hand.
- Exported dashboard files stamp `generatedAt` with that same session date.

## v0.13.0 — 2026-11-30

- `dashboard/progress.json` and `progress-summary.json` carry five new optional fields:
  `streak.run`, `weekStarts`, `weeks` (the two newest weeks), `sessionRolloverHour` and
  `onScheduleTarget`. The site reads them when present and falls back to its old behaviour when
  they are absent. `streak.current` is still written.
- New config key `session_rollover_hour` in `cse.config.yml`: the hour before which a late-night
  session still counts as the previous day. Default 5, the old fixed value. Until you add the
  key, scripts print one line saying they used the default.

## v0.12.1 — 2026-10-26

- The saved complexity "why" text per bound now allows up to 2000 characters (was 500).

## v0.12.0 — 2026-10-22

- The DSA technique catalogue now ships as `curriculum/dsa/techniques.yml`, and `neetcode.yml` as
  `curriculum/dsa/neetcode.yml`. Both are engine-owned and arrive through the normal sync.
- `docs/foundations/dsa/mastery/techniques.yml` stays yours, as an overlay on the catalogue.
- `scripts/update_coach.py` gains a repeatable `--only GLOB` to sync a subset of paths.
- `totals.solutions` is dropped from `dashboard/progress.json` and its schema.

### Migration for existing learners

- After syncing, `curriculum/dsa/techniques.yml` arrives.
- Your old `docs/foundations/dsa/mastery/techniques.yml` is now an overlay and keeps working,
  because the merge is additive.
- To clean it up, delete every entry and key the catalogue already carries, and keep only
  `queued` / `planned` / `review`, variant `queued`, your custom (9001+) specs and any technique
  of your own.
- A stale entry, such as the old single `Binary Search` (now split into exact match / min boundary /
  max boundary), otherwise shows up as an extra learner-local technique.
