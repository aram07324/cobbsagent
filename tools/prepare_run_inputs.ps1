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
    return $false
}

function Get-SuspiciousNameMatch([string]$RelativePath) {
    # Legitimate files that match must be renamed in the case or explicitly reviewed by the owner; do not bypass this in code.
    $match = [System.Text.RegularExpressions.Regex]::Match(
        $RelativePath,
        'label|answer|solution|expected|truth|gold|hidden',
        [System.Text.RegularExpressions.RegexOptions]::IgnoreCase
    )
    if ($match.Success) { return $match.Value }
    return $null
}

function Copy-SafeTree([string]$Source, [string]$Destination) {
    if (-not (Test-Path -LiteralPath $Source -PathType Container)) { return @() }
    $sourceItem = Get-Item -LiteralPath $Source -Force
    if ($sourceItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        if ($DryRun) { return @() }
        throw "Refusing reparse point: $Source"
    }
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
                if (-not $DryRun) { throw "Refusing reparse point: $($_.FullName)" }
                return
            }
            $patternMatch = Get-SuspiciousNameMatch $itemRelative
            if (Test-ProtectedRelativePath $itemRelative) {
                if (-not $DryRun) {
                    if ($patternMatch) {
                        throw "Refusing protected path (matched pattern '$patternMatch'): $($_.FullName)"
                    }
                    throw "Refusing protected path: $($_.FullName)"
                }
                return
            }
            if ($patternMatch) {
                if (-not $DryRun) {
                    throw "Refusing suspicious path (matched pattern '$patternMatch'): $($_.FullName)"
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

function Add-PreflightViolation(
    [System.Collections.Generic.List[object]]$Violations,
    [string]$Path,
    [string]$Reason
) {
    $entry = $null
    foreach ($candidate in $Violations) {
        if ($candidate.Path -ieq $Path) {
            $entry = $candidate
            break
        }
    }
    if ($null -eq $entry) {
        $reasons = New-Object System.Collections.Generic.List[string]
        $entry = [pscustomobject]@{ Path = $Path; Reasons = $reasons }
        $Violations.Add($entry)
    }
    if (-not $entry.Reasons.Contains($Reason)) {
        $entry.Reasons.Add($Reason)
    }
}

function Test-PreflightReparsePoint(
    [System.Collections.Generic.List[object]]$Violations,
    [string]$Path
) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        Add-PreflightViolation $Violations $Path 'reparse point'
        return $true
    }
    return $false
}

function Inspect-SourceTree(
    [System.Collections.Generic.List[object]]$Violations,
    [string]$Source
) {
    $directories = New-Object 'System.Collections.Generic.Stack[string]'
    $directories.Push($Source)
    while ($directories.Count -gt 0) {
        $directory = $directories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $directory -Force) {
            $relative = $item.FullName.Substring($Source.Length).TrimStart('\')
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                Add-PreflightViolation $Violations $item.FullName 'reparse point'
                continue
            }
            if (Test-ProtectedRelativePath $relative) {
                Add-PreflightViolation $Violations $item.FullName 'protected path'
            }
            $patternMatch = Get-SuspiciousNameMatch $relative
            if ($patternMatch) {
                Add-PreflightViolation $Violations $item.FullName "matched pattern '$patternMatch'"
            }
            if ($item.PSIsContainer) {
                $directories.Push($item.FullName)
            }
        }
    }
}

$preflightViolations = New-Object System.Collections.Generic.List[object]
foreach ($caseDirectory in $caseDirectories) {
    if (Test-PreflightReparsePoint $preflightViolations $caseDirectory.FullName) {
        continue
    }
    $inputsIsReparsePoint = $false
    foreach ($sourceName in @('inputs', 'visible_tests')) {
        $source = Join-Path $caseDirectory.FullName $sourceName
        if (Test-Path -LiteralPath $source) {
            if (Test-PreflightReparsePoint $preflightViolations $source) {
                if ($sourceName -eq 'inputs') { $inputsIsReparsePoint = $true }
                continue
            }
            if (Test-Path -LiteralPath $source -PathType Container) {
                Inspect-SourceTree $preflightViolations $source
            }
        }
    }
    foreach ($requirements in @(
        (Join-Path $caseDirectory.FullName 'requirements.txt'),
        (Join-Path $caseDirectory.FullName 'inputs\requirements.txt')
    )) {
        if ($requirements -like '*\inputs\requirements.txt' -and $inputsIsReparsePoint) {
            continue
        }
        if (Test-Path -LiteralPath $requirements) {
            Test-PreflightReparsePoint $preflightViolations $requirements | Out-Null
        }
    }
}

if ($preflightViolations.Count -gt 0) {
    if ($DryRun) {
        foreach ($violation in $preflightViolations) {
            Write-Output "WOULD REFUSE: $($violation.Path) ($($violation.Reasons -join '; '))"
        }
    }
    else {
        $details = @($preflightViolations | ForEach-Object {
            "  $($_.Path): $($_.Reasons -join '; ')"
        }) -join [Environment]::NewLine
        throw "Preflight refused the run due to these violations:$([Environment]::NewLine)$details"
    }
}

if ($DryRun) {
    foreach ($caseDirectory in $caseDirectories) {
        $caseName = $caseDirectory.Name
        $caseDestination = Join-Path $runRoot $caseName
        Write-Output $caseDestination
        if ($caseDirectory.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            continue
        }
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
    entries = $entries.ToArray()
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
        $requiredRights = [int64][System.Security.AccessControl.FileSystemRights]::ReadAndExecute
        $allowedRights = $requiredRights -bor [int64][System.Security.AccessControl.FileSystemRights]::Synchronize
        $actualRights = [int64]$rule.FileSystemRights
        if (($actualRights -band $requiredRights) -ne $requiredRights -or
            ($actualRights -band $allowedRights) -ne $actualRights) {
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

try {
    Set-ReadOnlyAcl $runRoot
    Get-ChildItem -LiteralPath $runRoot -Recurse -Force | ForEach-Object {
        Set-ReadOnlyAcl $_.FullName
    }
    Set-ReadOnlyAcl $manifestPath

    Assert-ReadOnlyAcl $runRoot
    Get-ChildItem -LiteralPath $runRoot -Recurse -Force | ForEach-Object {
        Assert-ReadOnlyAcl $_.FullName
    }
    Assert-ReadOnlyAcl $manifestPath

    $verifyAcl = Get-Acl -LiteralPath $runRoot
    Write-Output "ACL verification:"
    Write-Output ("  {0}" -f $verifyAcl.Sddl)
}
catch {
    [Console]::Error.WriteLine("Run folder: $runRoot")
    [Console]::Error.WriteLine("Manifest: $manifestPath")
    [Console]::Error.WriteLine("Run left locked and incomplete; do not rerun until cleaned up")
    throw
}

Write-Output "Run folder: $runRoot"
Write-Output "Manifest: $manifestPath"
