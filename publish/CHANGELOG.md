# Changelog

## 0.1.0 — 2026-11-17

### Implemented and verified

- Added the single package version source `cobbs.__version__` and use it in
  versioned JSON reports. The reporting tests and the offline suite pass.
- Hardened Docker test execution and interruption cleanup. A real Docker test
  passed on one trusted `jwt_breaking` copy (1 passed in 122.98s); the
  no-compatible-wheel and corrupted-wheel probes were rejected.
- Added static checks for the scheduled/manual dependency-scan workflow. The
  local dry-run simulation generated JSON and HTML for a throwaway case and
  returned exit code 1 because advisories remained. The workflow has not been
  run on GitHub; its actions use official major tags and are not SHA-pinned.
- Documented local data handling, artifact retention, and deletion steps in
  `docs/DATA_HANDLING.md`.
- The final local offline suite completed with 269 passed and 2 skipped in
  13.51 seconds.
- Added a producer-level regression test for source diffs where a deleted line
  contains `+`; the refreshed full suite on 2026-11-18 passed with 270 passed
  and 2 skipped in 21.83 seconds.

### KNOWN LIMITATIONS

- Only two of the original evaluation cases have hidden tests.
- The 14 correct results in `report_run1.json` have visible-test evidence only;
  that report does not establish hidden-test correctness for those results.
- Advisory severity is `unknown` when the audit sources provide none.
- `--cache-only` still creates environments, installs packages, and runs tests.
- In default `venv` mode, hidden tests and requested `--extra-tests` run on the
  host; a venv is not an OS isolation boundary.
- Docker mode disables hidden tests, has been verified on one trusted case,
  and has only been exercised with pure-Python wheels. It does not establish
  support for other projects or compiled wheels.
- The staged-test tamper scan detects changes after execution; it does not
  prevent a test from being changed while it runs.
- The evaluation sample is small, advisory data drifts, the historical agent
  results use one model, and cross-platform behavior is unconfirmed.
- The eight-case held-out deterministic check matched 5/8 outcomes. The three
  Flask cases returned `baseline_tests_failed`; the harness did not preserve
  the underlying pytest errors. Existing held-out report/checkpoint references
  make benchmark provenance unconfirmed.
- In isolated `jwt_multi_break` probes, PyJWT 1.7.1 passed its visible tests
  but failed a hidden version requirement. PyJWT 2.15.0 with the unmodified
  app failed both visible tests and four of five hidden tests.
