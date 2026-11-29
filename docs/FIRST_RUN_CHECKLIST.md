# First Held-Out Run Checklist

This is a preparation checklist. It does not approve or start an evaluation.

## Pre-flight

Run boundary checks from a **non-elevated baron window**:

- Confirm access to `C:\Users\baron\agentic` is available.
- Confirm `C:\heldout_store`, `C:\heldout_logs`, and prohibited workspace
  directories are denied.
- Review only approved source/checklist files; do not open hidden tests,
  labels, manifests, store paths, or previous reports.
- Remove or revoke every temporary grant before owner or agent work.
- Do not set `gemini_code_upload_opt_in` to `true`.

Run boundary checks as `agent_runner`:

```powershell
& C:\Users\baron\agentic\tools\check_agent_boundary.ps1
```

As `heldout_owner`, verify the staged manifest using the PowerShell procedure
in step 21 of [ROLLOUT_RUNBOOK.md](./ROLLOUT_RUNBOOK.md). Do not use
`hash_manifest.py` for this manifest.

Confirm:

- Only `inputs`, `visible_tests`, and optional `requirements.txt` are present.
- Hidden tests, labels, manifests under case inputs, README files under
  `labels`, and store paths are absent.
- Destination ACL lists only `heldout_owner`, `SYSTEM`, and `agent_runner`
  with read-only rights and inheritance disabled.
- All temporary grants used for preparation have been removed.

## Approval

Leave these fields blank until the owner fills them immediately before
approval:

- [ ] Owner name:
- [ ] Contact:
- [ ] Date:
- [ ] Cases approved:
- [ ] Backend and whether `gemini_code_upload_opt_in` is on:
- [ ] Statement of what is approved:
- [ ] Signature:
- [ ] Reviewed commit ID:
- [ ] prepare_run_inputs.ps1 repository SHA256 (legacy; never run):
- [ ] Original unhardened prepare script SHA256 (never run): 1D4381467C066BDB93F25F0196D9D677A6BFC38436BE46F8B8499AF118A3E58C
- [ ] prepare_run_inputs_v4.ps1 repository SHA256 (operator verify against copy):
- [ ] prepare_run_inputs_v4.ps1 C:\heldout_tools copy SHA256: 3392D108373E75C092CA6DEE26C8BEFA82FF08A5D7E58265E67C14BF22EEFE86
- [ ] Show-RunAcls.ps1 source SHA256: BC41F50113432CFD78BDC5A70779129C3E4B58AF7A4A79D59A8B31D8874B57A5
- [ ] Show-RunAcls.ps1 copy SHA256:
- [ ] New-SyntheticStores.ps1 repository SHA256: C5FCA36AA677EE6B4B65F9B4444A877FAFBF4051D8C24F5441434251F90558DE
- [ ] score_run.ps1 repository SHA256: DCE08ED0077BA3A2EAE586BA70F73F04E01B7BF56596781EE62EC5FE66F4B6C5
- [ ] score_run.ps1 C:\heldout_tools copy SHA256:
- [ ] score_run_v2.ps1 repository SHA256 (operator fills after final review):
- [ ] score_run_v2.ps1 C:\heldout_tools copy SHA256 (operator fills after copy):
- [ ] check_agent_boundary.ps1 repository SHA256:
- [ ] cobbs\m2_cli.py repository SHA256:
- [ ] cobbs\m2_pipeline.py repository SHA256:
- [ ] fixacl scheduled-task findings (including whether it can reset ACLs):
- [ ] C:\heldout_store ACL output (confirm no agent_runner, Users, or Authenticated Users):
- [ ] C:\case_staging ACL output after the fix:
- [ ] Case, inputs, visible_tests, and requirements-root reparse check output:
- [ ] Every `WOULD REFUSE` line and my decision on each:
- [ ] Rehearsal C:\rehearsal\staging ACL output:
- [ ] Cleanup procedure for a locked rehearsal run (who cleans up, how):
- [ ] Dry-run output:
- [ ] Rehearsal dry-run store_ok output:
- [ ] Rehearsal dry-run store_bad output:
- [ ] Rehearsal real-run store_bad refusal output:
- [ ] Rehearsal real-run store_ok ACL verification output:
- [ ] Rehearsal Show-RunAcls -Assert output:
- [ ] Rehearsal agent_runner view results:
- [ ] Rehearsal cleanup done:
- [ ] Patched-output directory case names and export evidence:
- [ ] Manifest verification output (entries, files, mismatches):
- [ ] Production boundary-check output:
- [ ] Docker access answer (context, endpoint, route, and why it grants no host-level administrator rights):
- [ ] Scorer dry-run output and every printed path reviewed:
- [ ] Scoring output:
- [ ] Results ACL output (confirm agent_runner cannot reach results):
- [ ] One-real-run-per-day policy acknowledged:
- [ ] Production CasesRoot confirmed as C:\heldout_store\replacement_authoring:

No approval is implied by this checklist or by any prepared command.

## Docker, network, and command findings

