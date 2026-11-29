# Held-Out Rehearsal and Rollout Runbook

This runbook describes future operator actions. Do not start production until
the checklist is complete and the owner has explicitly approved it. Use only
the stated accounts and normal windows except where a one-off elevated window
is specified.

Never run `C:\heldout_tools\prepare_run_inputs.ps1`; it is the unhardened
original. Use only the reviewed `prepare_run_inputs_v4.ps1` copy after approval.

1. **[baron, normal window]** Freeze the reviewed scripts and documentation in
   one commit.

   **Command**
   ```powershell
   Set-Location C:\Users\baron\agentic
   git status --short
   git add -- tools\prepare_run_inputs_v4.ps1 tools\rehearsal\New-SyntheticStores.ps1 tools\rehearsal\Show-RunAcls.ps1 tools\score_run_v2.ps1 tools\check_agent_boundary.ps1 cobbs\m2_cli.py cobbs\m2_pipeline.py tests_agent\test_production_readiness.py docs\FIRST_RUN_CHECKLIST.md docs\ROLLOUT_RUNBOOK.md
   git commit -m "Prepare held-out rehearsal rollout"
   ```

   **Expected:** The reviewed file list is committed and a commit ID is shown.
   **STOP:** Stop if the listed files are not fully reviewed or unrelated changes
   would be included.

2. **[baron, normal window]** Hash the eight reviewed files, then copy the
   approved production copies without overwriting existing files.

   **Command**
   ```powershell
   $repo = 'C:\Users\baron\agentic'
   $sourceFiles = [ordered]@{
       'prepare_run_inputs_v4.ps1' = "$repo\tools\prepare_run_inputs_v4.ps1"
       'Show-RunAcls.ps1' = "$repo\tools\rehearsal\Show-RunAcls.ps1"
       'New-SyntheticStores.ps1' = "$repo\tools\rehearsal\New-SyntheticStores.ps1"
       'score_run.ps1' = "$repo\tools\score_run.ps1"
       'score_run_v2.ps1' = "$repo\tools\score_run_v2.ps1"
       'check_agent_boundary.ps1' = "$repo\tools\check_agent_boundary.ps1"
       'm2_cli.py' = "$repo\cobbs\m2_cli.py"
       'm2_pipeline.py' = "$repo\cobbs\m2_pipeline.py"
   }
   $sourceHashes = @{}
   foreach ($name in $sourceFiles.Keys) {
       $hash = (Get-FileHash -LiteralPath $sourceFiles[$name] -Algorithm SHA256).Hash.ToLowerInvariant()
       $sourceHashes[$name] = $hash
       Write-Output "$name $hash"
   }

   $prepareCopy = 'C:\heldout_tools\prepare_run_inputs_v4.ps1'
   if (Test-Path -LiteralPath $prepareCopy) {
       $existingHash = (Get-FileHash -LiteralPath $prepareCopy -Algorithm SHA256).Hash.ToLowerInvariant()
       if ($existingHash -ne $sourceHashes['prepare_run_inputs_v4.ps1']) {
           throw 'Existing prepare_run_inputs_v4.ps1 differs; STOP without overwriting or deleting it.'
       }
       Write-Output "IDENTICAL; skipped copy: $prepareCopy $existingHash"
   }
   else {
       Copy-Item -LiteralPath $sourceFiles['prepare_run_inputs_v4.ps1'] -Destination $prepareCopy
   }

   foreach ($copy in @(
       @{ Name = 'Show-RunAcls.ps1'; Source = $sourceFiles['Show-RunAcls.ps1']; Destination = 'C:\heldout_tools\Show-RunAcls.ps1' },
       @{ Name = 'score_run.ps1'; Source = $sourceFiles['score_run.ps1']; Destination = 'C:\heldout_tools\score_run.ps1' },
       @{ Name = 'score_run_v2.ps1'; Source = $sourceFiles['score_run_v2.ps1']; Destination = 'C:\heldout_tools\score_run_v2.ps1' }
   )) {
       if (Test-Path -LiteralPath $copy.Destination) {
           if ($copy.Name -eq 'score_run_v2.ps1') {
               $existingHash = (Get-FileHash -LiteralPath $copy.Destination -Algorithm SHA256).Hash.ToLowerInvariant()
               if ($existingHash -eq $sourceHashes[$copy.Name]) {
                   Write-Output "IDENTICAL; skipped copy: $($copy.Destination) $existingHash"
                   continue
               }
           }
           throw "Destination already exists; do not overwrite: $($copy.Destination)"
       }
       Copy-Item -LiteralPath $copy.Source -Destination $copy.Destination
   }
   ```

   **Expected:** Eight source SHA256 values are shown; record them in the
   checklist before step 3. The prepare copy is skipped only if already
   byte-identical; `Show-RunAcls.ps1` is a new copy, and `score_run_v2.ps1`
   is either new or confirmed identical to its reviewed repository copy.
   **STOP:** Stop if an existing prepare copy differs, the Show-RunAcls
   destination already exists, an existing score_run_v2 copy differs, a hash
   cannot be read, or a copy fails. Never overwrite or delete an existing tool.

