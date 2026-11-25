<#
.SYNOPSIS
Prepares an account-isolated, read-only case staging directory.
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [string]$StoreRoot = 'C:\heldout_store',
    [string]$CasesRoot,
    [string]$StagingRoot = 'C:\case_staging'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$account = ([Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\')[-1]
if ($account -ne 'heldout_owner') {
    throw "Refusing run: current Windows account '$account' is not heldout_owner."
}

if ([string]::IsNullOrWhiteSpace($CasesRoot)) {
    $CasesRoot = Join-Path $StoreRoot 'cases'
}

$date = Get-Date -Format 'yyyyMMdd'
$runName = "run_$date"
$runRoot = Join-Path $StagingRoot $runName
$manifestPath = Join-Path $StagingRoot "$runName.manifest.json"

if (-not $DryRun -and (Test-Path -LiteralPath $runRoot)) {
    throw "Refusing to overwrite existing run folder: $runRoot"
}
if (-not $DryRun -and (Test-Path -LiteralPath $manifestPath)) {
    throw "Refusing to overwrite existing run manifest: $manifestPath"
}

if (-not (Test-Path -LiteralPath $CasesRoot -PathType Container)) {
    throw "Case root does not exist: $CasesRoot"
}

$caseDirectories = @(Get-ChildItem -LiteralPath $CasesRoot -Directory | Sort-Object Name)
if ($caseDirectories.Count -eq 0) {
    throw "No case directories found under: $CasesRoot"
}

function Test-ProtectedRelativePath([string]$RelativePath) {
    $normalized = $RelativePath -replace '\\', '/'
    $lower = $normalized.ToLowerInvariant()
    $parts = @($lower -split '/')
    if ($parts -contains 'hidden_tests') { return $true }
    if ($parts -contains 'labels') { return $true }
    if ($parts -contains 'manifest') { return $true }
    if ($parts -contains 'heldout_store') { return $true }
    if ($lower -like '*manifest*.json' -or $lower -like '*.sha256') { return $true }
    if ([System.IO.Path]::GetFileName($lower) -like 'readme*' -and $parts -contains 'labels') { return $true }
    if ($lower -match 'label|answer|solution|expected|truth|gold|hidden') { return $true }
    return $false
}

function Copy-SafeTree([string]$Source, [string]$Destination) {
    if (-not (Test-Path -LiteralPath $Source -PathType Container)) { return @() }
    $copied = New-Object System.Collections.Generic.List[string]
    function Copy-SafeDirectory([string]$Directory, [string]$RelativeDirectory) {
        Get-ChildItem -LiteralPath $Directory -Force | ForEach-Object {
            $itemRelative = if ($RelativeDirectory) {
                Join-Path $RelativeDirectory $_.Name
            }
            else {
                $_.Name
            }
            if ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                if ($DryRun) {
                    Write-Output "WOULD REFUSE: $($_.FullName)"
                }
                else {
                    throw "Refusing reparse point: $($_.FullName)"
                }
                return
            }
            if (Test-ProtectedRelativePath $itemRelative) {
                if ($DryRun) {
                    Write-Output "WOULD REFUSE: $($_.FullName)"
                }
                else {
                    throw "Refusing protected path: $($_.FullName)"
                }
                return
            }
            $target = Join-Path $Destination $itemRelative
            if ($_.PSIsContainer) {
                if (-not $DryRun) { New-Item -ItemType Directory -Path $target -Force | Out-Null }
                Copy-SafeDirectory $_.FullName $itemRelative
            }
            else {
                if ($DryRun) {
                    Write-Output $target
                }
                else {
                    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
                    Copy-Item -LiteralPath $_.FullName -Destination $target -Force
                    $copied.Add($target) | Out-Null
                }
            }
        }
    }
    Copy-SafeDirectory $Source ''
    return @($copied)
}

if ($DryRun) {
    foreach ($caseDirectory in $caseDirectories) {
        $caseName = $caseDirectory.Name
        $caseDestination = Join-Path $runRoot $caseName
        Write-Output $caseDestination
        foreach ($sourceName in @('inputs', 'visible_tests')) {
            $source = Join-Path $caseDirectory.FullName $sourceName
            if (Test-Path -LiteralPath $source -PathType Container) {
                    Copy-SafeTree $source (Join-Path $caseDestination $sourceName)
            }
        }
        foreach ($requirements in @(
            (Join-Path $caseDirectory.FullName 'requirements.txt'),
            (Join-Path $caseDirectory.FullName 'inputs\requirements.txt')
        )) {
            if (Test-Path -LiteralPath $requirements -PathType Leaf) {
                Write-Output (Join-Path $caseDestination 'requirements.txt')
            }
        }
    }
    Write-Output $manifestPath
    exit 0
}

New-Item -ItemType Directory -Path $StagingRoot -Force | Out-Null
New-Item -ItemType Directory -Path $runRoot -Force | Out-Null
$entries = New-Object System.Collections.Generic.List[object]

foreach ($caseDirectory in $caseDirectories) {
    $caseName = $caseDirectory.Name
    $caseDestination = Join-Path $runRoot $caseName
    New-Item -ItemType Directory -Path $caseDestination -Force | Out-Null

    foreach ($sourceName in @('inputs', 'visible_tests')) {
        $source = Join-Path $caseDirectory.FullName $sourceName
        if (Test-Path -LiteralPath $source -PathType Container) {
            foreach ($copiedPath in Copy-SafeTree $source (Join-Path $caseDestination $sourceName)) {
                $relative = $copiedPath.Substring($runRoot.Length).TrimStart('\') -replace '\\', '/'
                $hash = (Get-FileHash -LiteralPath $copiedPath -Algorithm SHA256).Hash.ToLowerInvariant()
                $entries.Add([ordered]@{ path = $relative; sha256 = $hash }) | Out-Null
            }
        }
    }

    foreach ($requirements in @(
        (Join-Path $caseDirectory.FullName 'requirements.txt'),
        (Join-Path $caseDirectory.FullName 'inputs\requirements.txt')
    )) {
        if (Test-Path -LiteralPath $requirements -PathType Leaf) {
            $target = Join-Path $caseDestination 'requirements.txt'
            if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
                Copy-Item -LiteralPath $requirements -Destination $target -Force
                $relative = $target.Substring($runRoot.Length).TrimStart('\') -replace '\\', '/'
                $hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
                $entries.Add([ordered]@{ path = $relative; sha256 = $hash }) | Out-Null
            }
        }
    }
}

function Set-ReadOnlyAcl([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.PSIsContainer) {
        $acl = New-Object System.Security.AccessControl.DirectorySecurity
    }
    else {
        $acl = New-Object System.Security.AccessControl.FileSecurity
    }
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($principalName in @('heldout_owner', 'SYSTEM', 'agent_runner')) {
        $principal = New-Object System.Security.Principal.NTAccount($principalName)
        $rights = [System.Security.AccessControl.FileSystemRights]::ReadAndExecute
        $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
            $principal, $rights,
            [System.Security.AccessControl.InheritanceFlags]::None,
            [System.Security.AccessControl.PropagationFlags]::None,
            [System.Security.AccessControl.AccessControlType]::Allow
        )
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}

Set-ReadOnlyAcl $runRoot
Get-ChildItem -LiteralPath $runRoot -Recurse -Force | ForEach-Object {
    Set-ReadOnlyAcl $_.FullName
}

$manifest = [ordered]@{
    schema_version = 1
    run = $runName
    entries = @($entries)
}
$manifestJson = $manifest | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText($manifestPath, $manifestJson + "`n", [System.Text.UTF8Encoding]::new($false))

Set-ReadOnlyAcl $manifestPath

function Assert-ReadOnlyAcl([string]$Path) {
    $acl = Get-Acl -LiteralPath $Path
    if (-not $acl.AreAccessRulesProtected) {
        throw "ACL verification failed: inherited or unprotected rules remain at $Path"
    }

    $accessRules = @($acl.Access)
    $inheritedRules = @($accessRules | Where-Object { $_.IsInherited })
    if ($inheritedRules.Count -ne 0) {
        throw "ACL verification failed: inherited entries remain at $Path"
    }
    if ($accessRules.Count -ne 3) {
        throw "ACL verification failed: expected exactly three principals at $Path"
    }

    $allowedPrincipals = @{}
    $seenPrincipals = @{}
    foreach ($principalName in @('heldout_owner', 'SYSTEM', 'agent_runner')) {
        $allowedPrincipals[$principalName] = $true
    }
    foreach ($rule in $accessRules) {
        $principalName = ([string]$rule.IdentityReference).Split('\')[-1]
        if (-not $allowedPrincipals.ContainsKey($principalName)) {
            throw "ACL verification failed: unexpected principal '$principalName' at $Path"
        }
        if ($seenPrincipals.ContainsKey($principalName)) {
            throw "ACL verification failed: duplicate principal '$principalName' at $Path"
        }
        $seenPrincipals[$principalName] = $true
        if ($rule.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow) {
            throw "ACL verification failed: non-Allow rule for '$principalName' at $Path"
        }
        if ($rule.FileSystemRights -ne [System.Security.AccessControl.FileSystemRights]::ReadAndExecute) {
            throw "ACL verification failed: rights differ for '$principalName' at $Path"
        }
        if ($rule.InheritanceFlags -ne [System.Security.AccessControl.InheritanceFlags]::None) {
            throw "ACL verification failed: inheritance differs for '$principalName' at $Path"
        }
        if ($rule.PropagationFlags -ne [System.Security.AccessControl.PropagationFlags]::None) {
            throw "ACL verification failed: propagation differs for '$principalName' at $Path"
        }
    }
}

Assert-ReadOnlyAcl $runRoot
Get-ChildItem -LiteralPath $runRoot -Recurse -Force | ForEach-Object {
    Assert-ReadOnlyAcl $_.FullName
}
Assert-ReadOnlyAcl $manifestPath

Write-Output "Run folder: $runRoot"
Write-Output "Manifest: $manifestPath"

$verifyAcl = Get-Acl -LiteralPath $runRoot
Write-Output "ACL verification:"
Write-Output ("  {0}" -f $verifyAcl.Sddl)
