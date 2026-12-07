# The rules

Each rule says what it is, why it exists, and (where there was one) the incident that taught it. They were
written for a self-hosted cycling dashboard that pulls rides from Strava and recovery from a wearable. They are
conventions to adopt or argue with, not facts about your body. Constants marked **calibrate** are deliberately
not given a default.

The reference implementations are in `rules/`; every rule below that has code names the function.

---

## 1. Power TSS from a stream  (`tss.normalized_power`, `tss.power_tss`)

- **Normalized power**: resample the power stream to 1 second, take a 30-second rolling mean, average the 4th
  powers, take the 4th root. `TSS = seconds x NP x IF / (FTP x 3600) x 100`, `IF = NP / FTP`.
- **A gap of more than 60 s between samples is a pause**: zero watts, and those seconds do not count as active
  time. **A gap of 60 s or less is forward-filled.** Why: bike computers with "smart recording" skip samples
  during steady efforts (5-15 s gaps) that should carry the last value, while a real stop (cafe, mechanical) shows
  up as a long gap. Treating both the same inflates or deflates the score.
- Prefer a per-second stream over the platform's summary "weighted average watts" when you can afford one API call
  per ride. Fall back to the summary when the stream is missing.

## 2. Which duration feeds the formula  (`tss.choose_duration`)

- **Use moving time. Never use elapsed time.** Elapsed time includes every stopped minute. On a group ride with a
  long cafe stop, using elapsed time inflated the score by about 15 TSS compared with the reference tool; moving
  time matched it.
- The earlier version switched to elapsed time whenever the power stream "looked continuous". That signal cannot tell
  "no stop happened" from "a stop happened but the rider kept soft-pedalling", so it was removed.
- **One exception:** if the power stream has more than 5% *more* active time than moving time, the platform's
  auto-pause under-counted real pedalling (very slow technical terrain dips under its speed threshold). Use the
  stream's active time then. Elapsed time is a last resort only when nothing else exists.

## 3. Fallbacks, FTP history, matching  (`tss.activity_tss`, `ftp_on`, `select_row_to_update`)

- **Order of methods: power, then heart rate, then nothing.** Heart-rate TSS is `hours x (avg HR / LTHR)^2 x 100`.
  It is rougher (average HR hides the shape of an effort), so label it and treat it as an estimate.
- **LTHR is a fitting constant, not necessarily physiology.** The author's best-fit LTHR for this formula landed
  *above* their measured max heart rate, because average HR under-reads effort on punchy and long rides. **Calibrate**
  by fitting against rides that have power, and re-fit periodically. Do not copy someone else's number.
- **FTP is a dated history.** Each ride is scored with the FTP in effect on *its* date, so a new FTP never rewrites
  old rides. A ride dated before your first FTP entry falls back to heart rate rather than inventing an FTP.
- **A missing TSS is `None`, never `0`.** Then: **an activity with no computable TSS must not claim an existing row.**
  The bug: a short ride with no power or HR data was processed before the day's real indoor session, was the only
  candidate for that day's row, claimed it purely because it was the only candidate, wiped the row's values, and
  forced the real session to be inserted separately. The short ride's own duration and distance were then lost.
  `select_row_to_update` returns "insert a new row" unless the activity has a TSS to attach.
- When several activities share a day, match each to the existing row with the **closest TSS**.

## 4. CTL / ATL / TSB  (`pmc.compute_pmc`)

