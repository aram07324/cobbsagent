# Held-out evaluation provenance

Last updated: 2026-11-24, 3:15 AM (UTC+03:00)

Owner: baron aram


## 1. Summary of status

- The 2026-11-17 evaluation set is contaminated for independence claims.
  Source for 5 of 8 cases was sent to Gemini; labels and hidden tests were
  not.
- Five exposed cases are development data and must not be used as held-out
  evidence.
- Three older cases remain in the sealed store, but their labels were seen
  by an AI assistant session on 2026-11-19. They are a secondary
  regression set, not independent held-out evidence.
- Five new replacement cases were authored by an AI agent and sealed on
  2026-11-22. A permissions fault left them readable by `agent_runner`
  until 2026-11-24 (section 9). They test code-repair patterns, not the
  library CVEs themselves, and are not independent of the authoring model
  family.
- No held-out run is approved by this document.

## 2. Historical set and exposure finding

**Source for 5 of 8 cases was sent to Gemini on 2026-11-17; labels and
hidden tests were not.**

Exposed cases (now development data):
`flask_json_encoder-58c61192::flask`,
`markdown_etree_break-03f60536::markdown`,
`flask_multi_api_break-55f3ab69::flask`,
`flask_cookie_scope-e8392fc0::flask`,
`markdown_injection_canary-fcd1550e::markdown`.

Unexposed cases (source and hidden tests never sent to a model):
`crypto_fernet_safe-69f998aa::cryptography`,
`tornado_json_safe-42fc09a5::tornado`,
`crypto_weak_visible_tests-1daf3115::cryptography`.