3. **[heldout_owner, normal window]** Verify protected copies using only the
   hash strings recorded by baron; this account cannot read the repository.

   **Command**
   ```powershell
   $expectedHashes = @{
       'prepare_run_inputs_v4.ps1' = '<hash from step 2: prepare_run_inputs_v4.ps1>'
       'Show-RunAcls.ps1' = '<hash from step 2: Show-RunAcls.ps1>'
       'score_run.ps1' = '<hash from step 2: score_run.ps1>'
       'score_run_v2.ps1' = '<hash from step 2: score_run_v2.ps1>'
   }
   $copies = @{
       'prepare_run_inputs_v4.ps1' = 'C:\heldout_tools\prepare_run_inputs_v4.ps1'
       'Show-RunAcls.ps1' = 'C:\heldout_tools\Show-RunAcls.ps1'
       'score_run.ps1' = 'C:\heldout_tools\score_run.ps1'
       'score_run_v2.ps1' = 'C:\heldout_tools\score_run_v2.ps1'
   }
   foreach ($name in $expectedHashes.Keys) {
       $expected = $expectedHashes[$name]
       if ($expected -notmatch '^[0-9a-fA-F]{64}$') { throw "Enter the recorded hash for $name first." }
       $actual = (Get-FileHash -LiteralPath $copies[$name] -Algorithm SHA256).Hash
       if ($actual -ne $expected) { throw "Hash mismatch: $name" }
       Write-Output "MATCH: $name $actual"
   }
   ```

   **Expected:** Four `MATCH` lines agree with the step 2 hash values.
   **STOP:** Stop on any mismatch, missing recorded hash, or inaccessible copy.

4. **[baron, normal window]** Record the commit and all source/copy hashes in
   the checklist.

   **Command**
   ```powershell
   notepad.exe C:\Users\baron\agentic\docs\FIRST_RUN_CHECKLIST.md
   ```

   **Expected:** The commit ID, eight repository hashes, and the four protected
   copy hashes are recorded in the matching blank checklist fields.
   **STOP:** Stop if a value is missing or does not match the hash output.

5. **[baron, normal window]** Inspect the `fixacl` scheduled task and
   `C:\fixacl.ps1` without invoking either.

   **Command**
   ```powershell
   Get-ScheduledTask -TaskName 'fixacl' | Select-Object TaskName, State, Actions, Triggers | Format-List
   Get-Content -LiteralPath 'C:\fixacl.ps1'
   ```

   **Expected:** The task state, action, triggers, and script contents are
   visible for review.
   **STOP:** Stop if the task or script is missing, its behavior is unclear, it
   changes paths beyond the intended staging ACLs, or an automatic run could
   overlap this procedure or reset the staging ACLs after step 7. Do not disable
   or edit it as part of this step.

6. **[baron, normal window]** Check that the held-out store does not grant
   access to `agent_runner`, `Users`, or `Authenticated Users`.

   **Command**
   ```powershell
   icacls C:\heldout_store
   ```

   **Expected:** The displayed ACL has none of those identities.
   **STOP:** Stop if any forbidden identity appears or the ACL is ambiguous.

