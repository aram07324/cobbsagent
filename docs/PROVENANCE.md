# Held-out evaluation provenance

Last updated: 2026-11-22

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
  2026-11-22. They test code-repair patterns, not the library CVEs
  themselves, and are not independent of the authoring model family.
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
- Evidence copy retained at `C:\heldout_store\retired\`.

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
- 2026-11-19 at about 12:50 PM: four manifests were created in
  `C:\heldout_store\manifests\` and verified (exit code 0). The single
  `MANIFEST.json` originally planned was replaced by these four.

  | Manifest | Files | Entries SHA-256 | Manifest-file SHA-256 |
  | --- | ---: | --- | --- |
  | `cases.json` | 10 | `159871aa2f85752f76a3183d91f4703e446591400b4169a1e22f6e74b8428e0c` | `D2007802744673F6351CEEAC0A0F3BEFD1A485D5065748BEB154C55518D0CAF8` |
  | `hidden_tests.json` | 4 | `74d08385727debaf0adbe94e0f6a5c055ce8e79e804e6b4364743a130dbf4990` | `91FE58D0C59EFB841BA8365B309E7A7D18A11BBE3A466D0A52FFC1DC566E3EE1` |
  | `labels.json` | 1 | `04e2beb8923b45c849b1be41666b521c9608a93aeb82a9d8fc5c9bb6c175f9a5` | `386CDCE04AD75242C0EECABAC229A7618A89214E868B1C3F15E7D314CE250905` |
  | `replacement_authoring.json` (superseded, empty folders only) | 0 | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` | `9B7C7DB5B962E8D2E466A728C636E6314AE3D9FF1E8829C7FA77D32BC7FC6661` |

- 2026-11-22: the five replacement cases were moved from `C:\case_staging`
  into `C:\heldout_store\replacement_authoring` by `heldout_owner`.
  `replacement_authoring.json` was recreated and verified:
  - Files: 21
  - Entries SHA-256:
    `aff6eb08bdc29fe7c31e8618fe7a48f6c0994a7d7101d237d73a00b23d313270`
  - Manifest-file SHA-256: owner-only store access was not available to this
    session, so the file's hash remains **[fill in by heldout_owner]**.
- The staging manifest (`C:\case_staging-manifest.json`) matched the store
  manifest's entries hash, showing no change between review and sealing.
  Staging manifest file SHA-256:
  `12B9DA681D9BFB1C4C6D59A421C45F6C4DE8C0F9F598BD808DA4D813A57CFC91`
- The older `heldout\MANIFEST.sha256` (2026-11-17) is historical evidence,
  superseded by the manifests above.
- Evidence hashes: `hash_evidence.py` output (194 entries) saved on
  2026-11-19 at `C:\evidence_hashes\workspace-evidence-20261119.sha256`.
  - File SHA-256:
    `D23ED688053EB0BCA84C0D90F2A842FCB69E2340E041803C471421ECD438E70F`
  - Off-machine location: **[Saved in phone notes app, note titled "heldout hashes"]**
- Offline wheelhouse `C:\wheelhouse` (23 entries). `wheelhouse.sha256`
  SHA-256:
  `D629888E6DB4695190F3ECB85F3F7A596F37D639A10E291AA7C427C602EE17A5`
  Off-machine location: **[Saved in phone notes app, note titled "heldout hashes"]**

## 6. Replacement cases

Authored 2026-11-21 to 2026-11-22 by an AI agent (GitHub Copilot) running
as `agent_runner` in an isolated VS Code profile, working offline from the
wheelhouse. Owner reviewed file lists and test matrices; the owner did not
review every line of hidden tests.

| Case | Library versions (vulnerable / fixed) | Python |
| --- | --- | --- |
| `pyyaml_full_loader_cve_2020_14343` | 5.3.1 / 5.4 | 3.9 |
| `python_jose_key_confusion_cve_2024_33663` | 3.3.0 / 3.4.0 | 3.9 |
| `sqlalchemy_group_by_cve_2019_7548` | 1.2.19 / 1.3.0 | 3.9 |
| `pillow_fits_gzip_cve_2026_40192` | 12.1.1 / 12.2.0 | 3.13 |
| `urllib3_proxy_tls_cve_2026_97687` | 2.6.3 / 2.8.0 | 3.13 |

Advisory IDs were checked against OSV. Original-code visible tests passed
with both vulnerable and fixed wheels in bounded local probes. The available
records do not establish a complete original/reference/gamed and
vulnerable/fixed result matrix, and no held-out model evaluation was run.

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
  The shim aliases `time.clock` to `time.perf_counter` and was verified
  with SQLAlchemy 1.2.19 on the supplied Python 3.9 environment.
- Pillow's actual input module defines module-level `MAX_PIXELS =
  100_000_000`. A direct bounded probe changed it to `1`, but
  `get_image_size()` ignored the setting and returned `(3, 2)`; therefore
  the current input module does not honor the configurable limit. A
  reference-style pre-decode pixel check rejected that tiny 3x2 image
  without allocating a large image.
- urllib3 was tested locally without a network or proxy. An unverified
  gamed context produced `verify_mode=0` and `check_hostname=False`.
  A verifying context was also constructed and produced `CERT_REQUIRED`
  and hostname checking enabled. Whether the protected hidden test
  requires both properties remains unconfirmed because the hidden test
  source was not inspected.
- SQLAlchemy direct probes passed for both a `text()` named parameter and
  a Core `select()` bound comparison under 1.2.19. Whether the protected
  hidden test accepts both forms remains unconfirmed because that test
  source was not inspected; the case label documents both as accepted
  alternative fixes.
- Visible-test files passed with the original code for both vulnerable and
  fixed wheels. Reference and gamed implementation copies were not found
  in the repository or `replacement_authoring`; no original/reference/gamed
  matrix was available to this session.
- External storage of reference and gamed examples remains
  **[owner to fill in]**.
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
- The current-session final check was unable to run as `agent_runner`;
  `tools\check_agent_boundary.ps1` exited as `FAIL: current account is
  agent_runner` when started by `baron`. Direct `Get-Acl` access to
  `C:\heldout_store` was denied. The owner/account-level and all-store-folder
  checks remain **unverified** and require execution by `heldout_owner` or
  `agent_runner` as applicable; no privilege elevation was attempted.

## 9. Disclosures during this work

- Git diff exposure of the three labels (section 3).
- Copilot's earlier sessions ran as `baron`, an administrator, before
  `agent_runner` was introduced.
- Read-only web requests to NVD, GitHub advisories and OSV were made to
  verify advisory IDs. No model backend calls were made for evaluation.

## 10. Owner approval before a held-out run

Complete all fields at the moment of approval. Before any held-out
evaluation or external transmission:

- Owner name:
- Date:
- Cases approved:
- Backend and whether `gemini_code_upload_opt_in` is on:
- Statement of what is approved:
- Signature:

No held-out run is approved by this document.