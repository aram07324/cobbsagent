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

As `heldout_owner`, verify and hash the staged manifest:

```powershell
& C:\Program Files\Python313\python.exe -B C:\Users\baron\agentic\tools\hash_manifest.py verify `
  C:\case_staging\run_<date> `
  --manifest C:\case_staging\run_<date>.manifest.json
```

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
- [ ] New prepare_run_inputs.ps1 SHA256:
- [ ] Case, inputs, visible_tests, and requirements-root reparse check output:
- [ ] Every `WOULD REFUSE` line and my decision on each:
- [ ] Staging root ACL output:
- [ ] Cleanup procedure for a locked rehearsal run (who cleans up, how):
- [ ] Dry-run output:

No approval is implied by this checklist or by any prepared command.

## Agent run as agent_runner

Use the sandbox staging directory only. No live run may start until approval
is explicit and the owner has authorized it.

```powershell
Set-Location C:\Users\baron\agentic
$env:COBBSAGENT_BACKENDS = "<approved-backends>"
& C:\Program Files\Python313\python.exe -B -m cobbs.m2_cli `
  --heldout `
  --sandbox docker `
  --format json `
  --output C:\case_staging\run_<date>\agent-report.json `
  C:\case_staging\run_<date>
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

## Scoring sequence as heldout_owner

```powershell
& C:\Users\baron\agentic\tools\prepare_run_inputs.ps1 -DryRun
& C:\Users\baron\agentic\tools\prepare_run_inputs.ps1

& C:\Users\baron\agentic\tools\score_run.ps1 `
  -PatchedOutputFolder C:\case_staging\run_<date>\agent-output `
  -RunDate <date>
```

The Python mappings are:

- `pyyaml`, `python-jose`, `sqlalchemy`: Python 3.9
- `pillow`, `urllib3`: Python 3.13

Scoring is offline and per-case pass/fail only.

## Post-run

- Hash the agent JSON report:

```powershell
Get-FileHash -LiteralPath C:\case_staging\run_<date>\agent-report.json -Algorithm SHA256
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
