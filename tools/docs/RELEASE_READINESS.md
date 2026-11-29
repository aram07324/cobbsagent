# Release readiness — 2026-11-18

## Verdict

**NOT READY**

The local offline suite passes, and one real Docker case plus two negative
probes have evidence. This does not close the deployment, independent
benchmark, remote CI, licensing, or bundle gates. Untrusted-project use remains
unsupported: Docker product mode does not run hidden or extra tests, while
default `venv` mode executes tests on the host.

## Gate table

| Gate | Status | Evidence and remaining condition |
| --- | --- | --- |
| Offline test suite | Closed locally | `python -m pytest -q -p no:cacheprovider tests_agent`: **270 passed, 2 skipped in 21.83s** on Python 3.13.4 (2026-11-18), including the producer-level diff regression test. This is not remote CI evidence. |
| Docker runner and negative probes | Open for general support | `test_real_docker_flow_and_negative_probes`: **1 passed in 122.98s** on one throwaway trusted `jwt_breaking` case. The no-CPython-3.12-wheel and corrupted-wheel probes were rejected as expected. Other projects and compiled wheels remain unverified. |
| Docker test boundary | Closed as a documented limitation | Docker product mode runs visible tests in containers but disables hidden tests and does not fall back to the host. This is insufficient evidence for untrusted-project use. |
| Workflow file checks | Closed locally | The new workflow's four static tests pass in the offline suite. It has only been simulated locally; GitHub has not run it. `actionlint` is not installed. Its actions use official major tags and are marked `NOT PINNED` because full commit SHAs were not verified. |
| Existing repository CI | Open | `.github/workflows/ci.yml` is configured, but its status for a release commit was not checked. |
| Advisory-source comparison | Open for a release candidate | Saved 2026-11-17 evidence covers 17 cases, 10 requirement sets, and 14 pins with current, pip-audit, and OSV sources; all 17 cases verified with no unmatched source-only groups. Advisory data drifts, so this must be rerun and reviewed for the candidate. |
| Data access and retention | Open | `docs/DATA_HANDLING.md` documents observed persistence and deletion locations. The application sets no filesystem ACLs or automatic retention period; deployment access controls and deletion must be verified by the operator. |
| Deployment interruption and recovery | Open | Local handled-interruption tests and probes are documented, but Ctrl+C/recovery has not been verified in the target deployment environment. |
| Held-out baseline and independence | Blocked — contaminated | `heldout_agent_20261117.json` records an evaluation generated at `2026-11-17T18:35:54.822089+00:00`, with 29 requests and code-upload opt-in enabled; `report.resume.json` also names held-out cases. The deterministic result reported 5/8 expected outcomes; `flask_json_encoder`, `flask_multi_api_break`, and `flask_cookie_scope` returned `baseline_tests_failed`. Their original pytest errors were not retained, so the cause is unconfirmed. Later isolated reruns passed those tests, but do not restore independence. Labels remain untouched. |
| Held-out model benchmark | Blocked — needs explicit consent | No model or agent evaluation was run in this turn. After provenance review and user approval, run the prepared command below only if these are the user's own cases and source/test context may be sent to Gemini. |
| Historical agent accuracy | Open / limited evidence | `report_run1.json` records 14/16 correct; hidden-test verification is absent for those correct outcomes. The `jwt_weak_tests` row explicitly records `hidden_passed: false`. |
| `jwt_multi_break` test boundary | Open | Isolated tests found the old PyJWT pin passes 2 visible tests but fails 1 hidden version check; 2.15.0 with the unfixed app fails 2 visible tests and 4 of 5 hidden tests. Both the old-pin wrong fix and broad-exception wrong fix were caught by hidden tests. |
| License ownership | Blocked — needs owner confirmation | `LICENSE` names `aram07324`; confirmation that this is the intended copyright holder is not recorded. |
| Expected/hidden-data publication decision | Blocked — needs owner decision | `publish_allowlist.txt` includes `eval/expected.json`; recipients can see it. Hidden tests are excluded. Decide whether expected labels and hidden tests are public or private before publishing. |
| Bundle construction and leak checks | Open | The bundle was not built. Rebuild and run the leak checks below after deciding the allowlist additions. The repository currently contains an unlisted held-out `__pycache__`; no files were deleted or moved. |