- [ ] Docker pre-check output and effective image (`python:3.12-slim`):
- [ ] Docker command and mount review (project copy, wheelhouse, package volume):
- [ ] Confirmed Docker install/test containers use `--network=none`:
- [ ] Host wheel-download network decision:
- [ ] Dependency-audit network decision (pip-audit installation and query):
- [ ] Ollama network decision (`localhost:11434`):
- [ ] Gemini network/upload decision (if ever selected):
- [ ] Hidden-test process network-egress review and operator decision:
- [ ] Exact held-out CLI command and input path reviewed:
- [ ] Confirmed `agent_runner` staging-root RX and `run_prep` Modify scope:
- [ ] Operator decision and reviewer for each network/mount/access finding:

## Failures and findings

- The v2 real run failed at line 325 (`entries = @($entries)`) with
  `ArgumentException`, leaving a locked incomplete run. Recorded v2 SHA256:
  `7BF95A21B12FB835BEBB6D13ABA95470744D8F7F1065D5EAE10C3ECF4C8E21E0`.
- Manual cleanup used `takeown` on the locked run folder. This is recorded as
  historical cleanup only; do not repeat it as the routine cleanup procedure.
- The v3 rehearsal failed with `PrivilegeNotHeldException` from a duplicate
  `Set-ReadOnlyAcl` call. The v4 copy removed the duplicate. Recorded v3 SHA256:
  `856B026FABADD371263F51C934506120FC64D259AF1EC831E693323F656082F8`.
- The rehearsal root initially inherited `Users` and `Authenticated Users`;
  it was re-locked. Record the final ACL evidence above before approval.

## Agent run as agent_runner

Use the sandbox staging directory only. No live run may start until approval
is explicit and the owner has authorized it.

```powershell
Set-Location C:\Users\baron\agentic
$runDate = Get-Date -Format 'yyyyMMdd'
$patchedOutput = "C:\case_staging\run_prep\patched_$runDate"
$reportPath = "C:\case_staging\run_prep\agent-report_$runDate.json"
$htmlReportPath = [System.IO.Path]::ChangeExtension($reportPath, '.html')
if ((Test-Path -LiteralPath $reportPath) -or
    (Test-Path -LiteralPath $htmlReportPath)) {
    throw 'Same-day agent report already exists; do not overwrite or rerun.'
}
& C:\Program Files\Python313\python.exe -B -m cobbs.m2_cli `
  --heldout `
  --sandbox docker `
  --docker-image python:3.12-slim `
  --backends ollama:qwen2.5-coder:7b `
  --audit-source current `
  --format json `
  --output $reportPath `
  --patched-output-dir $patchedOutput `
  C:\case_staging\run_$runDate
```

The exact held-out CLI syntax for a dry-run is:

```powershell
& C:\Program Files\Python313\python.exe -B -m cobbs.m2_cli `
  --heldout --dry-run --format json --output C:\case_staging\run_<date>\dry-run.json `
  C:\case_staging\run_<date>
```

Do not add `--allow-code-upload` or set
`gemini_code_upload_opt_in=true` unless the explicit approval field authorizes
it. A dry-run exists, is non-agent, and does not apply patches or call a model.
It may still perform an audit lookup depending on `--audit-source`.

The production `m2_cli --output` command writes JSON/HTML reports. The separate
`--patched-output-dir` option exports one completed case tree per repository
under a new `C:\case_staging\run_prep\patched_<date>` folder. Do not treat the
report or `run_prep` itself as scoring input. Record the output case names
above and verify them before scoring.

## Scoring sequence as heldout_owner

Follow the production sequence in [ROLLOUT_RUNBOOK.md](./ROLLOUT_RUNBOOK.md).
Do not invoke the repository copy of `score_run.ps1`; step 24 requires the
scorer dry run, step 25 records the hidden-test network decision, and step 26
uses the reviewed, hash-verified `score_run_v2.ps1` copy under
`C:\heldout_tools`, a verified per-case patch export, matching source hashes
for `m2_cli.py` and `m2_pipeline.py`, and explicit approval.

The Python mappings are:

- `pyyaml`, `python-jose`, `sqlalchemy`: Python 3.9
- `pillow`, `urllib3`: Python 3.13

Scoring results remain per-case strings; a test-execution exception is recorded
as `fail (type: message)` without a stack trace or hidden-test output.
`PIP_NO_INDEX` disables package-index access during pytest but does not sandbox
arbitrary test code or block all network egress; review and record the network
policy before scoring.

## Post-run

- Hash the agent JSON report:

```powershell
$runDate = '<date>'
Get-FileHash -LiteralPath "C:\case_staging\run_prep\agent-report_$runDate.json" -Algorithm SHA256
```

- Hash the sealed results file and use the sidecar:

```powershell
Get-FileHash -LiteralPath C:\heldout_store\results\run_<date>.json -Algorithm SHA256
Get-Content -LiteralPath C:\heldout_store\results\run_<date>.json.sha256
```

- Save both hashes off-machine in the approval record.
- Record the run only in `docs\PROVENANCE.md` after explicit approval.
- Remove temporary staging and scratch access as directed by the owner.
- Any case edited after seeing its results becomes development data and must
  not remain in the held-out set.