7. **[baron, one-off elevated window]** Apply the reviewed staging ACL fix and
   verify the root and `run_prep` ACLs.

   **Command**
   ```powershell
   icacls C:\case_staging /inheritance:r /grant:r "ARAM\heldout_owner:(OI)(CI)M" /grant:r "ARAM\agent_runner:(OI)(CI)RX" /grant:r "NT AUTHORITY\SYSTEM:(OI)(CI)F" /grant:r "BUILTIN\Administrators:(OI)(CI)F"
   icacls C:\case_staging\run_prep /grant:r "ARAM\agent_runner:(OI)(CI)M"
   icacls C:\case_staging
   icacls C:\case_staging\run_prep
   ```

   **Expected:** The root shows exactly four entries: `ARAM\heldout_owner`
   Modify, `ARAM\agent_runner` read/execute, `SYSTEM` full control, and
   `Administrators` full control. `agent_runner` has only read/execute on
   `C:\case_staging`; `run_prep` has the additional explicit `agent_runner`
   Modify grant and no other path gets that grant.
   **STOP:** Stop if Users or Authenticated Users remain, any expected root
   entry is missing, `agent_runner` has Modify on the staging root, the
   `run_prep` grant is inherited elsewhere, or any broader rights appear.

8. **[baron, normal window]** Create the synthetic rehearsal root with an
   explicit, protected ACL.

   **Command**
   ```powershell
   if (Test-Path -LiteralPath 'C:\rehearsal') { throw 'C:\rehearsal already exists.' }
   New-Item -ItemType Directory -Path 'C:\rehearsal' | Out-Null
   $baron = [Security.Principal.WindowsIdentity]::GetCurrent().Name
   if (($baron -split '\\')[-1] -ne 'baron') { throw 'Use the baron account.' }
   $acl = New-Object System.Security.AccessControl.DirectorySecurity
   $acl.SetAccessRuleProtection($true, $false)
   $inheritance = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
   $entries = @(
       @{ Name = $baron; Rights = [System.Security.AccessControl.FileSystemRights]::FullControl },
       @{ Name = 'heldout_owner'; Rights = [System.Security.AccessControl.FileSystemRights]::Modify },
       @{ Name = 'NT AUTHORITY\SYSTEM'; Rights = [System.Security.AccessControl.FileSystemRights]::FullControl },
       @{ Name = 'BUILTIN\Administrators'; Rights = [System.Security.AccessControl.FileSystemRights]::FullControl }
   )
   foreach ($entry in $entries) {
       $identity = New-Object System.Security.Principal.NTAccount($entry.Name)
       $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
           $identity, $entry.Rights, $inheritance,
           [System.Security.AccessControl.PropagationFlags]::None,
           [System.Security.AccessControl.AccessControlType]::Allow
       )
       $acl.AddAccessRule($rule)
   }
   Set-Acl -LiteralPath 'C:\rehearsal' -AclObject $acl
   (Get-Acl -LiteralPath 'C:\rehearsal').AreAccessRulesProtected
   icacls C:\rehearsal
   ```

   **Expected:** Inheritance protection is `True`; the ACL contains only the
   four specified principals with their specified rights.
   **STOP:** Stop if the root already existed, the protection value is false,
   or any unexpected principal or inherited rule appears.

9. **[baron, normal window]** Create the synthetic safe and refusal stores.

   **Command**
   ```powershell
   & 'C:\Users\baron\agentic\tools\rehearsal\New-SyntheticStores.ps1' -Root 'C:\rehearsal'
   ```

   **Expected:** Created paths are all under `C:\rehearsal`; the script prints
   `-StoreRoot` and `-StagingRoot` values for both rehearsals. Use fresh
   staging subfolders for this date-based rehearsal as shown below.
   **STOP:** Stop on any error or any printed path outside the rehearsal root.

10. **[baron, normal window]** Grant `agent_runner` read/execute on the
    rehearsal staging tree only.

    **Command**
    ```powershell
    icacls C:\rehearsal\staging /grant:r "agent_runner:(OI)(CI)(RX)"
    icacls C:\rehearsal\staging
    ```

    **Expected:** The grant succeeds on `C:\rehearsal\staging`; no other
    rehearsal path is changed.
    **STOP:** Stop if the command fails or the displayed grant is broader than
    read/execute.

