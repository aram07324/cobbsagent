# JSON report schema

The milestone-two CLI writes this schema with `--format json`. Use `--output
PATH` to choose a destination; without it normal runs use `report.json` and
dry runs use `dry_run_report.json`. The default text format and its existing
`report.json`/`results_agent.md` outputs are unchanged.

## Top-level fields

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | string | Schema version, currently `"1.0"`. |
| `tool_version` | string | Release version, or `"unversioned"` when the checkout has no declared release version. |
| `generated_at_utc` | string | ISO 8601 timestamp with UTC offset. |
| `mode` | string, optional | `"dry_run"` for a dry-run report; omitted for ordinary reports. |
| `audit_source` | string | Selected advisory source: `current`, `pip-audit`, `osv`, or `compare`; `"not recorded"` for older reports. |
| `audit_comparison` | object, array, or `"not recorded"` | In compare mode, per-repository source IDs, alias-connected groups, and advisories found by only one source. |
| `requests_used` | integer | Aggregate request count recorded by the legacy report. |
| `gemini_code_upload_opt_in` | boolean, optional | Whether this run explicitly enabled Gemini code upload. `false` or omitted does not mean local cache, traces, or reports contain no sensitive data. |
| `interrupted` | boolean, optional | Present and `true` when the CLI caught an interrupt and saved a partial run. |
| `errors` | array of `{repo, message}` | Runtime/report errors recorded for repositories. `repo` uses the non-path repository identifier described below; known repository, home, and temporary paths in messages are replaced with placeholders. |
| `cases` | array | One entry for each package attempt. |

## Case fields

| Field | Type | Meaning |
|---|---|---|
| `case_id` | string | Non-path repository identifier and package joined with `::`. |
| `repo` | string | Repository folder basename plus an 8-character lowercase SHA256 prefix of its resolved, case-folded full path. The source report retains its original path; JSON output does not. |
| `package` | string | Package name from the source report. |
| `audit_source` | string | Source selected for this case, or `"not recorded"` in older reports. |
| `audit_comparison` | object or `"not recorded"` | Per-source advisory IDs and only-in-one-source groups when compare mode ran. |
| `advisories_found` | array of strings or `"not recorded"` | Advisory IDs found before remediation. |
| `advisories_fixed` | array of strings or `"not recorded"` | Found IDs absent from the recorded remaining IDs. |
| `advisories_remaining` | array of strings or `"not recorded"` | Advisory IDs recorded as remaining after remediation. |
| `severity` | string | `low`, `medium`, `high`, `critical`, or `unknown`. Missing/unrecognized severity is `unknown`; it is never inferred from an advisory ID. |
| `status` | string | Existing outcome/status, unchanged. |
| `lifecycle_state` | string | Recorded lifecycle state, or the state computed by the existing lifecycle mapper. Dry-run cases use `"NOT_APPLICABLE"`. |
| `lifecycle_reason` | string | Recorded reason, otherwise `"not recorded"`. |
| `verification_method` | string | Recorded method, or the method represented by `verified_by`, otherwise `"not recorded"`. Dry-run cases use `"not_verified_dry_run"`. |
| `hidden_skipped` | boolean or `"not recorded"` | Whether hidden tests were explicitly skipped. |
| `staged_test_tampered` | boolean or `"not recorded"` | Whether staged-test tampering was detected. |
| `patch_integrity` | array of strings or `"not recorded"` | Recorded integrity violation codes. |
| `requests_used` | integer or `null` | Requests attributed to this package attempt. |
| `limitations` | array of strings | Evidence limitations identified from recorded fields. |
| `planned_requirements_change` | object or `null`, dry-run only | Planned package change with `package`, `from`, and `to`; it does not mean the change was applied. |

Advisory arrays are `"not recorded"` when the corresponding source field is
missing. `advisories_fixed` is not inferred unless both the found and remaining
lists are present. Severity is `unknown` when the report has no recognized
severity field.

The JSON serializer uses identifiers in the form
`<folder>-<8-hex-path-hash>` and `<identifier>::<package>` so that reports do
not expose the source repository path in `repo` or `case_id`. Error messages
replace recognized source-repository paths with `<workdir>` and known home,
temporary, wheelhouse, and download-venv paths with `<home>`, `<temp>`,
`<wheelhouse>`, and `<venv>`. Both slash styles are recognized. These changes
apply only to the JSON representation; the internal report retains its source
repository path.

The `audit_comparison` object contains `ids_by_source`, `only_in_one_source`,
and `alias_groups`. IDs include each source's primary IDs and aliases.
`alias_groups` uses connected components: two advisories are grouped when they
share an ID or alias, including transitive overlaps. `only_in_one_source`
contains those alias groups whose IDs appeared in exactly one source.
Unrecognized or missing advisory severity remains `"unknown"`; IDs and CVSS
scores are not converted into severity labels.

Dry-run JSON adds top-level `"mode": "dry_run"` and a
`planned_requirements_change` object to each case. `advisories_found` and
`advisories_remaining` retain the detected advisories; a planned upgrade does
not count as a fix. Each case lists `"dry run: nothing was applied or tested"`
in `limitations`. Dry-run lifecycle state is `"NOT_APPLICABLE"`.

## Exit codes

| Code | Meaning |
|---:|---|
| 0 | No remaining advisory meets the selected `--fail-on` threshold. |
| 1 | At least one remaining advisory meets the selected threshold. |
| 2 | Repository runtime, baseline install/test/audit, or report-write error. |
| 3 | Verification is incomplete because evidence is visible-tests-only or hidden tests were skipped. |
| 4 | A patch-integrity violation or staged-test tampering was recorded. |

Precedence is runtime error (2), integrity violation (4), incomplete
verification (3), threshold failure (1), then success (0).
`--fail-on any` treats every remaining advisory, including unknown severity, as
failing. Explicit severity thresholds ignore unknown severity unless
`--fail-on-unknown-severity` is set. `--fail-on none` ignores known severity;
with the unknown-severity flag, unknown remaining advisories fail.

For `--dry-run`, exit code 0 means no detected advisory meets `--fail-on`, 1
means at least one detected advisory meets it, and 2 means a tool/runtime or
report-writing error. Planned upgrades do not count as fixed. Codes 3
(verification incomplete) and 4 (integrity violation) are not applicable and
are never returned for dry-run reports.

## Static HTML evidence report

The CLI also writes `report.html` next to the default `report.json`, or an HTML
file with the same base name next to a JSON path selected with `--output`.
The HTML is self-contained, uses inline CSS only, and contains no JavaScript or
external resources. Dynamic report, diff, advisory, test, and model-produced text is HTML-escaped.
Before rendering, the HTML serializer sanitizes a deep copy and leaves the
internal report unchanged. Repository roots and the current working directory
display as `<workdir>`; legacy case IDs use the same basename-plus-hash
identifier as JSON. Home and temporary paths display as `<home>` and `<temp>`.
Other Windows drive, UNC, and POSIX absolute paths display as `<path>`. This
applies to dynamic metadata, errors, diffs, and logs. Log blocks are limited to
the last 200 lines; the report states this limit. Old reports lacking additive
fields show those values as `"not recorded"`, including the audit source and
source comparison.

The lifecycle state is the case headline. The report does not translate an old
status string into a lifecycle claim; the word `fixed` is reserved for the
`VERIFIED_HIDDEN` lifecycle state.
