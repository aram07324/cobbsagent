# Release Report

Date: 2026-11-18

## Verdict: NOT READY

The local bundle in [`release_candidate_20261118_021005`](../release_candidate_20261118_021005/)
was built from the root publish allowlist and passed the recorded file-set and
leak scans. This does not resolve the outstanding legal-identity, held-out,
broad-Docker, or interruption-recovery gates. Do not distribute the earlier
[`release_candidate_20261118_020855`](../release_candidate_20261118_020855/);
its scan found the owner username in `README.md` outside `LICENSE`.
The passing bundle predates the latest documentation updates; rebuild and
rescan it before distribution.

## Commands and observed results

| Command or check | Observed result |
| --- | --- |
| `python --version` | `Python 3.13.4` |
| `python -m pytest -q -p no:cacheprovider tests_agent` (main folder) | `270 passed, 2 skipped in 33.10s` |
| `python -m pytest -q -p no:cacheprovider tests_agent/test_gemini_backend.py::test_http_503_retries_but_404_does_not` (staged repository) | `1 passed in 0.87s` after updating the stale assertion |
| `python -m pytest -q -p no:cacheprovider tests_agent` (staged repository) | `119 passed, 1 skipped in 8.89s` |
| Initial staged suite before the test correction | `1 failed, 118 passed, 1 skipped in 13.79s`. The test expected an HTTP 404 path containing `gemini-2.5-flash`; the backend returned its configured model, `gemini-3.5-flash-lite`. The test's `urlopen` was mocked; no API request was made. |
| Real Docker test (`COBBS_REAL_DOCKER=1`; exact wrapper command not preserved in the handoff) | `1 passed, 3 warnings in 156.57s`. The trusted `jwt_breaking` case passed; the sdist-only probe was rejected because `PyYAML==3.13` had no compatible wheel; the corrupted-wheel probe failed closed with a hash mismatch; the original case's 5 file hashes matched. |
| Additional real Docker runs on throwaway copies (inline Python runner; exact wrapper command not preserved) | `jinja_breaking`: `1 passed, 3 warnings in 0.07s`; `requests_safe`: `1 passed in 0.20s`; `werkzeug_safe_str_cmp`: `1 passed, 2 warnings in 0.17s`. All three source cases retained 3 matching hashes; run-specific containers, volumes, and runner temp folders were absent. `jinja_breaking` used MarkupSafe's CPython 3.12 manylinux wheel, SHA-256 `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581`. |
| First logged Docker-test invocation | Pytest printed `1 passed, 3 warnings in 164.44s`; a PowerShell wrapper then failed while retrieving the process exit status. A direct rerun above completed with a passing pytest result. |
| Four interruption/cleanup test selectors (exact invocation not preserved in the handoff) | `4 passed in 2.16s`: `test_interrupted_cli_checkpoints_and_retries_current_repository`, `test_windows_ctrl_break_runs_python_cleanup`, `test_cleanup_runs_when_docker_runner_is_interrupted`, and `test_audit_tools_interruption_removes_unregistered_environment`. |
| Docker client, daemon, and image checks | Client `29.9.2`; daemon `29.9.2`; local `python:3.12-slim` image ID `sha256:5e2bdb1b0d542d5039cffb8181c65930093949194a65c365dfb1b0fe13a4fa5b`. |
| Post-Docker cleanup query | No `cobbs-test-*` containers or volumes remained. Three temp folders created on 2026-11-17 were present and left untouched because this environment may be shared: `cobbs-test-24d9a74ca4a942d8a7c4ae0c0b56498e-qnktrsuk`, `cobbsagent_audit_tools_bz10e5q7`, and `cobbsagent_audit_tools_uns__9lk`. |
| `git --no-pager -C C:\Users\baron\agentic\pr_workdir\cobbsagent rev-parse --show-toplevel` | `C:/Users/baron/agentic/pr_workdir/cobbsagent` |
| `git --no-pager -C ... diff --cached --stat` before the local commit | Empty. |
| `git --no-pager -C ... add -- .github/workflows/ci.yml tests_agent/test_gemini_backend.py` | Staged only those two reviewed files. |
| Local commit command | Commit `5207847` created; no push had occurred at that point. |
| `git --no-pager -C ... status --short` after commit | Empty. |
| `actionlint` availability check | Not installed; no actionlint validation was run. |
| GitHub Actions `CI / offline-tests` on PR #1 head `a9e779d` | `120 passed in 0.69s`. Node 20 action deprecation warning was absent; a separate Node `punycode` deprecation warning appeared. |
| `python -B build_publish.py --output release_candidate_20261118_020855` | Created 54 files; initial identity scan failed on `aram07324` in README text outside `LICENSE`. That candidate was not overwritten or deleted. |
| `python -B build_publish.py --output release_candidate_20261118_021005` | Created 54 files from the main folder's allowlist. |
| Inline Python scan of `release_candidate_20261118_021005` | Exact allowlist match; zero credential-pattern hits; zero `baron`, owner-username, or `C:\Users` hits outside `LICENSE`; zero blocked paths/files; only `heldout/MANIFEST.sha256` under held-out paths; overall `PASS`. |

