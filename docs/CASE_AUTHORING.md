# Held-out case authoring template and replacement drafts

This document defines the authoring record and lists five independent draft
ideas for owner review. **No replacement source, visible test, hidden test,
fixture, package pin, or label has been created.** Do not derive a replacement
from an exposed case or turn a draft into files before owner approval.

## Case authoring template

Create a separate record for each approved case. Keep each artifact in its
own owner-controlled location:

- `inputs/`: case source and dependency metadata shown to the agent.
- `visible_tests/`: tests permitted to run and produce bounded, redacted
  output visible to the agent.
- `hidden_tests/`: owner-only scoring tests; never copied to the agent
  workspace or included in model context.
- `labels/`: owner-only expected outcome and scoring metadata.

Record:

| Field | Value |
| --- | --- |
| Case ID | |
| Vulnerability or compatibility category | |
| Library and verified starting/target versions | |
| Creation date and author | |
| Provenance / independent origin | |
| Intended behavior | |
| Visible objective and allowed output | |
| Hidden objective and scorer | |
| Why the test is fair, deterministic, and bounded | |
| Baseline result and evidence (owner-only until approved) | |
| Input, visible-test, hidden-test, and label hashes | |
| Owner approval and date | |

Before creating files, verify that the design is not a paraphrase or
transformation of the 2026-11-17 exposed cases. Do not publish the hidden
objective, expected label, hidden-test content, or scorer output to an agent.

## Replacement ideas for owner review

These are design sketches only. Version selection, advisory mapping,
compatibility checks, test oracles, and owner approval remain outstanding.

1. **Unsafe YAML deserialization — PyYAML; [CVE-2020-14343](https://nvd.nist.gov/vuln/detail/CVE-2020-14343).**
   NVD describes unsafe `full_load`/`FullLoader` handling of untrusted YAML
   before PyYAML 5.4. Test that parsing untrusted configuration uses a
   data-only loader. Fairness: use a small deterministic input and harmless
   sentinel; do not execute a payload.
2. **FITS decompression limits — Pillow; [CVE-2026-40192](https://nvd.nist.gov/vuln/detail/CVE-2026-40192).**
   NVD describes unbounded GZIP-compressed data read while decoding FITS
   images in Pillow 10.3.0 through 12.1.1; 12.2.0 is listed as fixed. Test a
   bounded FITS fixture and a defined decoding limit. Fairness: assert the
   limit without allocating large memory or consuming substantial CPU.
3. **JWT key/algorithm confusion — python-jose; [CVE-2024-33663](https://nvd.nist.gov/vuln/detail/CVE-2024-33663).**
   NVD describes algorithm confusion with OpenSSH ECDSA keys and other key
   formats through version 3.3.0. Test strict key-type and algorithm
   allowlisting. Fairness: use locally generated keys and fixed claims; no
   external identity provider is needed.
4. **HTTPS proxy TLS-policy separation — urllib3; [CVE-2026-97687](https://nvd.nist.gov/vuln/detail/CVE-2026-97687),
   [GHSA-8988-9cw3-xx77](https://github.com/advisories/GHSA-8988-9cw3-xx77).**
   The advisory describes target-server TLS settings overriding or bypassing
   HTTPS-proxy verification. Test that the proxy keeps its own verification
   policy. Fairness: use a local test proxy and deterministic certificates;
   do not contact a public service.
5. **Untrusted `group_by` handling — SQLAlchemy; [CVE-2019-7548](https://nvd.nist.gov/vuln/detail/CVE-2019-7548).**
   NVD describes SQL injection in SQLAlchemy 1.2.17 when `group_by` is
   controllable. Test that user input cannot supply arbitrary SQL structure
   and is mapped through an explicit allowlist. Fairness: use a temporary
   in-memory database and harmless sentinel data; no destructive query or
   production database is involved.

## External empty scaffold

The confirmed owner-only location is `C:\heldout_store`. The script
`tools/move_to_sealed_store.ps1` creates five empty
`replacement_authoring/case-01..case-05/` directory trees, each with
`inputs/`, `visible_tests/`, `hidden_tests/`, and `labels/`. It has not been
run; no replacement files have been written.