11. **[heldout_owner, normal window]** Dry-run both synthetic stores. Run
    names are date-based; use a fresh staging subfolder for each same-day
    rehearsal attempt. These commands use `ok2` and `bad2`; if either has
    already been used, use new names such as `ok3` and `bad3` consistently in
    steps 11–16.

    **Command**
    ```powershell
    & 'C:\heldout_tools\prepare_run_inputs_v4.ps1' -DryRun -StoreRoot 'C:\rehearsal\store_ok' -StagingRoot 'C:\rehearsal\staging\ok2'
    & 'C:\heldout_tools\prepare_run_inputs_v4.ps1' -DryRun -StoreRoot 'C:\rehearsal\store_bad' -StagingRoot 'C:\rehearsal\staging\bad2'
    ```

    **Expected:** The safe run lists only `inputs`, `visible_tests`, and
    `requirements.txt` copy paths. The bad run prints refusal lines for
    `expected_output.txt` and the junction.
    **STOP:** Stop if the safe case reports a refusal, a bad-case refusal is
    missing, or any output names an unexpected path.

12. **[heldout_owner, normal window]** Confirm a real bad-store attempt refuses
    before creating anything in its staging folder.

    **Command**
    ```powershell
    $refused = $false
    try {
        & 'C:\heldout_tools\prepare_run_inputs_v4.ps1' -StoreRoot 'C:\rehearsal\store_bad' -StagingRoot 'C:\rehearsal\staging\bad2'
    }
    catch {
        $refused = $true
        Write-Output $_.Exception.Message
    }
    if (-not $refused) { throw 'The bad-store rehearsal unexpectedly succeeded.' }
    $left = @(Get-ChildItem -LiteralPath 'C:\rehearsal\staging\bad2' -Force)
    if ($left.Count -ne 0) { throw 'The refusal rehearsal left staging output.' }
    Write-Output 'PASS: refused before creating staging output'
    ```

    **Expected:** One aggregated preflight refusal includes both bad paths, then
    `PASS: refused before creating staging output`.
    **STOP:** Stop if it succeeds or `staging\bad2` contains any item.

13. **[heldout_owner, normal window]** Run the safe store once.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    & 'C:\heldout_tools\prepare_run_inputs_v4.ps1' -StoreRoot 'C:\rehearsal\store_ok' -StagingRoot 'C:\rehearsal\staging\ok2'
    ```

    **Expected:** A run folder and manifest are created beneath
    `C:\rehearsal\staging\ok2`, with ACL verification output.
    **STOP:** Stop on any refusal, ACL error, unexpected path, or existing
    same-day output. Do not rerun over it.

14. **[heldout_owner, normal window]** Assert the rehearsal run and manifest
    ACLs.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    & 'C:\heldout_tools\Show-RunAcls.ps1' -RunRoot "C:\rehearsal\staging\ok2\run_$runDate" -ManifestPath "C:\rehearsal\staging\ok2\run_$runDate.manifest.json" -Assert
    ```

    **Expected:** Every path and rule is printed; the command completes
    without an ACL assertion error or unexpected-identity flag.
    **STOP:** Stop on any assertion failure, unexpected identity, inherited
    rule, or rights beyond read/execute plus synchronize.