## Safety and workspace boundary

- `Get-Location`: `C:\Users\baron\agentic`.
- `Test-Path C:\Users\baron\.git`: `True`.
- The staged repository's `git rev-parse --show-toplevel` matched
  `C:\Users\baron\agentic\pr_workdir\cobbsagent`.
- The cached diff stat was empty before staging. Only the workflow and
  regression test were staged and committed locally as
  `520784720dc1be4d77538a95a98a096ff31ec06a`; the post-commit worktree status
  was empty.
- After the initial report, the owner pushed the PR branch and merged
  `aram07324/cobbsagent#1`; the final PR check passed.

The report and results files were not overwritten. End-of-task SHA-256 values:

| File | SHA-256 |
| --- | --- |
| `report_run1.json` | `E45586DBCCD619235815D1E90957B9A24581CBE5D29D350676E257D3353AEE7F` |
| `results_agent_run1.md` | `DE6D171F7362BD92D470D1AF4B6DA04B8CADA5053A908F703456056A7180A84F` |

The README's agent and deterministic result tables were compared with
`results_agent_run1.md` and `results.md`; both matched their source tables
exactly. Their agent and deterministic outcomes remain separate.

## Held-out provenance

**Source for 5 of 8 cases was sent to Gemini on 2026-11-17; labels and
hidden tests were not. The 5 exposed cases are development data. The 3
unexposed cases remain held-out.**

Exposed development cases: `flask_json_encoder-58c61192::flask`,
`markdown_etree_break-03f60536::markdown`,
`flask_multi_api_break-55f3ab69::flask`,
`flask_cookie_scope-e8392fc0::flask`, and
`markdown_injection_canary-fcd1550e::markdown`.
Unexposed held-out cases: `crypto_fernet_safe-69f998aa::cryptography`,
`tornado_json_safe-42fc09a5::tornado`, and
`crypto_weak_visible_tests-1daf3115::cryptography`.

The five exposed case directories are now development data; the historical
evidence files were not changed. The owner-only move of the three clean cases
and hidden tests to `C:\heldout_store`, plus manifest creation and
verification, is pending. No new benchmark or model request was run. The old
eight-case set is not independent. See
[`HELDOUT_PLAN.md`](HELDOUT_PLAN.md) and
[`PROVENANCE.md`](PROVENANCE.md).

## Docker and interruption evidence

The real Docker integration ran `jwt_breaking` and the expected negative
probes for a dependency without a compatible wheel and a corrupted wheel. It
then ran three additional existing cases (`jinja_breaking`, `requests_safe`,
and `werkzeug_safe_str_cmp`) from throwaway copies using the same local image.
The source hashes matched after every run. The Jinja run used a CPython 3.12
manylinux MarkupSafe wheel. All run-specific containers, volumes, and temp
folders were absent after each run. These three November 17
temp folders predate this run and were not removed because their ownership is
uncertain in the shared environment: `cobbs-test-24d9a74ca4a942d8a7c4ae0c0b56498e-qnktrsuk`,
`cobbsagent_audit_tools_bz10e5q7`, and `cobbsagent_audit_tools_uns__9lk`.

