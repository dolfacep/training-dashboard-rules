# training-dashboard-rules

The rules and checks behind a self-hosted cycling training dashboard (rides from Strava, recovery from a wearable,
CTL/ATL/TSB), written down with the reason and the incident behind each one, plus small tested reference code.

- `RULES.md`: the rules, in nine sections.
- `rules/`: pure-Python reference implementations (standard library only, no I/O, no personal constants).
  `tss.py`, `pmc.py`, `readiness.py`, `quality.py`, `checks.py`.
- `docs/trainerroad-custom-workouts.txt`: plain-language steps for getting a Claude-written workout into TrainerRoad (untested end to end; read the file's notes).
- `templates/CLAUDE.md`: a conventions file you can drop into your own Claude Code project.
- `tests/test_rules.py`: run with `python3 -m unittest discover -s tests`.

These are one person's working conventions, published for you to adopt, change or argue with. Thresholds that depend
on your own body or data (FTP, LTHR, drift bands) are intentionally not given defaults; `RULES.md` says how to calibrate.

**Not medical or coaching advice.** Nothing here is a training plan, and there are no plan numbers in this repo on
purpose. Readiness tiers are a convention, not a clinical measure. If you are returning from injury or have a medical
condition, build your plan with a qualified professional.

Provided under the MIT License (see `LICENSE`), without warranty.