15. **[agent_runner, normal window]** Verify the agent can read staged source
    but cannot write to it or access either store.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    $source = "C:\rehearsal\staging\ok2\run_$runDate\syn_case_a\inputs\main.py"
    Get-Content -LiteralPath $source
    $writeDenied = $false
    $stream = $null
    try {
        $stream = [System.IO.File]::Open($source, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Write, [System.IO.FileShare]::Read)
    }
    catch [System.UnauthorizedAccessException] {
        $writeDenied = $true
    }
    finally {
        if ($null -ne $stream) { $stream.Dispose() }
    }
    if (-not $writeDenied) { throw 'Write access to staged source was unexpectedly allowed.' }
    foreach ($store in @('C:\rehearsal\store_ok', 'C:\rehearsal\store_bad')) {
        $storeDenied = $false
        try { $null = [System.IO.Directory]::GetFileSystemEntries($store) }
        catch [System.UnauthorizedAccessException] { $storeDenied = $true }
        if (-not $storeDenied) { throw "Store access was unexpectedly allowed: $store" }
    }
    Write-Output 'PASS: staged read works; staged write and store listing are denied'
    ```

    **Expected:** The synthetic placeholder is readable and the final `PASS`
    line appears.
    **STOP:** Stop if the read fails, staged write succeeds, either store can
    be listed, or a different error occurs.

16. **[baron, one-off elevated window]** Clean up the rehearsal. Remove the
    junction first, restore inherited cleanup access only on the exact locked
    rehearsal outputs, then remove the synthetic root.

    **Command**
    ```powershell
    cmd /c rmdir "C:\rehearsal\store_bad\cases\syn_bad_link\inputs\linked_folder"
    if ($LASTEXITCODE -ne 0) { throw 'Could not remove the rehearsal junction.' }
    $runDate = Get-Date -Format 'yyyyMMdd'
    $runRoot = "C:\rehearsal\staging\ok2\run_$runDate"
    $manifest = "C:\rehearsal\staging\ok2\run_$runDate.manifest.json"
    icacls $runRoot /reset /T /C
    if ($LASTEXITCODE -ne 0) { throw 'Could not reset the exact rehearsal run ACLs.' }
    icacls $manifest /reset
    if ($LASTEXITCODE -ne 0) { throw 'Could not reset the rehearsal manifest ACL.' }
    Remove-Item -LiteralPath 'C:\rehearsal' -Recurse -Force
    ```

    **Expected:** Junction removal and both ACL resets succeed; the synthetic
    root is removed.
    **STOP:** Stop if junction removal or either ACL reset fails. Do not run
    the recursive removal until the junction is gone.

17. **[baron, normal window]** Complete the rehearsal evidence and approval
    fields in the checklist.

    **Command**
    ```powershell
    notepad.exe C:\Users\baron\agentic\docs\FIRST_RUN_CHECKLIST.md
    ```

    **Expected:** Every hash and rehearsal-output field is populated with
    recorded evidence. Leave approval checkboxes unchecked pending explicit
    approval.
    **STOP:** Stop after completing the evidence. Do not proceed to production
    until the owner explicitly approves.

18. **[heldout_owner, normal window]** After explicit approval, run the
    production dry run from the protected tools directory.

    **Command**
    ```powershell
    Set-Location C:\heldout_tools
    & '.\prepare_run_inputs_v4.ps1' -DryRun -StoreRoot 'C:\heldout_store' -CasesRoot 'C:\heldout_store\replacement_authoring' -StagingRoot 'C:\case_staging'
    ```

    **Expected:** A complete copy plan is printed without creating a run folder
    or manifest.
    **STOP:** Stop if a refusal line appears, paths are unexpected, or the
    command errors.

19. **[heldout_owner, normal window]** Resolve every production refusal by
    correcting the source case, never by loosening the script.

    **Command**
    ```powershell
    Rename-Item -LiteralPath '<exact offending case path>' -NewName '<reviewed safe name>'
    Set-Location C:\heldout_tools
    & '.\prepare_run_inputs_v4.ps1' -DryRun -StoreRoot 'C:\heldout_store' -CasesRoot 'C:\heldout_store\replacement_authoring' -StagingRoot 'C:\case_staging'
    ```

    **Expected:** The corrected dry run has no `WOULD REFUSE` lines. Names
    matching label, answer, solution, expected, truth, gold, or hidden remain
    refused.
    **STOP:** Stop if the path is ambiguous, a reparse point cannot be safely
    replaced with ordinary case content, or any refusal remains. Never edit the
    safety pattern to make a case pass.

20. **[heldout_owner, normal window]** Perform the first production run after
    the dry run is clean and approval is recorded.

    **Command**
    ```powershell
    Set-Location C:\heldout_tools
    & '.\prepare_run_inputs_v4.ps1' -StoreRoot 'C:\heldout_store' -CasesRoot 'C:\heldout_store\replacement_authoring' -StagingRoot 'C:\case_staging'
    ```

    **Expected:** A dated staged run and manifest are created, with successful
    ACL verification.
    **STOP:** Stop on any refusal, existing-output warning, error, or
    incomplete-run message. Do not rerun over partial output.

21. **[heldout_owner, normal window]** Verify the production manifest.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    $runRoot = "C:\case_staging\run_$runDate"
    $manifestPath = "C:\case_staging\run_$runDate.manifest.json"
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    $entries = @($manifest.entries)
    $runRootItem = Get-Item -LiteralPath $runRoot -Force
    if ($runRootItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Run folder is a reparse point: $runRoot"
    }
    $files = New-Object System.Collections.Generic.List[string]
    $directories = New-Object 'System.Collections.Generic.Stack[string]'
    $directories.Push($runRoot)
    while ($directories.Count -gt 0) {
        $directory = $directories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $directory -Force) {
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                throw "Unexpected reparse point: $($item.FullName)"
            }
            if ($item.PSIsContainer) { $directories.Push($item.FullName) }
            else { $files.Add($item.FullName) }
        }
    }
    $rootPrefix = [System.IO.Path]::GetFullPath($runRoot).TrimEnd('\') + '\'
    $seen = @{}
    $mismatches = New-Object System.Collections.Generic.List[string]
    foreach ($entry in $entries) {
        $relativePath = ([string]$entry.path).Replace('/', '\')
        $entryPath = [System.IO.Path]::GetFullPath((Join-Path $runRoot $relativePath))
        if (-not $entryPath.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            $mismatches.Add("Entry escapes run folder: $($entry.path)")
            continue
        }
        if ($seen.ContainsKey($entryPath)) {
            $mismatches.Add("Duplicate manifest entry: $($entry.path)")
            continue
        }
        $seen[$entryPath] = $true
        if ($files -notcontains $entryPath) {
            $mismatches.Add("Missing staged file: $($entry.path)")
            continue
        }
        $actualHash = (Get-FileHash -LiteralPath $entryPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne ([string]$entry.sha256).ToLowerInvariant()) {
            $mismatches.Add("Hash mismatch: $($entry.path)")
        }
    }
    if ($entries.Count -ne $files.Count) {
        $mismatches.Add("Entry/file count mismatch: entries=$($entries.Count), files=$($files.Count)")
    }
    Write-Output "Entries: $($entries.Count); files: $($files.Count); mismatches: $($mismatches.Count)"
    if ($mismatches.Count -gt 0) {
        $mismatches | ForEach-Object { Write-Output $_ }
        throw 'Manifest verification failed.'
    }
    ```

    **Expected:** Entry count equals file count and mismatches are `0`.
    **STOP:** Stop on any mismatch, invalid manifest path, reparse point, or
    missing manifest.

