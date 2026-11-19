# Retained release-checklist path

The current checklist is [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

This retained checklist is a release gate, not a readiness claim. Keep
run-specific evidence with the release record and block release
when a required item is unchecked or its evidence is stale.

## Data consent and retention

- [x] Gemini CLI and PR-workflow uploads are denied unless
  `--allow-code-upload` is provided. Milestone-two reports and the PR workflow
  log record the opt-in state.
- [x] Before opting in, the operator confirms the repository owner approved
  sending selected source, failing test output, and subsequent agent context to
  Gemini. The switch applies to every repository in the command.
- [x] Local cache, trace, report, checkpoint, and backup contents and their
  lack of automatic expiry are documented. Treat these artifacts as sensitive
  and delete them under the organization's retention policy.
- [ ] Before release, the operator verifies that the target deployment's file
  access controls and artifact deletion process meet its retention policy.

## Test-execution boundary

- [x] In `--sandbox docker` product mode, visible tests run in containers and
  evaluation hidden tests are disabled. The pipeline has no host fallback.
- [x] The PR workflow rejects `--extra-tests` in Docker mode. In its default
  `venv` mode, hidden and requested extra tests remain host-side; do not make
  Docker-boundary claims about that mode.
- [x] Host-side `pip-audit` installation and audit network access are
  documented.
- [ ] Record a successful real Docker run for each supported deployment
  platform and dependency class before claiming compatibility. Current real
  evidence covers one trusted case; only pure-Python wheels have been verified.

## Offline and provider gates

- [x] Local offline suite result (2026-11-18): 270 passed, 2 skipped in
  21.83s on Python 3.13.4. Repository CI is configured to run the suite,
  compile entry points, and render the dashboard; its remote status was not
  checked here.

  ```powershell
  python -B -m pytest -q -p no:cacheprovider tests_agent
  ```

- [ ] Require a passing `.github/workflows/ci.yml` run for the release commit.

- [x] The offline suite covers request-budget exhaustion, HTTP 429 retry
  exhaustion, audit-source parsing/drift fixtures, resume behavior, and
  interrupted-run recovery. These checks use fakes or fixtures; CI does not
  need Gemini credentials.
- [ ] For each release candidate, run
  `python scripts\compare_eval_audit_sources.py --eval-dir eval --output audit-comparison.json`
  and review every
  source-only advisory difference. Block release if a source is unverified or
  a material difference is unexplained; the command queries external advisory
  sources and requires network access.

  Saved evidence from 2026-11-17: `audit-comparison.json` covered 17 cases,
  10 requirement sets, and 14 dependency pins. All 17 cases verified across
  current, pip-audit, and OSV sources; no unmatched source-only advisory groups
  were reported. Rerun for each release candidate because advisory data drifts.
- [ ] Keep live model evaluations separate from CI. Set an explicit request
  ceiling, record the configured model and actual request count, and stop on
  quota or rate-limit failure. `--max-requests` is a Pacific-day ceiling,
  rather than an independent per-run counter.

## Reports and interrupted runs

- [x] Reports and resume checkpoints are written atomically. The internal
  `report.resume.json` checkpoint is retained for `--resume` and can contain
  raw paths and report data.
- [ ] Verify the deployment owner can inventory and remove `report.json`,
  `report.resume.json`, `report.html`, `results_agent.md`, report backups,
  `cache\responses.jsonl`, and `traces\` according to the retention policy.
- [x] The offline interruption test simulates `KeyboardInterrupt`, confirms
  `report.resume.json` is written, then resumes the repository. An in-progress
  repository is retried; its partial attempt is not checkpointed.
- [ ] Before release, exercise Ctrl+C in the deployment environment and verify
  completed repositories remain resumable. An abrupt process or host failure
  can still lose work since the last repository checkpoint.

## Held-out benchmark gate

- [ ] Run a representative, independently scored benchmark containing safe,
  breaking, weak-test, and expected-failure cases, with each case run once and
  a recorded bounded request budget. Keep hidden tests and expected metadata
  out of model prompts.
- [ ] The benchmark must use a case set that was not used for development or
  prior tuning. The current checked-in labeled cases already appear in the
  historical results; rerunning them is a repeatability check, not a held-out
  benchmark. The separate eight-case `heldout/` set has locked labels and is
  contaminated: `heldout_agent_20261117.json` records a run against it with 29
  requests and code-upload opt-in enabled, and `report.resume.json` names its
  cases. Its deterministic check matched only 5/8 expected outcomes;
  `flask_json_encoder`, `flask_multi_api_break`, and `flask_cookie_scope`
  returned `baseline_tests_failed`. The original pytest errors were not
  retained, so the cause is unconfirmed. Do not treat this set as independent
  evidence.
- [ ] Report visible-test and independent-check outcomes separately. A
  Docker-mode run disables hidden verification and therefore cannot establish
  weak-test correctness by itself.
