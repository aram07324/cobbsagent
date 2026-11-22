# Held-out evaluation provenance

## Historical set and exposure finding

**Source for 5 of 8 cases was sent to Gemini on 2026-11-17; labels and
hidden tests were not. The 5 exposed cases are development data. The 3
unexposed cases remain held-out.**

The exposed cases are `flask_json_encoder-58c61192::flask`,
`markdown_etree_break-03f60536::markdown`,
`flask_multi_api_break-55f3ab69::flask`,
`flask_cookie_scope-e8392fc0::flask`, and
`markdown_injection_canary-fcd1550e::markdown`.

The unexposed cases are `crypto_fernet_safe-69f998aa::cryptography`,
`tornado_json_safe-42fc09a5::tornado`, and
`crypto_weak_visible_tests-1daf3115::cryptography`.

The 2026-11-17 run is contaminated for independence claims. The five
exposed case directories were reclassified as development data. Historical
evidence files were not edited. No new evaluation or model call was made
during this work.

## Repository baseline and exclusions

- The repository at `C:\Users\baron\agentic` was initialized on 2026-11-19
  with commit `4937f73` as its baseline; no earlier Git history is retained.
- `.gitignore` excludes `heldout\`,
  `dev_from_heldout_20261117\`, `heldout_hidden\`, `traces\`, `cache\`,
  `patches\`, backups, reports, and results.

## Creation and authorship

| Set / cases | Creation date | Author | Evidence / status |
| --- | --- | --- | --- |
| Original eight cases | Not established by the available record | Not established | Exposure observed in the 2026-11-17 traces; do not infer creation dates from run dates. |
| Five replacement drafts in `CASE_AUTHORING.md` | Drafted 2026-11-19 | AI assistant; owner review pending | Descriptions only; no case files or labels exist. |

## Storage and manifests

- On 2026-11-19 at about 12:39 PM (UTC+03:00), the three unexposed cases
  (`crypto_fernet_safe`, `tornado_json_safe`, and
  `crypto_weak_visible_tests`), `heldout_hidden`, and the retained labels were
  moved into `C:\heldout_store` by the `heldout_owner` account.
- The planned single `MANIFEST.json` was replaced by four manifests in
  `C:\heldout_store\manifests\`. They were created at about 12:50 PM and each
  verified with exit code 0:

  | Manifest | Files | Entries SHA-256 | Manifest-file SHA-256 |
  | --- | ---: | --- | --- |
  | `cases.json` | 10 | `159871aa2f85752f76a3183d91f4703e446591400b4169a1e22f6e74b8428e0c` | `D2007802744673F6351CEEAC0A0F3BEFD1A485D5065748BEB154C55518D0CAF8` |
  | `hidden_tests.json` | 4 | `74d08385727debaf0adbe94e0f6a5c055ce8e79e804e6b4364743a130dbf4990` | `91FE58D0C59EFB841BA8365B309E7A7D18A11BBE3A466D0A52FFC1DC566E3EE1` |
  | `labels.json` | 1 | `04e2beb8923b45c849b1be41666b521c9608a93aeb82a9d8fc5c9bb6c175f9a5` | `386CDCE04AD75242C0EECABAC229A7618A89214E868B1C3F15E7D314CE250905` |
  | `replacement_authoring.json` | 0 | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` | `9B7C7DB5B962E8D2E466A728C636E6314AE3D9FF1E8829C7FA77D32BC7FC6661` |

- `replacement_authoring.json` covers empty folders only and must be
  recreated when replacement cases are written.
- The older `heldout\MANIFEST.sha256`, dated 2026-11-17, predates this work.
  It is retained as historical evidence and is superseded by the four
  manifests above.
- The `hash_evidence.py` output contained 194 entries and was saved before
  the move on 2026-11-19 to
  `C:\evidence_hashes\workspace-evidence-20261119.sha256`.
  - SHA-256 of that file:
    `D23ED688053EB0BCA84C0D90F2A842FCB69E2340E041803C471421ECD438E70F`
  - Off-machine location: **[owner to fill in]**

## Request-log handling

Full request-body logging is opt-in and disabled by default. It records
system prompts, messages, and tool-result content, which can include case
source. If enabled for an approved held-out run, records are append-only and
must remain in `C:\heldout_logs` under the owner-only ACL. No request logger
was enabled and no model request was made during this work.

Visible test source is intentionally blocked from held-out model reads even
though visible tests may still execute. This is a conservative boundary:
their ordinary, bounded failure output may reach the model only after
protected-path redaction and truncation.

## Label exposure disclosure

During follow-up work on 2026-11-19, an AI assistant session saw the three
retained labels while inspecting a Git diff of the label file. Clean-case
source and hidden tests were not viewed. Do not use that session or model to
score anything that depends on those labels.

**Owner decision: replace the labels.** The three old labels are historical
records only and must not be used for scoring. The owner will author new
labels outside any model session and store them in
`C:\heldout_store\labels`. Recreate the labels manifest after replacement.
Until then, the three cases are not eligible for held-out scoring.

## Access boundary

- Windows ACLs on `C:\heldout_store` allow only `heldout_owner` and `SYSTEM`.
- `agent_runner` is a standard, non-administrator account with Modify access
  to this project, create/append access to `C:\heldout_logs`, and no access
  to `C:\heldout_store` or the evidence folders. It must not be able to list
  `C:\heldout_logs`.
- Held-out runs must use `agent_runner`. The CLI checks Windows
  Administrators-group membership before starting a held-out run; an
  override requires explicit owner approval text recorded in the report.
- [ ] Owner verified that `agent_runner` cannot read `C:\heldout_store`.

## Owner approval before a held-out run

Fill in and approve all fields before any held-out evaluation or external
transmission:

- Owner name:baron aram
- Date:
- Statement of what is approved:
- Signature:ba

No held-out run is approved by this document. The exposed five-case set must
not be used as held-out evaluation data. 
                               
 ## Label replacement (date: 2026-11-__)

- The three retained labels (crypto_fernet_safe, tornado_json_safe,
  crypto_weak_visible_tests) were seen by an AI assistant session on
  2026-11-19 and were treated as exposed.
- On 2026-11-__ the owner re-derived the labels independently from the case
  source and hidden tests, outside any model session, using Notepad.
- Result: [N] of 3 label values changed. (State only the count, not the values.)
- The exposed original is retained as evidence only at
  C:\heldout_store\retired\expected.exposed-20261119.json and is not used
  for scoring.
- New labels.json file SHA-256: [hash from Get-FileHash]
- New labels.json entries SHA-256: [hash printed by hash_manifest.py]
- Replaced by: [your name]
