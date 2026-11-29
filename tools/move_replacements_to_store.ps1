param(
    [string]$StagingRoot = 'C:\case_staging',
    [string]$StoreRoot = 'C:\heldout_store',
    [string]$WorkspaceRoot = 'C:\Users\baron\agentic',
    [string]$PythonExecutable = 'C:\Program Files\Python313\python.exe',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$currentAccount = (
    [Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\'
)[-1]
if ($currentAccount -ne 'heldout_owner') {
    throw 'Run this script as the heldout_owner account.'
}

$caseIds = @(
    'pyyaml_full_loader_cve_2020_14343',
    'pillow_fits_gzip_cve_2026_40192',
    'python_jose_key_confusion_cve_2024_33663',
    'urllib3_proxy_tls_cve_2026_97687',
    'sqlalchemy_group_by_cve_2019_7548'
)
$replacementRoot = Join-Path $StoreRoot 'replacement_authoring'
$manifestDirectory = Join-Path $StoreRoot 'manifests'
$manifestPath = Join-Path $manifestDirectory 'replacement_authoring.json'
$stagingManifest = 'C:\case_staging-manifest.json'
$manifestScript = Join-Path $WorkspaceRoot 'tools\hash_manifest.py'

function Assert-NoReparsePoints([string]$Root) {
    $items = @(
        Get-Item -LiteralPath $Root -Force
    ) + @(
        Get-ChildItem -LiteralPath $Root -Force -Recurse
    )
    foreach ($item in $items) {
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Refusing a symlink or junction: $($item.FullName)"
        }
    }
}

if (-not (Test-Path -LiteralPath $StagingRoot -PathType Container)) {
    throw "Staging directory is missing: $StagingRoot"
}
if (-not (Test-Path -LiteralPath $StoreRoot -PathType Container)) {
    throw "Owner-only store is missing: $StoreRoot"
}
if (-not (Test-Path -LiteralPath $replacementRoot -PathType Container)) {
    throw "Empty replacement destination is missing: $replacementRoot"
}
if (-not (Test-Path -LiteralPath $manifestDirectory -PathType Container)) {
    throw "Manifest directory is missing: $manifestDirectory"
}
if (-not (Test-Path -LiteralPath $stagingManifest -PathType Leaf)) {
    throw "Staging manifest is missing: $stagingManifest"
}
if (-not (Test-Path -LiteralPath $manifestScript -PathType Leaf)) {
    throw "Manifest utility is missing: $manifestScript"
}
$null = Get-Command $PythonExecutable -ErrorAction Stop

Assert-NoReparsePoints $StagingRoot
$storeItem = Get-Item -LiteralPath $StoreRoot -Force
if (($storeItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "Refusing a symlink or junction: $StoreRoot"
}
$manifestDirectoryItem = Get-Item -LiteralPath $manifestDirectory -Force
if (($manifestDirectoryItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "Refusing a symlink or junction: $manifestDirectory"
}

$stageChildren = @(Get-ChildItem -LiteralPath $StagingRoot -Force)
if ($stageChildren.Count -ne $caseIds.Count) {
    throw "Staging root must contain exactly five case directories: $StagingRoot"
}
foreach ($caseId in $caseIds) {
    $caseRoot = Join-Path $StagingRoot $caseId
    if (-not (Test-Path -LiteralPath $caseRoot -PathType Container)) {
        throw "Staged case directory is missing: $caseRoot"
    }
    foreach ($subdirectory in @('inputs', 'visible_tests', 'hidden_tests', 'labels')) {
        $path = Join-Path $caseRoot $subdirectory
        if (-not (Test-Path -LiteralPath $path -PathType Container)) {
            throw "Required case directory is missing: $path"
        }
    }
    $labelsReadme = Join-Path $caseRoot 'labels\README.md'
    if (-not (Test-Path -LiteralPath $labelsReadme -PathType Leaf)) {
        throw "Labels README is missing: $labelsReadme"
    }
    foreach ($subdirectory in @('inputs', 'visible_tests', 'hidden_tests')) {
        $readme = Join-Path (Join-Path $caseRoot $subdirectory) 'README.md'
        if (Test-Path -LiteralPath $readme) {
            throw "Case README must be in labels only: $readme"
        }
    }
    foreach ($subdirectory in @('visible_tests', 'hidden_tests')) {
        $testRoot = Join-Path $caseRoot $subdirectory
        $testFiles = @(
            Get-ChildItem -LiteralPath $testRoot -Filter 'test_*.py' `
                -File -Force -Recurse
        )
        if ($testFiles.Count -eq 0) {
            throw "Test files are missing: $testRoot"
        }
    }
}
foreach ($item in $stageChildren) {
    if ($item.Name -notin $caseIds) {
        throw "Unexpected staging path: $($item.FullName)"
    }
}

$existingFiles = @(
    Get-ChildItem -LiteralPath $replacementRoot -File -Force -Recurse
)
if ($existingFiles.Count -gt 0) {
    throw "Refusing to replace a destination containing files: $replacementRoot"
}
Assert-NoReparsePoints $replacementRoot

if ($DryRun) {
    Write-Output "REPLACE $replacementRoot"
    Write-Output "MOVE $StagingRoot => $replacementRoot"
    Write-Output "RECREATE $manifestPath"
    Write-Output "VERIFY $manifestPath"
    return
}

& $PythonExecutable -B $manifestScript verify $StagingRoot `
    --manifest $stagingManifest
if ($LASTEXITCODE -ne 0) {
    throw "Staging manifest verification failed with exit code $LASTEXITCODE."
}

Remove-Item -LiteralPath $replacementRoot -Recurse -Force
Move-Item -LiteralPath $StagingRoot -Destination $replacementRoot

& icacls.exe $replacementRoot /reset /T /C | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Could not reset destination ACLs; icacls exit code $LASTEXITCODE."
}

& $PythonExecutable -B $manifestScript create $replacementRoot `
    --output $manifestPath
if ($LASTEXITCODE -ne 0) {
    throw "Manifest creation failed with exit code $LASTEXITCODE."
}
& $PythonExecutable -B $manifestScript verify $replacementRoot `
    --manifest $manifestPath
if ($LASTEXITCODE -ne 0) {
    throw "Manifest verification failed with exit code $LASTEXITCODE."
}

Write-Output "Moved and verified replacement cases at $replacementRoot"
Write-Output "Verified manifest at $manifestPath"