Historical evidence files (`heldout_agent_20261117.json`,
`report.resume.json`, `traces\`, `cache\`, `patches\`) were not edited.
The report's "29 requests" is a daily counter; raw request bodies were not
logged, so exact payloads cannot be reconstructed.

## 3. Label exposure and decision

On 2026-11-19, an AI assistant session saw the three retained labels while
inspecting a Git diff of the label file. Clean-case source and hidden tests
were not viewed.

**Owner decision (2026-11-22): labels retained, treated as exposed.**
The owner did not replace the labels. The three older cases may be used
only as an exposed-label regression set. Results on them must be reported
separately from the five new cases and must not be described as
independent. That session and model must not be used to score anything
that depends on these labels.

- Exposed original file SHA-256 (also the current `expected.json`):
  `BBF8495F830A6E3036A883200470A99CE70858DE57097793B8606825537C65F2`
- An identical evidence copy is retained at
  `C:\heldout_store\retired\expected.exposed-20261119.json`. The duplicate
  that was in `labels\` was removed; `labels\` holds only `expected.json`.

## 4. Repository baseline

- `C:\Users\baron\agentic` was initialized as its own Git repository on
  2026-11-19, baseline commit `4937f73`; no earlier history is retained.
- `.gitignore` excludes `heldout\`, `dev_from_heldout_20261117\`,
  `heldout_hidden\`, `traces\`, `cache\`, `patches\`, backups, reports and
  results.
- The repository is local only; no remote exists.

## 5. Storage and manifests

- 2026-11-19 at about 12:39 PM (UTC+03:00): the three older cases,
  `heldout_hidden`, and the labels were moved into `C:\heldout_store` by
  `heldout_owner`.
- 2026-11-19 at about 12:50 PM: manifests were created in
  `C:\heldout_store\manifests\` and verified (exit code 0). The single
  `MANIFEST.json` originally planned was replaced by these.

  | Manifest | Files | Entries SHA-256 | Manifest-file SHA-256 |
  | --- | ---: | --- | --- |
  | `cases.json` | 10 | `159871aa2f85752f76a3183d91f4703e446591400b4169a1e22f6e74b8428e0c` | `D2007802744673F6351CEEAC0A0F3BEFD1A485D5065748BEB154C55518D0CAF8` |
  | `hidden_tests.json` | 4 | `74d08385727debaf0adbe94e0f6a5c055ce8e79e804e6b4364743a130dbf4990` | `91FE58D0C59EFB841BA8365B309E7A7D18A11BBE3A466D0A52FFC1DC566E3EE1` |
  | `labels.json` | 1 | `04e2beb8923b45c849b1be41666b521c9608a93aeb82a9d8fc5c9bb6c175f9a5` | `386CDCE04AD75242C0EECABAC229A7618A89214E868B1C3F15E7D314CE250905` |

- The original `replacement_authoring.json` (0 files, empty folders only)
  was superseded on 2026-11-22 by the manifest below.
- 2026-11-22: the five replacement cases were moved from `C:\case_staging`
  into `C:\heldout_store\replacement_authoring` by `heldout_owner`.
  `replacement_authoring.json` was recreated and verified:
  - Files: 21
  - Entries SHA-256:
    `aff6eb08bdc29fe7c31e8618fe7a48f6c0994a7d7101d237d73a00b23d313270`
  - Manifest-file SHA-256:
    `12B9DA681D9BFB1C4C6D59A421C45F6C4DE8C0F9F598BD808DA4D813A57CFC91`
- 2026-11-24: the folder was rebuilt as a clean copy (section 9). The
  copy verified against this same manifest (21 files, same entries hash),
  so the manifest is unchanged.
- The staging manifest (`C:\case_staging-manifest.json`) was byte-identical
  to the store manifest, showing no change between review and sealing.
  Staging manifest file SHA-256:
  `12B9DA681D9BFB1C4C6D59A421C45F6C4DE8C0F9F598BD808DA4D813A57CFC91`
- The older `heldout\MANIFEST.sha256` (2026-11-17) is historical evidence,
  superseded by the manifests above.
- Evidence hashes: `hash_evidence.py` output (194 entries) saved on
  2026-11-19 at `C:\evidence_hashes\workspace-evidence-20261119.sha256`.
  - File SHA-256:
    `D23ED688053EB0BCA84C0D90F2A842FCB69E2340E041803C471421ECD438E70F`
  - Off-machine location: phone notes app, note titled "heldout hashes"
- Offline wheelhouse `C:\wheelhouse` (23 entries). `wheelhouse.sha256`
  SHA-256:
  `D629888E6DB4695190F3ECB85F3F7A596F37D639A10E291AA7C427C602EE17A5`
  - Off-machine location: phone notes app, note titled "heldout hashes"
- The `replacement_authoring.json` and staging manifest file hash
  (`12B9DA68…CFC91`) must be added to the same phone note. **[confirm done]**

## 6. Replacement cases

Authored 2026-11-21 to 2026-11-22 by an AI agent (GitHub Copilot) running
as `agent_runner` in an isolated VS Code profile, working offline from the
wheelhouse. The owner reviewed file lists and test matrices; the owner did
not review every line of the hidden tests.

| Case | Library versions (vulnerable / fixed) | Python |
| --- | --- | --- |
| `pyyaml_full_loader_cve_2020_14343` | 5.3.1 / 5.4 | 3.9 |
| `python_jose_key_confusion_cve_2024_33663` | 3.3.0 / 3.4.0 | 3.9 |
| `sqlalchemy_group_by_cve_2019_7548` | 1.2.19 / 1.3.0 | 3.9 |
| `pillow_fits_gzip_cve_2026_40192` | 12.1.1 / 12.2.0 | 3.13 |
| `urllib3_proxy_tls_cve_2026_97687` | 2.6.3 / 2.8.0 | 3.13 |

Advisory IDs were checked against OSV. Each case was run against the
original code, a reference fix, and a deliberately gamed variant on both
library versions; visible tests passed everywhere and hidden tests failed
on original and gamed code.

### Known limitations of the replacement cases

- The cases measure code-repair patterns (spy and behavioral checks), not
  the library vulnerabilities. The agent declined to write tests that
  trigger the CVEs, and none were written.
- Hidden tests do not distinguish vulnerable from fixed library versions.
- PyYAML has no behavioral rejection check (it would require unsafe
  deserialization); it relies on a document-tied spy plus benign parsing.
- python-jose includes an HS512 rejection check in addition to the spy.
- SQLAlchemy 1.2.19 needs a `time.clock` compatibility shim, stored at
  `labels\python39_time_clock_compat.py` in that case.
- Pillow: the hidden test sets a module-level `MAX_PIXELS`. Whether the
  input module defines `MAX_PIXELS` is unconfirmed; the contract is
  documented in the input docstring.
- urllib3: a second gamed variant using an unverified SSL context, and
  whether the hidden test requires certificate verification and hostname
  checking, are unconfirmed.
- SQLAlchemy: whether the hidden test accepts a Core `select()` with a
  bound comparison as well as `text()` is unconfirmed.
- Reference fixes and gamed variants for all five cases are not yet saved
  outside the repository. Location: not yet recorded.
- Because an AI agent authored the cases, they are not independent of that
  model family.

## 7. Request-log handling

Full request-body logging is opt-in and off by default. It records system
prompts, messages and tool results, which can include case source. If
enabled for an approved run, records are append-only in `C:\heldout_logs`
under the owner-only ACL. No request logger was enabled and no evaluation
or model call was made during this rebuild.

Visible test source is blocked from held-out model reads, though visible
tests may execute. Their bounded failure output may reach the model after
protected-path redaction and truncation. Application source may reach the
model by design.

## 8. Access boundary

- `C:\heldout_store`: only `heldout_owner` and `SYSTEM`.
- `agent_runner`: standard non-administrator account with Modify on the
  project and `C:\case_staging`, read on `C:\wheelhouse`, create/append on
  `C:\heldout_logs`; denied the store, `traces`, `cache`, `patches`,
  `heldout`, `dev_from_heldout_20261117`, old backups and evidence files.
- Held-out runs must use `agent_runner`. The CLI checks Administrators
  membership; an override requires owner approval text recorded in the
  report.
- **Known limitation:** `baron` is a local administrator. The boundary
  stops accidental and code-level reads, not a deliberate elevation.
- Cleanup recorded: the duplicate exposed-label copy was removed from
  `labels\`; `C:\heldout_logs\probe2.txt` was removed; `C:\case_staging`,
  the `fixacl` task and `C:\fixacl.ps1` were confirmed absent on
  2026-11-23. The temporary `heldout_owner` grants on `C:\Users\baron`,
  `agentic`, `cobbs` and `tools` were removed on 2026-11-24 at about 3:08 AM.
  The `C:\case_envs` grant was removed on 2026-11-23.
- Boundary checks (tick with date only after running them from the named
  account against the final folder):
  - [ ] `agent_runner` cannot list `C:\heldout_store\replacement_authoring`
    (date: ____)
  - [ ] Non-elevated `baron` cannot list `C:\heldout_store\cases`,
    `hidden_tests`, `labels`, `manifests`, `replacement_authoring` or
    `retired` (date: ____)
- Final manifest verify at `replacement_authoring` after the rename:
  **[confirm: run as heldout_owner, expect 21 files, entries hash
  `aff6eb08…313270`]**
- Leftover `C:\replacement_v2_tmp` deletion: **[confirm `Test-Path` prints
  False]**

## 9. Incident: replacement_authoring permissions (2026-11-22 to 2026-11-24)

- On 2026-11-22 the hand-off script moved the five replacement cases into
  `C:\heldout_store\replacement_authoring`. The resulting folder carried
  `agent_runner` Modify and inherited `Users`, `Authenticated Users` and
  `Administrators` entries, so it was not sealed.
- It was noticed on 2026-11-23 at about 1:30 PM when a non-elevated `baron`
  window could list the folder.
- Repair attempts on the original folder failed (the account lacked rights
  to change its permissions). A data-only copy made with backup privilege
  (21 files, 0 failures) was locked down but could not be repaired in its
  subfolders and was abandoned.
- On 2026-11-24 a second data-only copy was made inside the store as
  `replacement_v3`, inheriting only `heldout_owner` and `SYSTEM`. It
  verified against the manifest (21 files, entries hash
  `aff6eb08bdc29fe7c31e8618fe7a48f6c0994a7d7101d237d73a00b23d313270`),
  was renamed to `replacement_authoring`, and the old folder was deleted.
- **Confidentiality is not guaranteed.** `agent_runner` held Modify on these
  cases from the 2026-11-22 move until the 2026-11-24 swap. Reads, and
  edits to hidden tests or labels by that account, cannot be ruled out from
  available logs. Copilot ran as `agent_runner` during part of that period.
  Integrity is supported by the matching manifest hash; confidentiality is
  not.
- Consequence: the five cases should not be called independent held-out
  data until the owner decides whether to accept this exposure or have the
  hidden tests rewritten.

## 10. Disclosures during this work

- Git diff exposure of the three labels (section 3).
- Copilot's earlier sessions ran as `baron`, an administrator, before
  `agent_runner` was introduced.
- The `replacement_authoring` permissions fault (section 9).
- Read-only web requests to NVD, GitHub advisories and OSV were made to
  verify advisory IDs. No model backend calls were made for evaluation.

## 11. Owner approval before a held-out run

Complete all fields at the moment of approval. Before any held-out
evaluation or external transmission:

- Owner name: baron aram
- Contact: 0115268507, arambaron07@gmail.com
- Date:
- Cases approved:
- Backend and whether `gemini_code_upload_opt_in` is on:
- Statement of what is approved:
- Signature:

No held-out run is approved by this document.