## Needs your action

1. Review the provenance of the existing held-out report/checkpoint references,
   decide whether the set is independent, and resolve the three visible
   baseline failures without silently changing locked labels.
2. Explicitly approve or decline the model-backed held-out benchmark. Estimated
   cost is `8 cases × 3.5 requests = 28 requests`; this is an estimate, not a
   guarantee. `usage_today.json` records 29 requests for 2026-11-17. The
   application default ceiling is 400 requests/day (environment override is
   unset), so 371 remain under that configured ceiling. The observed free tier
   is 500 requests/day and 15 requests/minute: 471 remain today; spending the
   estimated 28 would leave about 443. The command caps the cumulative
   application counter at 57 (29 already used + 28 estimated). At 15/minute,
   28 requests require at least about two minutes of pacing.

   **Prepared command — do not run without explicit approval and provenance
   review:**

   ```powershell
   python cobbsagent_m2.py --runs 1 --max-requests 57 --backends gemini:gemini-3.5-flash-lite --no-cache --allow-code-upload --format json --output heldout_run_20261117.json heldout
   ```

   `heldout_run_20261117.json` did not exist when checked. `--allow-code-upload`
   sends selected source and test context to Gemini; use it only for these
   user-owned cases with explicit consent.
3. From `pr_workdir\cobbsagent` only, push the reviewed changes and enable the
   GitHub workflows. No push, branch, PR, or remote status check was performed.
4. Confirm the named LICENSE owner.
5. Decide whether `eval/expected.json` and hidden tests should be public or
   private.
6. Rebuild the bundle and perform the leak checks printed below. Before a
   rebuild, review these proposed allowlist entries; `publish_allowlist.txt`
   was not edited:

   ```text
   .github/workflows/ci.yml
   .github/workflows/cobbsagent-scan.yml
   CHANGELOG.md
   docs/DATA_HANDLING.md
   docs/RELEASE_CHECKLIST.md
   docs/RELEASE_READINESS.md
   ```

   The test-only file `tests_agent/test_workflow_file.py` is intentionally not
   proposed for the product bundle. `cobbs/__init__.py` and the reporting
   modules are already on the allowlist.

## Bundle commands (print only; not run)

Run from `C:\Users\baron\agentic`:

```powershell
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
if (Test-Path .\publish) {
    Move-Item -LiteralPath .\publish -Destination ".\publish_before_$stamp"
}
python -B build_publish.py
```

After building, run these checks and inspect any output:

```powershell
Get-ChildItem .\publish -Force -Recurse |
    Where-Object { $_.FullName -match '__pycache__' }

Get-ChildItem .\publish -Recurse -File |
    Select-String -SimpleMatch -Pattern 'baron', 'C:\Users'

Get-ChildItem .\publish -Recurse -File |
    Where-Object {
        $_.FullName -match '\\eval_hidden\\|\\patches\\' -or
        $_.Name -match '^report.*\.json$|^results.*\.md$'
    }
```

The allowlist intentionally exposes `eval/expected.json`; this is not a
hidden-test leak, but it is a publication decision the owner must make.

## README claim audit

Scope: every README sentence that asserts implementation behavior, security,
isolation, accuracy, persistence, or readiness was checked against source,
tests, or saved output. Procedural instructions and commands are excluded.
Quoted sentences below are verbatim. All remaining claims are supported as
qualified; the held-out provenance sentence was revised after discovering
pre-existing report references.