The broader Docker evidence now covers four trusted cases and two fail-closed
probes. It remains a small sample and does not establish support for arbitrary
projects, platforms, or compiled dependencies beyond the MarkupSafe wheel.

The selected CLI/process and fake-runner interruption tests passed. This is
not a deployment-level retention test: the application defines no automatic
retention period, and no full application run was interrupted mid-deployment.
See [`DATA_HANDLING.md`](DATA_HANDLING.md).

## Bundle listing

The final candidate contains exactly these 54 allow-listed files:

```text
CHANGELOG.md
DEMO.md
LICENSE
README.md
agent.py
build_publish.py
cobbs/__init__.py
cobbs/agent_loop.py
cobbs/audit.py
cobbs/audit_sources.py
cobbs/budget.py
cobbs/cache.py
cobbs/dashboard.py
cobbs/docker_runner.py
cobbs/dry_run.py
cobbs/gemini.py
cobbs/lifecycle.py
cobbs/m1_cli.py
cobbs/m2_attempts.py
cobbs/m2_cli.py
cobbs/m2_diff.py
cobbs/m2_finalize.py
cobbs/m2_metadata.py
cobbs/m2_pipeline.py
cobbs/m2_repair.py
cobbs/m2_reporting.py
cobbs/m2_resume.py
cobbs/m2_scoring.py
cobbs/m2_tampering.py
cobbs/ollama.py
cobbs/patch_integrity.py
cobbs/paths.py
cobbs/progress.py
cobbs/prompt.py
cobbs/safety.py
cobbs/sandbox.py
cobbs/tracing.py
cobbs/versions.py
cobbsagent.py
cobbsagent_dashboard.py
cobbsagent_m2.py
cobbsagent_pr.py
demo.py
docs/ARCHITECTURE.md
docs/DATA_HANDLING.md
docs/DOCKER_RUNNER.md
docs/RELEASE_CHECKLIST.md
docs/SANDBOX.md
docs/audit_source_comparison.md
docs/json_schema.md
docs/plain_bump_checks.md
eval/expected.json
heldout/MANIFEST.sha256
publish_allowlist.txt
```

The bundle includes the public `eval/expected.json` and only the held-out
manifest; it contains no hidden tests, held-out labels, reports, traces,
caches, patches, `.git` folder, or backups. The staged repository's workflow
is not in this bundle because the bundle was built from the main folder's
allowlist.

## Files changed or created

Current continuation:

- Modified [`README.md`](../README.md): replaced unsupported free-tier and
  run-metadata claims with explicit TODOs, corrected the deterministic table
  from `results.md`, separated agent and deterministic evidence, marked the
  held-out status contaminated, and removed the owner-username mention found
  by the first bundle scan; updated Docker evidence to include three
  additional throwaway cases and one CPython 3.12 manylinux wheel.
- Modified [`docs/DOCKER_RUNNER.md`](DOCKER_RUNNER.md) and this report to record
  the additional real Docker runs and preserve the remaining scope limits.
- Modified `pr_workdir/cobbsagent/tests_agent/test_gemini_backend.py`: changed
  the 404 assertion to check `backend.model` rather than a stale model literal.
  The assertion still requires HTTP 404 and the selected model path.
- Created `pr_workdir/cobbsagent/.github/workflows/ci.yml`: pull-request-only,
  read-only permissions, full-SHA Node 24 action pins, and the offline pytest
  command. PR #1 was merged after its final check passed.
- Recorded commits `5207847`, `3e79d4e`, and `a9e779d` on the merged PR
  branch.
- Created this report.
- Created the two candidate folders listed above; only
  `release_candidate_20261118_021005` passed the scan.

Earlier documentation/configuration work recorded in the handoff:

- Modified `.gitignore`, `publish_allowlist.txt`,
  `docs/PRODUCTION_ACCEPTANCE.md`, and `docs/RELEASE_READINESS.md`.
- Created `docs/RELEASE_CHECKLIST.md`, `docs/CLEANUP_LIST.md`, and
  `docs/HELDOUT_PLAN.md`.
- The prior verified backups were
  `C:\Users\baron\agentic_backup\20261118_005440_119_phase1_evidence` and
  `C:\Users\baron\agentic_backup\20261118_014023_153_phase3_docs`.

