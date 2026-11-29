# Held-out safeguards: code review notes

## Review scope

These notes summarize the current source for the five requested modules.
The path-filtered `git diff --stat` produced no tracked diff for them: the
enclosing Git root is `C:\Users\baron`, where the `agentic` project files
appear untracked. This is therefore a source-state review, not a verified
before/after diff. This document contains no label, hidden-test, evidence, or
held-out case content.

## `cobbs/safety.py`

**What the source does.** A run-scoped context carries the held-out flag and
case ID. `safe_path` rejects absolute paths, drive-qualified paths, `..`,
symlinks and junctions, resolved paths outside the sandbox, and reserved
held-out, development, label, manifest, hidden-test, store, and request-log
locations. In held-out context, `file_role` permits source files and denies
test and other protected files. `list_files` and prompt preloading use this
same gate; preloading is limited to 30,000 characters, and `read_file` to
20,000 characters. File and test output is wrapped as untrusted text. Test
output also has matching protected-path lines redacted and is capped at
3,000 characters.

**Model access and behavior impact.** The model can receive permitted source
and bounded test output through the prompt/tool loop, but should not read
held-out metadata, labels, hidden tests, or visible-test files in a held-out
run. Writes to protected paths and test/requirements files are rejected.
Existing held-out runs therefore have stricter source/test visibility and
bounded output than an unrestricted repository run.

**Test coverage and gaps.** The mocked safeguard tests cover protected path
examples, traversal, a visible-test read, prompt preload filtering,
redaction/truncation, and a mocked junction. The two real-symlink tests are
skipped here because Windows returned `WinError 1314`; run from elevated
PowerShell with:

```powershell
& 'C:\Program Files\Python313\python.exe' -B -m pytest -q -p no:cacheprovider tests_agent\test_heldout_safeguards.py -k "safe_path_rejects_traversal_and_symlinks or manifest_rejects_symlinked_files"
```

The tests do not exercise symlink replacement races, every possible path
spelling, or the full prompt budget boundary.

## `cobbs/m2_cli.py`

**What the source does.** The CLI recognizes held-out runs, upload approval,
and protected request logging. Before repository discovery, a held-out run
that selects Gemini and opts into code upload must provide non-empty
`--heldout-upload-approval` text. Approval text supplied for any other
combination is rejected. Accepted text is recorded in both resume metadata
and the final report. Held-out mode omits scoring metadata and defers hidden
scoring; it also requires request logging to be used only with a held-out
Gemini run.

**Upload behavior and impact.** `--allow-code-upload` enables uploads for
all selected repositories; it is not limited to held-out cases. The
held-out-specific approval check applies when Gemini is selected. Held-out
runs force hidden tests to be skipped for owner-side scoring. These checks
can stop an existing held-out invocation before discovery or processing.

**Test coverage and gaps.** Tests cover the approval predicate, rejection
before discovery, an approval override without constructing a backend, and
report metadata recording. They do not run the full CLI pipeline, persist a
real checkpoint/report, or exercise all cache/backend flag combinations.
Approval is recorded as supplied text; the code does not independently
authenticate who supplied it.

## `cobbs/heldout_files.py`

**What the source does.** This module classifies file paths and detects
symlinks and Windows reparse-point junctions. In held-out mode, ordinary
`.py` source can be classified as model source; test files, expected labels,
manifests, and protected path components are classified as protected.

**Security behavior and impact.** Callers can share one role policy instead
of independently deciding which artifacts are model-visible. A path with a
reserved component is protected even if its leaf name looks like source.

**Test coverage and gaps.** The safeguard tests cover representative roles
through `safe_path`, mock the reparse-point check, and test the link detector
with synthetic `lstat` results. Real symlink creation is skipped in this
environment. They do not exhaustively test every path-role combination or
filesystem race.

## `cobbs/agent_loop.py`

**What the source does.** `run_agent` sends the system prompt and current
message history to an injected backend, parses only the allowlisted action
names, dispatches tools, and appends tool results to the next model turn.
It tracks token use and steps, logs outcomes, and raises an annotated
`AgentRunError` for backend failures.

**Security behavior and impact.** This loop does not itself enforce file
access boundaries; it relies on `safety.py` for reads, writes, and output
filtering. Any tool result returned by that layer becomes model-visible in
the next request, so that boundary is security-critical. Bounded steps and
token accounting can cause a run to finish as `gave_up`.

**Test coverage and gaps.** The mocked held-out safeguard test file does not
directly exercise `run_agent` message sequencing, step exhaustion, or
backend-failure accounting. No real backend was called in the requested
test run.

## `cobbs/gemini.py`

**What the source does.** Gemini upload is disabled unless
`allow_code_upload` is enabled. When full request logging is enabled, the
backend requires held-out case context, rejects a log directory inside the
workspace, hashes the serialized request body, and appends a timestamped
JSON record to a per-case JSONL file. The request body includes the system
text and accumulated messages; later messages can contain tool results.
Logging occurs before the HTTP request, including for retries.

**Security behavior and impact.** Full logs can contain source and other
model-visible data. Logging failures stop the request rather than silently
continuing. The implementation uses append mode but does not make the file
tamper-proof, create the log directory, or verify its ACL; those are
deployment responsibilities. The CLI approval gate is in `m2_cli.py`, not
in the Gemini backend itself.

**Test coverage and gaps.** The mocked tests cover append count, case ID,
body hash, missing case context, and rejection of an in-workspace log
directory. They do not make HTTP requests or test retries, filesystem ACLs,
concurrent writers, rotation, or tamper resistance. Full request logging is
an intentional behavior change when enabled because it persists complete
request bodies.