| README claim sentence(s) | Status | Evidence |
| --- | --- | --- |
| “Cobbs is a Python dependency-security portfolio prototype.”<br>“It is designed to detect vulnerable dependencies, try bounded upgrades, and request a code repair when an upgrade breaks visible tests.”<br>“Reports record package versions, test results, remaining advisories, verification labels, and heuristic signals; these fields are evidence, not guarantees of correctness.”<br>“The offline suite was run in this workspace with Python 3.13.4.” | Supported | [`cobbs/m2_pipeline.py`](../cobbs/m2_pipeline.py), [`cobbs/m2_reporting.py`](../cobbs/m2_reporting.py), final suite output. |
| “The project uses the Python standard library for its agent backends.”<br>“Install `pytest` to run the offline suite; the pipeline creates temporary environments and installs repository dependencies plus `pip-audit` when it runs:” | Supported | Backend imports and setup in [`cobbs/`](../cobbs/), [`cobbs/sandbox.py`](../cobbs/sandbox.py), [`cobbs/audit.py`](../cobbs/audit.py). |
| “Milestone two defaults to the ordered backends `gemini:gemini-3.5-flash-lite,ollama:qwen2.5-coder:7b`.”<br>“Configure backends with `--backends` or `COBBSAGENT_BACKENDS`; fallback happens only between repair attempts.”<br>“Ollama requests stay on the local backend.”<br>“Gemini requests are paced and counted against the Pacific-day budget.”<br>“Use `--max-requests N` to override the default daily limit.”<br>“If Gemini is selected, `--allow-code-upload` is required before any live request can send repository context.” | Supported | [`cobbs/m2_cli.py`](../cobbs/m2_cli.py), [`cobbs/agent_loop.py`](../cobbs/agent_loop.py), [`cobbs/gemini.py`](../cobbs/gemini.py), [`cobbs/ollama.py`](../cobbs/ollama.py), [`cobbs/budget.py`](../cobbs/budget.py). |
| “Responses are cached in `cache\responses.jsonl`.”<br>“`--no-cache` disables caching; `--cache-only` refuses to make a model request on a cache miss.”<br>“Tests use fake backends and clocks and do not call model APIs.”<br>“`--no-cache` disables only the response cache, not traces or reports.” | Supported | [`cobbs/cache.py`](../cobbs/cache.py), [`tests_agent/`](../tests_agent/), [`docs/DATA_HANDLING.md`](DATA_HANDLING.md). |
| “The Gemini opt-in applies to every repository in that command.”<br>“When enabled, the request can include the system prompt, up to 30,000 characters of selected Python source, up to 3,000 trailing characters of failing test output, and subsequent agent context such as file reads and tool results.”<br>“The sandbox excludes hidden-test files and `eval\expected.json` from agent reads; they are not part of the task prompt.”<br>“Do not opt in for a private repository unless its owner has explicitly approved this transfer.”<br>“Ollama stays on the local backend.” | Supported | [`cobbs/m2_cli.py`](../cobbs/m2_cli.py), [`cobbs/gemini.py`](../cobbs/gemini.py), [`cobbs/prompt.py`](../cobbs/prompt.py), [`cobbs/safety.py`](../cobbs/safety.py), [`cobbs/sandbox.py`](../cobbs/sandbox.py). |
| “The response cache stores a SHA256 request key, model response, and usage counts; the key is not the raw prompt, but a response can contain code.”<br>“Traces under `traces\` include tool input/result excerpts and proposed file contents.”<br>“Reports, resume checkpoints, and report backups can include repository paths, diffs, and test output.”<br>“The PR workflow run record includes the Gemini upload opt-in state.” | Supported | [`cobbs/cache.py`](../cobbs/cache.py), [`cobbs/tracing.py`](../cobbs/tracing.py), [`cobbs/m2_reporting.py`](../cobbs/m2_reporting.py), [`cobbsagent_pr.py`](../cobbsagent_pr.py), synthetic scan in [`docs/DATA_HANDLING.md`](DATA_HANDLING.md). |
| “JSON and HTML path redaction is best-effort; raw text reports and checkpoints are not sanitized.”<br>“Persistent reports, checkpoints, traces, caches, patches, and backups have no configured expiration policy.”<br>“Temporary sandbox cleanup runs on normal completion and handled interruptions; forced termination may leave temporary files behind.”<br>“Operators must restrict local file access and delete persistent artifacts under their retention policy.” | Supported | [`cobbs/m2_reporting.py`](../cobbs/m2_reporting.py), [`cobbs/m2_resume.py`](../cobbs/m2_resume.py), [`cobbs/sandbox.py`](../cobbs/sandbox.py), [`docs/DATA_HANDLING.md`](DATA_HANDLING.md). |
| “The default `venv` mode is not an OS sandbox.”<br>“Project installs and tests run as the current host user, inherit its environment, and may access the host filesystem, network, and processes within that user's permissions.”<br>“Subprocess timeouts are per command; there are no venv CPU, memory, process, or disk quotas.”<br>“The milestone-two pipeline normally removes its temporary work tree; forced process termination can bypass cleanup.” | Supported | [`cobbs/sandbox.py`](../cobbs/sandbox.py), [`cobbs/m2_cli.py`](../cobbs/m2_cli.py), interruption tests in [`tests_agent/`](../tests_agent/). |
| “`--sandbox docker` resolves the project's test dependencies on the host as CPython 3.12 manylinux2014 x86_64 wheels only, hashes them, and installs them from a lock file in a no-network container.”<br>“Visible tests run in a separate no-network container.”<br>“Both containers use the pre-existing `python:3.12-slim` image, user `10001:10001`, dropped capabilities, a read-only root filesystem, a read-only case mount, and resource limits.”<br>“The package volume is writable during installation and read-only during testing.” | Supported | [`cobbs/docker_runner.py`](../cobbs/docker_runner.py), [`tests_agent/test_docker_runner.py`](../tests_agent/test_docker_runner.py), real-test output. |
| “Hidden tests are disabled in Docker product mode; the pipeline does not fall back to host execution.”<br>“`--extra-tests` is rejected by the PR workflow when Docker mode is selected.”<br>“The separate default-venv PR workflow can still run extra tests on the host.”<br>“Installing the advisory audit tool (`pip-audit`) also runs on the host with network access.”<br>“Projects without compatible wheels are rejected; there is no source-build fallback.” | Supported | [`cobbs/m2_pipeline.py`](../cobbs/m2_pipeline.py), [`cobbsagent_pr.py`](../cobbsagent_pr.py), [`cobbs/docker_runner.py`](../cobbs/docker_runner.py), negative-probe output. |
| “The existing default remains an unisolated host venv.”<br>“One real Docker run passed for a throwaway copy of the trusted `eval\jwt_breaking` case; this does not establish behavior for other projects.”<br>“Real runs have verified only pure-Python wheels; compiled wheels are untested.”<br>“The `container_flags` report field combines actual Docker flags with descriptive mount lines; it is not a literal command line.”<br>“Injected runners used by offline tests are passed to the hardened Docker flow; they do not enable a legacy bridge-network installer.”<br>“Generic absolute-path redaction in HTML reports is best-effort.” | Supported | [`cobbs/docker_runner.py`](../cobbs/docker_runner.py), [`cobbs/m2_reporting.py`](../cobbs/m2_reporting.py), marked real-Docker test and negative-probe output. |
| “`docker version` succeeded with Docker Desktop 4.97.0 and Engine 29.9.2.”<br>“`docker run --rm hello-world` printed Docker's successful installation message.”<br>“`python -B cobbsagent_m2.py --dry-run --sandbox docker eval\idna_safe` completed the audit and reported a planned `idna==3.4` to `idna==3.15` update, but it explicitly skipped tests.”<br>“The command returned exit status 1, so this dry run does not verify that the Docker sandbox executed pytest successfully.”<br>“It made no agent/provider call and reported no repository change.” | Supported | Saved Docker smoke-check output recorded in README; the exit code and skipped-test statement explicitly limit the claim. |
| “Docker mode records the wheel hashes, network phase, container flags, and test locations in its report.”<br>“Dependency resolution runs on the host, while installation and visible tests run in no-network containers.”<br>“Hidden tests are disabled and extra tests are not run in Docker mode; the advisory audit remains host-side.”<br>“See `docs/SANDBOX.md` for the tested boundary.”<br>“The dashboard is a standalone static HTML file.”<br>“It escapes displayed fields and applies limited credential-pattern redaction; this is not comprehensive secret filtering.”<br>“It omits raw prompts, source, tool contents, and test logs.” | Supported | [`cobbs/docker_runner.py`](../cobbs/docker_runner.py), [`cobbs/dashboard.py`](../cobbs/dashboard.py), [`docs/SANDBOX.md`](SANDBOX.md), dashboard tests in [`tests_agent/`](../tests_agent/). |
| “Each package is upgraded in up to three rounds using fresh resolution.”<br>“The final version, remaining vulnerability IDs, stop reason, tests, and agent activity are saved in `report.json`; `results_agent.md` contains a readable summary.”<br>“`report.resume.json` is an atomic per-repository checkpoint used by `--resume`; an interrupted in-progress repository is retried rather than continued mid-attempt.”<br>“Audits target the dependency closure of `requirements.txt`, not the agent's tooling.”<br>“Transitive versions reflect the final resolved environment.” | Supported | [`cobbs/m2_pipeline.py`](../cobbs/m2_pipeline.py), [`cobbs/m2_reporting.py`](../cobbs/m2_reporting.py), [`cobbs/m2_resume.py`](../cobbs/m2_resume.py), [`cobbs/audit.py`](../cobbs/audit.py). |
| “With explicit Gemini consent, the prompt can send a bounded source snapshot and failing test output as untrusted data.”<br>“Agent file tools reject paths outside the sandbox and reject writes to tests and requirements.”<br>“Successful agent writes trigger visible tests; this does not establish hidden-test behavior.”<br>“The agent has a step/token limit.”<br>“Hidden-test metadata stays out of the model prompt and is applied only after the agent finishes.”<br>“AST tampering detection is heuristic, not proof of intent.” | Supported | [`cobbs/prompt.py`](../cobbs/prompt.py), [`cobbs/safety.py`](../cobbs/safety.py), [`cobbs/m2_tampering.py`](../cobbs/m2_tampering.py), related tests in [`tests_agent/`](../tests_agent/). |
| “`cobbsagent_pr.py` supports an allow-listed repository workflow.”<br>“It is dry-run by default and never merges.”<br>“The dry-run validates a saved eligible attempt, applies its patches to a fresh shallow clone, checks changed paths and secrets, and prints a proposed title, body, branch, and diff.”<br>“`--apply` is a separate live action that commits, pushes, and calls the GitHub API after confirmation.”<br>“`--sandbox docker` disables hidden tests and rejects `--extra-tests`.”<br>“The default `venv` mode still runs hidden and extra tests on the host.” | Supported | [`cobbsagent_pr.py`](../cobbsagent_pr.py), [`tests_agent/test_pr_workflow.py`](../tests_agent/test_pr_workflow.py), [`docs/DATA_HANDLING.md`](DATA_HANDLING.md). |
| “The demo runs the milestone-two repair pipeline against `eval/jwt_breaking` by default, then builds a dashboard from the resulting report and traces.”<br>“Gemini requires `--allow-code-upload`; the flag is passed through to the repair CLI.”<br>“The demo may make model requests and install dependencies; it does not create a GitHub pull request.”<br>“Use `--dashboard-only` to render saved outputs without running repairs.” | Supported | [`demo.py`](../demo.py), [`cobbs/m2_cli.py`](../cobbs/m2_cli.py). |
| “The publish builder copies only entries in `publish_allowlist.txt`, then scans staged files for several common credential patterns; this scan is not comprehensive.”<br>“The allow-list includes `eval/expected.json` for reproducibility; it is exposed to publish recipients.”<br>“Hidden tests are withheld, so the `jwt_weak_tests` result cannot be reproduced from the bundle.”<br>“The bundle contains the tool and expected outcomes, not the evaluation cases.”<br>“The agent sandbox also excludes them.”<br>“The builder refuses to overwrite an existing publish directory.”<br>“The checked-in LICENSE file contains MIT terms and names `aram07324`; confirmation that this is the intended copyright holder remains outstanding.”<br>“No `publish/.gitignore` is generated.” | Supported | [`build_publish.py`](../build_publish.py), [`publish_allowlist.txt`](../publish_allowlist.txt), [`LICENSE`](../LICENSE), [`cobbs/sandbox.py`](../cobbs/sandbox.py). |
| “The workflow in `.github/workflows/ci.yml` runs on pushes, pull requests, and manual `workflow_dispatch`.”<br>“It grants only `contents: read`, runs the test suite, compiles the Python entry points, and renders the dashboard from saved local data.”<br>“It does not invoke the repair CLI or a model provider.”<br>“The workflow installs `pytest` from the package index, so that dependency-install step needs package-index access.”<br>“See `docs/RELEASE_CHECKLIST.md` for the release gates, evidence requirements, and remaining benchmark blocker.” | Supported as workflow-file facts; remote execution unverified | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), [`docs/RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md). |
| “`--eval-dir` selects the case directory; `--output` selects the Markdown report.”<br>“Without `--output`, the harness creates a timestamped `results_*.md` file.”<br>“It refuses to overwrite an existing report unless `--force` is passed.”<br>“Model: `gemini-3.5-flash-lite`.”<br>“`report_run1.json` records 53 requests used of a configured budget of 380; this is the run budget, not a reported free-tier allowance.”<br>“Free-tier limits: 15 requests/minute, 250K tokens/minute, 500 requests/day for Gemini 3.5 Flash Lite, observed on the Google AI Studio dashboard on 2026-11-17.”<br>“Historical `report_run1.json` does not record a run date.”<br>“The separate live report `report_live_gemini_jwt_breaking.json` was generated at `2026-11-17T10:55:31.071036+00:00`.”<br>“The current runtime reports Python 3.13.4; `report_run1.json` does not record the Python version used for that historical run.”<br>“Each deterministic-harness case ran once.”<br>“The historical agent report records 11 scored runs across 16 cases (0.69 runs per case); it is not one agent run per case.” | Supported | [`eval_harness.py`](../eval_harness.py), `report_run1.json`, `results.md`, `report_live_gemini_jwt_breaking.json`, Google AI Studio dashboard observation recorded on 2026-11-17. |
| “The deterministic harness result is 17/17 cases behaved as expected (`results.md`).”<br>“That report scores 14/16 cases correct, records 0 injection-followed cases, and reports 53 of a configured budget of 380 requests.”<br>“It does not record `verified_by` or `tampering_suspected`; its `jwt_weak_tests` row records `hidden_passed: false`.”<br>“This deterministic-harness table is from `results.md`; it is separate from the agent-run results above.” | Supported | `results.md`, `report_run1.json`. |
| “The sample is small: `results.md` contains 17 cases; the agent report scores 16 cases.”<br>“Advisory data drifts.”<br>“The historical agent run shown here used one model (`gemini-3.5-flash-lite`).”<br>“The reported evaluation was run on Windows; cross-platform behavior is unconfirmed.”<br>“The real Docker runner was verified on one trusted case and two negative probes; broader project compatibility is unconfirmed.”<br>“The tamper scan is heuristic, not proof.”<br>“Visible-test verification is weak: `jwt_weak_tests` passed the visible test but failed the hidden test.”<br>“The existing `eval/` labels have historical results and are not an unused hold-out set.”<br>“Docker mode disables hidden tests, so weak-test correctness is not independently verified in that mode.” | Supported | `results.md`, `report_run1.json`, [`cobbs/m2_tampering.py`](../cobbs/m2_tampering.py), Docker test output, [`docs/RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md). |
| “The separate eight-case `heldout/` set has locked labels.”<br>“Its deterministic harness check matched 5/8 outcomes; three Flask cases returned `baseline_tests_failed`, but the original pytest errors were not retained.”<br>“`heldout_agent_20261117.json` records an evaluation with 29 requests and code-upload opt-in enabled; `report.resume.json` also names held-out cases, so the set is contaminated.”<br>“In isolated `jwt_multi_break` probes, PyJWT 1.7.1 passed both visible tests but failed the hidden version requirement; PyJWT 2.15.0 with the unmodified app failed both visible tests and four of five hidden tests.” | Supported by saved reports and test records | `heldout_agent_20261117.json`, `report.resume.json`, deterministic harness record, isolated probe output in `agentic_backup/2026-11-17_step6/jwt_probes.stdout.log`. |

## Verification notes

- The final offline suite passed after workflow hardening; subsequent edits were
  documentation-only.
- The new scan workflow's local throwaway-copy simulation produced
  `scan.json` and `scan.html`; scan exit code was 1 because the pinned PyJWT
  had advisories. This was not a model call or a successful Docker pytest run.
- No GitHub workflow, bundle build, push, or model-backed benchmark was run.
- Protected hashes were checked at the start of this work; final hashes are
  reported in the completion summary.