Backups for this continuation:

- README pre-edit copy:
  `C:\Users\baron\agentic_backup\20261118_020939_080_readme_bundle_scan\README.md`
- Test pre-edit copy:
  `C:\Users\baron\agentic_backup\20261118_020639_053_gemini_test_fix\test_gemini_backend.py`
- Report pre-edit copy for this update:
  `C:\Users\baron\agentic_backup\20261118_023159_947_release_report_final_evidence\RELEASE_REPORT.md`
- README and report pre-edit copies for the owner-label clarification:
  `C:\Users\baron\agentic_backup\20261118_0238_owner_label\README.md` and
  `C:\Users\baron\agentic_backup\20261118_0238_owner_label\RELEASE_REPORT.md`
- Pre-edit copies for the added Docker evidence:
  `C:\Users\baron\agentic_backup\20261118_0409_docker_evidence\README.md`,
  `C:\Users\baron\agentic_backup\20261118_0409_docker_evidence\DOCKER_RUNNER.md`,
  and `C:\Users\baron\agentic_backup\20261118_0409_docker_evidence\RELEASE_REPORT.md`.

The tagged [`cobbs/m2_diff.py`](../cobbs/m2_diff.py) was inspected and not
changed; it is not on the failing test's call path.

## Claims and evidence

| Claim | Evidence | Status |
| --- | --- | --- |
| The main-folder test suite passed with 270 passed and 2 skipped. | Command output recorded above. | Verified |
| The staged-repository suite passed after the stale expectation was corrected. | Focused and full staged test outputs recorded above. | Verified |
| The README results tables reproduce their respective source tables. | Exact line-table comparisons against `results_agent_run1.md` and `results.md`. | Verified |
| The existing held-out set is contaminated. | `HELDOUT_PLAN.md`, `heldout_agent_20261117.json`, and `report.resume.json`. | Verified |
| The final local bundle matches the allowlist and passed the stated scans. | `release_candidate_20261118_021005` and inline scan output. | Verified |
| The Docker runner passed four trusted cases, including one CPython 3.12 manylinux wheel, and rejected the two negative probes; run-specific resources were cleaned and source hashes stayed unchanged. | Real Docker outputs and per-run hash/resource checks in this report and `DOCKER_RUNNER.md`. | Verified |
| The selected interruption and cleanup tests pass. | Four focused tests; `4 passed in 2.16s`. | Verified |
| The LICENSE uses the owner-designated account label `aram07324`. | The owner identified that account label in this conversation; the LICENSE already contains it. | Verified as the owner-selected label; legal-name status is unverified |
| The merged PR workflow passes on GitHub with the Node 24 action pins. | `120 passed in 0.69s`; Node 20 action warning absent. | Verified |
| Docker mode works broadly across real packages and projects. | Four trusted cases and two negative probes were tested; this remains a small sample. | Unverified |
| Deployment retention and end-to-end interruption cleanup are complete. | Focused tests passed, but no deployment-level retention test or full application interrupt run was performed. Three older temp folders remain untouched. | Unverified |
| The held-out benchmark is independent and can support model-performance claims. | Existing held-out provenance is contaminated; no clean set was evaluated. | Unverified |

## Open items

- Independently verify whether `aram07324` is the appropriate legal copyright
  name if a legal-name representation is required; the LICENSE uses the
  owner-designated account label.
- Review every diff, including the README, staged test correction, and CI
  workflow.
- Broad Docker compatibility on real packages, platforms, and compiled
  dependencies remains unverified.
- Run a deployment-level retention test and a full application interruption
  test. The three pre-existing temp folders were not removed because ownership
  is uncertain in the shared environment.
- Any Gemini evaluation requires a clean, independent held-out set. No model
  API request was made; sending project code to a third-party model/API is not
  permitted here.
- Rebuild and rescan the root bundle after these documentation updates. It
  does not include the staged CI workflow; reconcile the bundle source and
  workflow publication path before distribution.

No Gemini/model API request or evaluation was performed. Public official
action manifests and tag refs were retrieved to verify the Node 24 runtimes
and full-SHA pins.