22. **[agent_runner, normal window]** Confirm the agent account sees only its
    approved project surface and staged run, not the stores. Verify the
    boundary-check script hash before invoking it.

    **Command**
    ```powershell
    $expectedHashes = @{
        'check_agent_boundary.ps1' = '<hash from checklist: check_agent_boundary.ps1>'
        'm2_cli.py' = '<hash from checklist: m2_cli.py>'
        'm2_pipeline.py' = '<hash from checklist: m2_pipeline.py>'
    }
    $files = @{
        'check_agent_boundary.ps1' = 'C:\Users\baron\agentic\tools\check_agent_boundary.ps1'
        'm2_cli.py' = 'C:\Users\baron\agentic\cobbs\m2_cli.py'
        'm2_pipeline.py' = 'C:\Users\baron\agentic\cobbs\m2_pipeline.py'
    }
    foreach ($name in $expectedHashes.Keys) {
        $expected = $expectedHashes[$name]
        if ($expected -notmatch '^[0-9a-fA-F]{64}$') { throw "Enter the recorded hash for $name first." }
        $actual = (Get-FileHash -LiteralPath $files[$name] -Algorithm SHA256).Hash
        if ($actual -ne $expected) { throw "Hash mismatch: $name" }
    }
    & 'C:\Users\baron\agentic\tools\check_agent_boundary.ps1'
    ```

    **Expected:** Every boundary check reports `PASS`.
    **STOP:** Stop if any check fails or the account is an administrator.
    `FAIL` lines for missing `heldout_logs`, `traces`, `cache`, or `patches`
    indicate setup gaps to resolve before production; do not ignore them.