- CTL = exponentially weighted daily TSS, 42-day constant. ATL = same, 7-day constant. Missing days are 0.
- CTL and ATL for a day are the values **after** that day's TSS.
- **TSB for a day is yesterday's CTL minus yesterday's ATL** (the form you carried *into* the day). Check this against
  whatever reference tool you use; the other definition (today's post-session values) is valid but produces
  different numbers. Pick one and test it, so a refactor cannot swap it silently.
- The model starts at zero, so CTL under-reads for roughly the first 42 days. Rows in that window are flagged
  `warmup`; shade or ignore them.
- Your own CTL will sit a few points away from a reference tool if the two count different durations (moving vs
  elapsed) or differ in which activities they include. That gap is **structural**. Measure it (section 7) instead
  of chasing it, and if you switch the dashboard from the reference tool's numbers to your own, re-derive any
  threshold that was calibrated against the old scale. A readiness gate set at "CTL >= 75" on the reference tool's
  scale is a stricter bar on a scale that reads 4-5 points lower.

## 5. Readiness gate  (`readiness.*`)

- **The plan sets a ceiling for the day. The gate can only pull it down, never above it.**
- Tiers from a recovery score: green / yellow / red, plus **unknown** when no score has synced. Unknown is its own
  tier with a mild downgrade, not green: a plan should not assume best case because data is missing.
  The cut-offs in the code (67 / 34) are the conventional colour bands of the author's recovery tracker; check your
  own source's documentation. They are placeholders in shape, not a clinical standard.
- Downgrade: yellow or unknown drops one shape step; **red drops straight to the easiest shape**. A duration scale
  is applied on top.
- **No recovery score by the cut-off means no workout.** The first version pushed a reduced workout on mornings
  when the score had not arrived, which produced workouts on data-latency days rather than on readiness. Measure
  when your score actually lands (it was about 25 minutes after waking, with wide variation in wake time) and set
  the check window from that evidence, not from a guess.
- **Fail closed on safety state.** If the flag that says "this athlete is cleared for the full plan" is missing or
  unreadable, assume *not* cleared. Elsewhere in the same project the convention is fail-open (do not lose alerts);
  this is the one place where failing safe is the correct choice, and it is written down so nobody "fixes" it.

## 6. Quality guardrail  (`quality.should_force_quality`)

- A purely reactive gate drifts toward "always easy". If the weekly quality session has been downgraded 3 times
  running, the next one is forced back to full prescription.
- **Unless that day is red: safety beats the owed-session override.** The streak keeps accumulating and tries again
  the next time.
- A short history (early in a plan) never forces anything.

## 7. Data health  (`checks.*`)

Pull and store:

- **Re-pull a trailing window every run** (14 days is enough) and **upsert**, never delete-then-insert. A sync that
  deletes a table and rewrites it from a narrower source silently destroys columns another job wrote. This
  happened: a daily job that rewrote a table dropped three derived columns every morning until it was found.
- Treat the platform's field list as a contract: **alert on a schema change** instead of writing garbage.
- Treat "empty" as a failure signal when you know data should exist (an empty reply is not "all quiet").

Alert:

- **Stale** after 48 hours without a success (`is_stale`).
- **Two consecutive failures** before alerting, once, on the second; a success resets it (`next_failure_state`). A
  single failed pull is noise. An auth error that repeats (expired key) is not.
- **Alert once per new issue**, with a recovery message when it clears. Keep stable issue keys so you can.
- **Report delivery.** A push that fails must be retried next run, not marked as sent. Keep notification titles
  ASCII: a non-ASCII character in an HTTP header can silently break a push service.

Drift against a reference  (`evaluate_drift`):

- Compare your own CTL/ATL/TSB with a reference over the **last few complete days**, as a **mean gap**.
- Use a **band** for the CTL gap (the structural gap is normal) and a symmetric limit for the TSB gap.
  **Calibrate**: measure the mean and spread of the gap over about 60 days first, then set the band from that.
- ATL is logged but never alerts. Too few comparable days is `insufficient`, which is **not** `ok`.
- If the reference is temporary (a trial, a subscription you are dropping), give the check an end date and have it
  retire itself with one message.

Reconcile  (`find_missing`):

- Every ride on the platform in the last 14 **complete** days (never today) must have a row in the table the
  dashboard reads. Flag a day with no row, a day with fewer rows than rides, and a ride of 30 minutes or more whose
  row has no TSS. Ignore rides under 10 minutes.

## 8. Dashboard and process

- **Validate the page after every edit**: file size within a sane band, JavaScript parses, every required element id
  exists, and no unreplaced `{{PLACEHOLDER}}` reaches the browser. Cheap, and it catches the edit that blanks the
  page.
- **Never put a write-capable credential in served HTML.** A page that signed API requests in the browser exposed a
  working key to anyone who viewed source. Keep credentials server-side and expose narrow endpoints.
- **Tests must make side effects impossible**: any test that calls a job's `main()` must stub pushes, notifications
  and the live database. Real notifications leaked from tests more than once before this became a rule.
- **Read the diff before every commit**, including "tiny" ones.
- **Plan, then argue against the plan, then code.** The adversarial pass is: what could be wrong, what does it
  break, what is unverified, what did the plan leave out. It caught a fix that would have made legitimate empty
  windows fail every day.
- **Say "I don't know" and point to where it can be checked** rather than filling a gap with a plausible value.

## 9. Deliberately not here

- Any training-plan numbers (weekly TSS targets, ramp schedules, return-from-injury progressions). Those are
  individual and medical. Build your own with a coach or clinician.
- Anyone's FTP, LTHR, weight, thresholds or race dates.
- Anything specific to one tool's login or token handling.
