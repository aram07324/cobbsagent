<#
.SYNOPSIS
Copies an agent output and runs sealed hidden tests in a scratch folder.

Hidden tests run on the host as heldout_owner, outside Docker, so network
access is not blocked by this script. The operator must decide and record
egress controls.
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
$sidecarPath = "$resultsPath.sha256"

$sourceCases = @()
try {
    $sourceCases = @(
        Get-ChildItem -LiteralPath $PatchedOutputFolder -Directory -Force -ErrorAction Stop |
            Sort-Object Name
    )
}
catch {
    throw "Unable to enumerate patched-output cases in '$PatchedOutputFolder': $($_.Exception.Message)"
}
if ($sourceCases.Count -eq 0) {
    throw 'NO_CASES'
}

$unsafePaths = New-Object System.Collections.Generic.List[string]
$readPaths = New-Object System.Collections.Generic.List[string]
$readPaths.Add($patchedRoot.FullName)
$unsafeNamePattern = '(?i)(hidden_tests|labels|heldout_store|manifest)'
function Test-UnsafePatchedOutputPath {
    param([string]$Path, [string]$RootPath, [string]$NamePattern)
    $rootName = [System.IO.Path]::GetFileName($RootPath.TrimEnd('\'))
    if (($rootName -match $NamePattern) -or
        ($rootName -match '(?i)\.sha256$')) {
        return $true
    }
    $relativePath = $Path.Substring($RootPath.Length).TrimStart('\')
    foreach ($segment in ($relativePath -split '\\')) {
        if (($segment -match $NamePattern) -or
            ($segment -match '(?i)\.sha256$')) {
            return $true
        }
    }
    return $false
}
if (($patchedRoot.Name -match $unsafeNamePattern) -or
    ($patchedRoot.Name -match '(?i)\.sha256$')) {
    $unsafePaths.Add($patchedRoot.FullName)
}
$scanDirectories = New-Object 'System.Collections.Generic.Stack[string]'
$scanDirectories.Push($patchedRoot.FullName)
while ($scanDirectories.Count -gt 0) {
    $scanDirectory = $scanDirectories.Pop()
    try {
        $items = @(Get-ChildItem -LiteralPath $scanDirectory -Force -ErrorAction Stop)
    }
    catch {
        throw "Unable to inspect patched-output directory '$scanDirectory': $($_.Exception.Message)"
    }
    foreach ($item in $items) {
        if (-not $readPaths.Contains($item.FullName)) {
            $readPaths.Add($item.FullName)
        }
        $isReparsePoint = [bool]($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
        $unsafeName = Test-UnsafePatchedOutputPath `
            -Path $item.FullName -RootPath $patchedRoot.FullName `
            -NamePattern $unsafeNamePattern
        if (($isReparsePoint -or $unsafeName) -and
            -not $unsafePaths.Contains($item.FullName)) {
            $unsafePaths.Add($item.FullName)
        }
        if ($item.PSIsContainer -and -not $isReparsePoint) {
            $scanDirectories.Push($item.FullName)
        }
    }
}
if ($unsafePaths.Count -gt 0) {
    throw "Refusing unsafe patched-output path(s):`n$($unsafePaths -join "`n")"
}

$casePlans = New-Object System.Collections.Generic.List[object]
foreach ($sourceCase in $sourceCases) {
    if ($sourceCase.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        $unsafePaths.Add($sourceCase.FullName)
        continue
    }
    $caseName = $sourceCase.Name
    $caseDestination = Join-Path $scratchRoot $caseName
    $sourceDirectories = New-Object System.Collections.Generic.List[string]
    $sourceFiles = New-Object System.Collections.Generic.List[object]
    $pendingDirectories = New-Object 'System.Collections.Generic.Stack[string]'
    $pendingDirectories.Push($sourceCase.FullName)
    while ($pendingDirectories.Count -gt 0) {
        $sourceDirectory = $pendingDirectories.Pop()
        try {
            $items = @(Get-ChildItem -LiteralPath $sourceDirectory -Force -ErrorAction Stop)
        }
        catch {
            throw "Unable to inspect patched-output directory '$sourceDirectory': $($_.Exception.Message)"
        }
        foreach ($item in $items) {
            $isReparsePoint = [bool]($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
            $unsafeName = Test-UnsafePatchedOutputPath `
                -Path $item.FullName -RootPath $patchedRoot.FullName `
                -NamePattern $unsafeNamePattern
            if ($isReparsePoint -or $unsafeName) {
                if (-not $unsafePaths.Contains($item.FullName)) {
                    $unsafePaths.Add($item.FullName)
                }
                continue
            }
            $relativePath = $item.FullName.Substring($sourceCase.FullName.Length).TrimStart('\')
            if ($item.PSIsContainer) {
                $sourceDirectories.Add($relativePath)
                $pendingDirectories.Push($item.FullName)
            }
            else {
                $sourceFiles.Add([pscustomobject]@{
                    Source = $item.FullName
                    Destination = Join-Path $caseDestination $relativePath
                })
            }
        }
    }
    $casePlans.Add([pscustomobject]@{
        Name = $caseName
        Source = $sourceCase.FullName
        Destination = $caseDestination
        Directories = $sourceDirectories
        Files = $sourceFiles
    })
}
if ($unsafePaths.Count -gt 0) {
    throw "Refusing unsafe patched-output path(s):`n$($unsafePaths -join "`n")"
}

if ($DryRun) {
    foreach ($readPath in $readPaths) {
        Write-Output "READ: $readPath"
    }
    foreach ($casePlan in $casePlans) {
        $hiddenTestRoot = Join-Path (Join-Path $StoreRoot 'hidden_tests') $casePlan.Name
        $candidate = Join-Path $CaseEnvsRoot "$($casePlan.Name)\Scripts\python.exe"
        foreach ($sourceFile in $casePlan.Files) {
            Write-Output "COPY: $($sourceFile.Source) -> $($sourceFile.Destination)"
        }
        Write-Output "READ: $hiddenTestRoot"
        Write-Output "READ: $candidate"
        Write-Output "WRITE: $($casePlan.Destination)"
        foreach ($relativePath in $casePlan.Directories) {
            Write-Output "READ: $(Join-Path $casePlan.Source $relativePath)"
            Write-Output "WRITE: $(Join-Path $casePlan.Destination $relativePath)"
        }
    }
    Write-Output "WRITE: $scratchRoot"
    Write-Output "WRITE: $resultsRoot"
    Write-Output "WRITE: $resultsPath"
    Write-Output "WRITE: $sidecarPath"
    exit 0
}

$existingOutputs = New-Object System.Collections.Generic.List[string]
foreach ($outputPath in @($resultsPath, $sidecarPath)) {
    try {
        if (Test-Path -LiteralPath $outputPath -ErrorAction Stop) {
            $existingOutputs.Add($outputPath)
        }
    }
    catch {
        throw "Unable to check result path '$outputPath': $($_.Exception.Message)"
    }
}
if ($existingOutputs.Count -gt 0) {
    throw "Refusing existing result output path(s):`n$($existingOutputs -join "`n")"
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

$results = [ordered]@{
    run = "run_$RunDate"
    cases = [ordered]@{}
    exit_codes = [ordered]@{}
    failure_reasons = [ordered]@{}
}

foreach ($casePlan in $casePlans) {
    $caseName = $casePlan.Name
    $caseDestination = $casePlan.Destination
    New-Item -ItemType Directory -Path $caseDestination -Force | Out-Null

    foreach ($relativePath in $casePlan.Directories) {
        New-Item -ItemType Directory -Path (Join-Path $caseDestination $relativePath) | Out-Null
    }
    foreach ($sourceFile in $casePlan.Files) {
        if (Test-Path -LiteralPath $sourceFile.Destination -ErrorAction Stop) {
            throw "Refusing to overwrite existing destination: $($sourceFile.Destination)"
        }
        $destinationParent = Split-Path -Parent $sourceFile.Destination
        if (-not (Test-Path -LiteralPath $destinationParent -PathType Container -ErrorAction Stop)) {
            New-Item -ItemType Directory -Path $destinationParent | Out-Null
        }
        [System.IO.File]::Copy($sourceFile.Source, $sourceFile.Destination, $false)
    }

    $hiddenTestRoot = Join-Path (Join-Path $StoreRoot 'hidden_tests') $caseName
    $python = $null
    $candidate = Join-Path $CaseEnvsRoot "$caseName\Scripts\python.exe"
    if (Test-Path -LiteralPath $candidate -PathType Leaf -ErrorAction Stop) {
        $python = $candidate
    }

    $caseStatus = 'fail'
    $exitCode = $null
    $reasonCode = $null
    if (-not (Test-Path -LiteralPath $hiddenTestRoot -PathType Container -ErrorAction Stop)) {
        $reasonCode = 'OUTPUT_MISSING'
    }
    elseif ($null -eq $python) {
        $reasonCode = 'TEST_ENV_MISSING'
    }
    else {
        $oldValue = $env:PIP_NO_INDEX
        $oldDisable = $env:PIP_DISABLE_PIP_VERSION_CHECK
        $oldUserSite = $env:PYTHONNOUSERSITE
        $exitCodeRaw = $null
        try {
            $env:PIP_NO_INDEX = '1'
            $env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
            $env:PYTHONNOUSERSITE = '1'
            $LASTEXITCODE = $null
            $output = & $python -m pytest -q $hiddenTestRoot
            $exitCodeRaw = $LASTEXITCODE
        }
        catch {
            $reasonCode = 'TEST_PROCESS_FAILED'
        }
        finally {
            $env:PIP_NO_INDEX = $oldValue
            $env:PIP_DISABLE_PIP_VERSION_CHECK = $oldDisable
            $env:PYTHONNOUSERSITE = $oldUserSite
        }
        if ($null -eq $reasonCode) {
            if ($null -eq $exitCodeRaw) {
                $reasonCode = 'EXIT_CODE_MISSING'
            }
            else {
                $parsedExitCode = 0
                if (-not [int]::TryParse([string]$exitCodeRaw, [ref]$parsedExitCode)) {
                    $reasonCode = 'EXIT_CODE_INVALID'
                }
                else {
                    $exitCode = $parsedExitCode
                    if ($exitCode -eq 0) {
                        $caseStatus = 'pass'
                    }
                    else {
                        $reasonCode = 'NONZERO_EXIT'
                    }
                }
            }
        }
    }

    $results.cases[$caseName] = $caseStatus
    $results.exit_codes[$caseName] = $exitCode
    if ($null -ne $reasonCode) {
        $results.failure_reasons[$caseName] = $reasonCode
    }
}

$resultsJson = $results | ConvertTo-Json -Depth 5
$resultsBytes = [System.Text.UTF8Encoding]::new($false).GetBytes($resultsJson + "`n")
$resultsStream = [System.IO.File]::Open(
    $resultsPath, [System.IO.FileMode]::CreateNew,
    [System.IO.FileAccess]::Write, [System.IO.FileShare]::None
)
try {
    $resultsStream.Write($resultsBytes, 0, $resultsBytes.Length)
}
finally {
    $resultsStream.Dispose()
}
$hash = (Get-FileHash -LiteralPath $resultsPath -Algorithm SHA256).Hash.ToLowerInvariant()
$sidecarBytes = [System.Text.UTF8Encoding]::new($false).GetBytes("$hash`n")
$sidecarStream = [System.IO.File]::Open(
    $sidecarPath, [System.IO.FileMode]::CreateNew,
    [System.IO.FileAccess]::Write, [System.IO.FileShare]::None
)
try {
    $sidecarStream.Write($sidecarBytes, 0, $sidecarBytes.Length)
}
finally {
    $sidecarStream.Dispose()
}
Write-Output "Results: $resultsPath"
Write-Output "SHA-256: $hash"