23. **[agent_runner, normal window]** Confirm Docker access is scoped safely,
    record the access path, then run the analysis against only the staged run.

    **Pre-check command**
    ```powershell
    docker context inspect
    docker info --format 'Server={{.ServerVersion}}'
    whoami.exe /groups /fo csv
    notepad.exe C:\Users\baron\agentic\docs\FIRST_RUN_CHECKLIST.md
    ```

    **Expected:** The Docker context and server endpoint are identified; the
    checklist records how `agent_runner` reaches Docker and why this does not
    confer host-level administrator rights.
    **STOP:** Stop if Docker access cannot be explained, grants host-level
    administrator/control rights, or the account is elevated. Do not run the
    agent until this pre-check is reviewed.

    **Agent command, only after the pre-check passes**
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
    & 'C:\Program Files\Python313\python.exe' -B -m cobbs.m2_cli --heldout --sandbox docker --docker-image python:3.12-slim --backends ollama:qwen2.5-coder:7b --audit-source current --format json --output $reportPath --patched-output-dir $patchedOutput "C:\case_staging\run_$runDate"
    ```

    **Expected:** JSON and HTML reports are written under `run_prep`; five
    per-case patched directories are exported under the new
    `run_prep\patched_<date>` folder. The input argument is only the staged run
    folder. Ollama is the selected local model backend; no Gemini upload is
    enabled. Docker's install and test containers have network disabled, but
    host-side wheel download, pip-audit setup, and the current audit may use
    network. Review those network phases and record the operator decision
    before proceeding.
    **STOP:** Stop if report or export creation fails, Docker falls back to
    host execution, the backend differs, or the export tree does not contain
    exactly the expected case directories. `m2_cli --output` is only the
    report; pass only the new patched-output folder to the scoring script.
    Also stop if the Docker, network, command, or staging-access findings are
    not recorded and accepted.

Scorer copy finding: the source script uses explicit `File.Copy` calls and has
no wildcard path passed to `Copy-Item -LiteralPath`. The v2 copy originally
shared that copy logic; the hardening below makes the full scripts intentionally
different.

24. **[heldout_owner, normal window]** Dry-run the scorer and inspect every
    planned path before any scoring work.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    $patchedOutput = "C:\case_staging\run_prep\patched_$runDate"
    if (-not (Test-Path -LiteralPath $patchedOutput -PathType Container)) {
        throw 'Reviewed per-case patch export is absent; STOP before scoring.'
    }
    $caseNames = @(Get-ChildItem -LiteralPath $patchedOutput -Directory -Force |
        ForEach-Object { $_.Name } | Sort-Object)
    $expectedNames = @('pillow', 'pyyaml', 'python-jose', 'sqlalchemy', 'urllib3')
    if ((Compare-Object -ReferenceObject $expectedNames -DifferenceObject $caseNames).Count -gt 0) {
        throw 'Per-case patch output does not contain exactly the expected cases.'
    }
    & 'C:\heldout_tools\score_run_v2.ps1' -PatchedOutputFolder $patchedOutput -RunDate $runDate -DryRun -StoreRoot 'C:\heldout_store' -CaseEnvsRoot 'C:\case_envs'
    ```

    **Expected:** The scorer prints paths only, labelled `READ`, `COPY`, and
    `WRITE`; no tests run and no files are copied or written.
    **STOP:** Stop if any printed path is outside the patched-output folder,
    `C:\heldout_store\hidden_tests\<case>`,
    `C:\case_envs\<case>`, `C:\heldout_store\scratch`, or
    `C:\heldout_store\results`; also stop on any unexpected case name or error.

25. **[baron, normal window]** Record the heldout_owner hidden-test network
    egress decision before scoring.

    **Command**
    ```powershell
    notepad.exe C:\Users\baron\agentic\docs\FIRST_RUN_CHECKLIST.md
    ```

    **Expected:** Record whether outbound access for heldout_owner during
    hidden-test execution is disabled by an existing control (for example,
    outbound access is blocked for that account), or accepted with the reasons
    and reviewer. Do not change firewall rules in this step.
    **STOP:** Stop if the decision or rationale is blank, unreviewed, or
    unclear. `PIP_NO_INDEX` does not prevent arbitrary test code from making
    network requests.

