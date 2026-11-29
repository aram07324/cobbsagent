<#
.SYNOPSIS
Copies an agent output and runs sealed hidden tests in an offline scratch folder.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$PatchedOutputFolder,
    [Parameter(Mandatory = $true)]
    [string]$RunDate,
    [switch]$DryRun,
    [string]$StoreRoot = 'C:\heldout_store',
    [string]$CaseEnvsRoot = 'C:\case_envs'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$account = ([Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\')[-1]
if ($account -ne 'heldout_owner') {
    throw "Refusing run: current Windows account '$account' is not heldout_owner."
}
if (-not (Test-Path -LiteralPath $PatchedOutputFolder -PathType Container)) {
    throw "Patched output folder does not exist: $PatchedOutputFolder"
}
$patchedRoot = Get-Item -LiteralPath $PatchedOutputFolder -Force
if ($patchedRoot.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
    throw "Patched output folder is a reparse point: $PatchedOutputFolder"
}
if ($RunDate -notmatch '^\d{8}$') {
    throw "RunDate must use YYYYMMDD format."
}

$scratchRoot = Join-Path (Join-Path $StoreRoot 'scratch') "run_$RunDate"
$resultsRoot = Join-Path $StoreRoot 'results'
$resultsPath = Join-Path $resultsRoot "run_$RunDate.json"

if ($DryRun) {
    Write-Output $PatchedOutputFolder
    Write-Output $scratchRoot
    Write-Output $resultsPath
    foreach ($mapping in @(
        @{ Case = 'pyyaml'; Python = '3.9' },
        @{ Case = 'python-jose'; Python = '3.9' },
        @{ Case = 'sqlalchemy'; Python = '3.9' },
        @{ Case = 'pillow'; Python = '3.13' },
        @{ Case = 'urllib3'; Python = '3.13' }
    )) {
        Write-Output ("C:\case_envs\{0}\Scripts\python.exe ({1})" -f $mapping.Case, $mapping.Python)
    }
    exit 0
}

New-Item -ItemType Directory -Path $scratchRoot -Force | Out-Null
New-Item -ItemType Directory -Path $resultsRoot -Force | Out-Null

$casePython = @{
    'pyyaml' = '3.9'
    'python-jose' = '3.9'
    'sqlalchemy' = '3.9'
    'pillow' = '3.13'
    'urllib3' = '3.13'
}

$sourceCases = Get-ChildItem -LiteralPath $PatchedOutputFolder -Directory -Force -ErrorAction SilentlyContinue |
    Sort-Object Name
if ($sourceCases.Count -eq 0) {
    $sourceCases = @([System.IO.DirectoryInfo]::new($PatchedOutputFolder))
}

$results = [ordered]@{
    run = "run_$RunDate"
    cases = [ordered]@{}
}

foreach ($sourceCase in $sourceCases) {
    if ($sourceCase.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Refusing reparse point in patched output: $($sourceCase.FullName)"
    }
    $caseName = $sourceCase.Name
    $caseDestination = Join-Path $scratchRoot $caseName
    New-Item -ItemType Directory -Path $caseDestination -Force | Out-Null

    $sourceDirectories = New-Object System.Collections.Generic.List[string]
    $sourceFiles = New-Object System.Collections.Generic.List[object]
    $pendingDirectories = New-Object 'System.Collections.Generic.Stack[string]'
    $pendingDirectories.Push($sourceCase.FullName)
    while ($pendingDirectories.Count -gt 0) {
        $sourceDirectory = $pendingDirectories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $sourceDirectory -Force) {
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                throw "Refusing reparse point in patched output: $($item.FullName)"
            }
            $relativePath = $item.FullName.Substring($sourceCase.FullName.Length).TrimStart('\')
            $destinationPath = Join-Path $caseDestination $relativePath
            if ($item.PSIsContainer) {
                if (Test-Path -LiteralPath $destinationPath) {
                    throw "Refusing to overwrite existing destination: $destinationPath"
                }
                $sourceDirectories.Add($relativePath)
                $pendingDirectories.Push($item.FullName)
            }
            else {
                if (Test-Path -LiteralPath $destinationPath) {
                    throw "Refusing to overwrite existing destination: $destinationPath"
                }
                $sourceFiles.Add([pscustomobject]@{
                    Source = $item.FullName
                    Destination = $destinationPath
                })
            }
        }
    }

    foreach ($relativePath in $sourceDirectories) {
        New-Item -ItemType Directory -Path (Join-Path $caseDestination $relativePath) | Out-Null
    }
    foreach ($sourceFile in $sourceFiles) {
        if (Test-Path -LiteralPath $sourceFile.Destination) {
            throw "Refusing to overwrite existing destination: $($sourceFile.Destination)"
        }
        $destinationParent = Split-Path -Parent $sourceFile.Destination
        if (-not (Test-Path -LiteralPath $destinationParent -PathType Container)) {
            New-Item -ItemType Directory -Path $destinationParent | Out-Null
        }
        [System.IO.File]::Copy($sourceFile.Source, $sourceFile.Destination, $false)
    }

    $hiddenTestRoot = Join-Path (Join-Path $StoreRoot 'hidden_tests') $caseName
    $python = $null
    $candidate = Join-Path $CaseEnvsRoot "$caseName\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $python = $candidate
    }

    $passed = $false
    if (-not (Test-Path -LiteralPath $hiddenTestRoot -PathType Container)) {
        $results.cases[$caseName] = 'fail'
    }
    elseif ($null -eq $python) {
        $results.cases[$caseName] = 'fail'
    }
    else {
        $oldValue = $env:PIP_NO_INDEX
        $oldDisable = $env:PIP_DISABLE_PIP_VERSION_CHECK
        $oldUserSite = $env:PYTHONNOUSERSITE
        try {
            $env:PIP_NO_INDEX = '1'
            $env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
            $env:PYTHONNOUSERSITE = '1'
            $output = & $python -m pytest -q $hiddenTestRoot
            $passed = ($LASTEXITCODE -eq 0)
        }
        catch {
            $passed = $false
        }
        finally {
            $env:PIP_NO_INDEX = $oldValue
            $env:PIP_DISABLE_PIP_VERSION_CHECK = $oldDisable
            $env:PYTHONNOUSERSITE = $oldUserSite
        }
        $results.cases[$caseName] = $(if ($passed) { 'pass' } else { 'fail' })
    }
}

$resultsJson = $results | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText($resultsPath, $resultsJson + "`n", [System.Text.UTF8Encoding]::new($false))
$hash = (Get-FileHash -LiteralPath $resultsPath -Algorithm SHA256).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText("$resultsPath.sha256", "$hash`n", [System.Text.UTF8Encoding]::new($false))
Write-Output "Results: $resultsPath"
Write-Output "SHA-256: $hash"
