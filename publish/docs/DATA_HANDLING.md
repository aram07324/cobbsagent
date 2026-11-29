# Data handling and retention

This document describes local persistence and data transfer implemented by the
current code. It does not define an organization-wide retention period or
guarantee that artifacts are free of secrets.

## Data sent to a model provider

An uncached Gemini request is blocked unless `--allow-code-upload` is supplied.
With that opt-in, the repair prompt can include a bounded snapshot of eligible
Python source files, failing-test output, and later tool results. The source
snapshot excludes test files and `conftest.py`; tool calls can subsequently
read additional files from the sandbox. The same opt-in applies to every
selected repository in the command. Do not opt in unless the repository owner
has approved this transfer. The Ollama backend sends requests to
`http://localhost:11434/api/chat`.

For `--heldout` runs, Gemini upload additionally requires explicit
`--heldout-upload-approval` text, which is recorded in the report and resume
checkpoint. Held-out scoring labels and hidden tests are not loaded into the
agent run. Model file reads are restricted to eligible source; visible test
files are blocked from reads, although visible tests may execute and produce
bounded output with protected-path redaction.

The response cache does not store the raw system prompt or messages in its key:
the key is their SHA-256 digest together with provider, model, and run index.
The response itself is stored as text and may contain source or other
confidential material.

## Local artifacts

All paths below are relative to the process working directory unless stated
otherwise.

| Artifact | Stored data and behavior | Expiration |
| --- | --- | --- |
| `cache/responses.jsonl` | Append-only rows containing a request-key digest, provider response text, and token-usage counts. Responses may contain source. `--no-cache` disables cache reads and writes; `--cache-only` still reads this file and still performs dependency setup and tests. | No TTL or automatic deletion. |
| `traces/<UTC timestamp>.jsonl` | Timestamped agent events. Tool-call arguments/results are excerpted, but agent write-attempt and successful-write events include the full proposed file content. Parse-action events include a response excerpt. These may contain source, test output, paths, or secrets. | No rotation or automatic deletion. |
| `report.json` | In text mode, the legacy report is serialized directly and can contain repository paths, test output, diffs, and other raw attempt data. In JSON mode, the versioned report is a reduced schema with best-effort path redaction; it is not a general secret scrubber. Replacing an existing report creates a `.bak` file. | No automatic deletion; backups remain. |
| `report.resume.json` | Raw per-repository checkpoint data used by `--resume`; it can contain paths, logs, diffs, and report data. It is written atomically. | No automatic deletion. |
| `report.html` | Self-contained HTML rendered from report data. It escapes HTML and applies best-effort path redaction, but can include diffs and bounded visible/hidden-test logs. It does not generally redact secrets. Replacements create `.bak` files. | No automatic deletion; backups remain. |
| `results_agent.md` | Aggregate outcomes, repository basenames, package/model labels, request/token counts, and stop reasons. Replacing it renames the previous file to a `.bak` name. | No automatic deletion; backups remain. |
| `patches/*.diff` | Unified text diffs for agent edits and dependency bumps; these can contain source code. Replacements preserve earlier diffs under `.bak` names. | No automatic deletion. |
| `usage_today.json` | The Pacific date and Gemini HTTP-attempt count; it does not store prompts or credentials. On a new day, the stored date/count is refreshed when the counter is used. | The file remains until removed; only the count is reset on a new day. |
| `dashboard.html` | A static summary built from selected report fields and selected trace fields. The dashboard redacts a limited set of common credential patterns and omits raw source, tool contents, and test logs. This is not a general secret scanner. | No automatic deletion. |
| `C:\heldout_logs\<case_id>.jsonl` | Optional append-only full Gemini request bodies, including system prompt, messages, and tool results, plus case ID, timestamp, and body SHA-256. Enabled only by `--log-model-requests` on a held-out Gemini run. The file can contain complete case source and must be protected by the external owner-only ACL; the application does not configure or verify that ACL. | No automatic deletion. |

The process also creates temporary environments and repository copies under
the OS temporary directory. Sandbox copies include repository source and an
environment with installed dependencies. Hidden-test staging uses a temporary
copy of the hidden test. Docker mode creates a host download venv and wheelhouse
under a `cobbs-test-<run-id>-*` directory, named containers, and a package
volume configured as tmpfs. The case is mounted read-only and the test
container's working tree is a tmpfs. Normal completion and handled
interruptions remove these resources in `finally` blocks. Forced process or
host termination can bypass cleanup and leave temporary files or Docker
resources behind.

## Sample scan

A throwaway sample was generated with a synthetic secret marker and a synthetic
Windows profile path, then scanned without changing the saved project reports.
The secret marker was present in the cache, trace, raw report, resume
checkpoint, versioned JSON report, and HTML report. The synthetic user-root
marker remained in the cache, trace, raw report, checkpoint, and versioned JSON
report. The HTML report replaced the profile root with `<home>` but retained
the path suffix. This confirms that these artifacts must be treated as
sensitive; the path redaction is partial and does not remove arbitrary secret
values.

## Retention and deletion

The code does not set filesystem ACLs, define an automatic retention period, or
provide a general artifact-erasure command. Operators must apply access
controls and retention policy outside the application. After stopping the
process, inventory and remove the applicable output files and their `.bak`
files, plus `cache/`, `traces/`, `patches/`, `usage_today.json`, and
`dashboard.html`. Also inspect the OS temporary directory for stale
`cobbsagent_*`, `cobbsagent_audit_tools_*`, and `cobbs-test-*` paths. Inspect
Docker resources by their exact run name before removing any stale
`cobbs-test-*` containers or volumes; do not use a global prune command.