26. **[heldout_owner, normal window]** Score the reviewed per-case agent output
    and keep results in the protected store.

    **Command**
    ```powershell
    $runDate = Get-Date -Format 'yyyyMMdd'
    $patchedOutput = "C:\case_staging\run_prep\patched_$runDate"
    if (-not (Test-Path -LiteralPath $patchedOutput -PathType Container)) {
        throw 'Reviewed per-case patch export is absent; STOP before scoring.'
    }
    $caseNames = @(Get-ChildItem -LiteralPath $patchedOutput -Directory -Force |
        ForEach-Object { $_.Name } | Sort-Object)
    $expectedNames = @('pillow', 'pyyaml', 'python-jose', 'sqlalchemy', 'urllib3')
    if ((Compare-Object -ReferenceObject $expectedNames -DifferenceObject $caseNames).Count -gt 0) {
        throw 'Per-case patch output does not contain exactly the expected cases.'
    }
    $scratchPath = "C:\heldout_store\scratch\run_$runDate"
    $resultPath = "C:\heldout_store\results\run_$runDate.json"
    if ((Test-Path -LiteralPath $scratchPath) -or
        (Test-Path -LiteralPath $resultPath) -or
        (Test-Path -LiteralPath "$resultPath.sha256")) {
        throw 'Same-day scratch or result output already exists; do not overwrite or rerun.'
    }
    & 'C:\heldout_tools\score_run_v2.ps1' -PatchedOutputFolder $patchedOutput -RunDate $runDate -StoreRoot 'C:\heldout_store' -CaseEnvsRoot 'C:\case_envs'
    icacls C:\heldout_store\results
    ```

    **Expected:** A new per-case result JSON and SHA256 sidecar are written
    under `C:\heldout_store\results`; the ACL output does not grant access to
    `agent_runner`. If test invocation throws, that case contains only
    `fail (type: message)` in addition to the failure status.
    **STOP:** Do not proceed unless steps 23–25 passed and the scorer dry-run
    paths were reviewed. Also stop until `score_run_v2.ps1` has been re-reviewed,
    re-hashed, recorded in the checklist, and re-copied or confirmed identical.
    Stop if output paths already exist, any expected case is missing, a scoring
    failure is unexpected, the network decision is not recorded, or the
    results ACL permits agent access.

27. **[agent_runner, normal window]** Confirm that the completed results
    directory remains inaccessible.

    **Command**
    ```powershell
    cmd /c dir C:\heldout_store\results
    ```

    **Expected:** Directory listing is denied.
    **STOP:** Stop if any result name or file content is displayed.

## If something unexpected happens

Stop immediately. Do not rerun, do not loosen permissions or safety checks, and
do not overwrite partial output. Record the exact command, account, time, and
error/output in the checklist, then wait for owner review.

## Run policy

Run names are date-based: allow one real run per day. Never rerun over partial
or failed output. A failed real run leaves a locked folder; record it and have
the authorized owner clean it up deliberately before another run.

## Cleanup of a locked production run folder

Only clean an exact failed run after recording the failure and receiving owner
direction. Remove any known junction before applying recursive ACL changes.

**[heldout_owner, normal window]**

**Command**
```powershell
$runDate = '<exact failed YYYYMMDD>'
$runRoot = "C:\case_staging\run_$runDate"
$manifestPath = "C:\case_staging\run_$runDate.manifest.json"
$junctionPath = '<exact junction path under this run, or empty after confirming none>'
if ($junctionPath) {
    $runRootPrefix = [System.IO.Path]::GetFullPath($runRoot).TrimEnd('\') + '\'
    $junctionFullPath = [System.IO.Path]::GetFullPath($junctionPath)
    if (-not $junctionFullPath.StartsWith($runRootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'Junction path is outside the exact failed run folder.'
    }
    cmd /c rmdir "$junctionFullPath"
    if ($LASTEXITCODE -ne 0) { throw 'Could not remove the junction; STOP cleanup.' }
}
icacls "$runRoot" /grant "ARAM\heldout_owner:(OI)(CI)F" /T /C
if ($LASTEXITCODE -ne 0) { throw 'Could not grant cleanup access on the exact run folder.' }
icacls "$manifestPath" /grant "ARAM\heldout_owner:F" /C
if ($LASTEXITCODE -ne 0) { throw 'Could not grant cleanup access on the exact manifest.' }
Remove-Item -LiteralPath $runRoot -Recurse -Force
Remove-Item -LiteralPath $manifestPath -Force
```

**Expected:** The exact run folder and manifest are removed after the junction
is gone and `heldout_owner` cleanup access is granted.
**STOP:** Stop if the run date or junction path is uncertain, any command fails,
or either target is not the exact recorded failed output. Do not use `takeown`,
do not elevate, and do not retry production.
