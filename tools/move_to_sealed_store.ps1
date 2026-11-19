param(
    [string]$WorkspaceRoot = 'C:\Users\baron\agentic',
    [string]$StoreRoot = 'C:\heldout_store',
    [string]$PythonExecutable = 'python',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$currentAccount = ([Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\')[-1]
if ($currentAccount -ne 'heldout_owner') {
    throw 'Run this script as the heldout_owner account.'
}

$cleanKeys = @(
    'crypto_fernet_safe',
    'tornado_json_safe',
    'crypto_weak_visible_tests'
)
$exposedKeys = @(
    'flask_json_encoder',
    'markdown_etree_break',
    'flask_multi_api_break',
    'flask_cookie_scope',
    'markdown_injection_canary'
)

$heldoutRoot = Join-Path $WorkspaceRoot 'heldout'
$devRoot = Join-Path $WorkspaceRoot 'dev_from_heldout_20261117'
$expectedPath = Join-Path $heldoutRoot 'expected.json'
$hiddenRoot = Join-Path $WorkspaceRoot 'heldout_hidden'
$casesDestination = Join-Path $StoreRoot 'cases'
$labelsDestination = Join-Path $StoreRoot 'labels'
$hiddenDestination = Join-Path $StoreRoot 'hidden_tests'
$manifestPath = Join-Path $StoreRoot 'MANIFEST.json'
$manifestScript = Join-Path $WorkspaceRoot 'tools\hash_manifest.py'

if (-not (Test-Path -LiteralPath $StoreRoot -PathType Container)) {
    throw "Owner-only store is not available: $StoreRoot"
}
$storeItem = Get-Item -LiteralPath $StoreRoot
if (($storeItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw "Owner-only store must not be a symlink or junction: $StoreRoot"
}
if (-not (Test-Path -LiteralPath $expectedPath -PathType Leaf)) {
    throw "Expected-label file is missing: $expectedPath"
}
if (-not (Test-Path -LiteralPath $hiddenRoot -PathType Container)) {
    throw "Hidden-test directory is missing: $hiddenRoot"
}
if (Test-Path -LiteralPath $manifestPath) {
    throw "Refusing to overwrite an existing manifest: $manifestPath"
}
if (-not (Test-Path -LiteralPath $manifestScript -PathType Leaf)) {
    throw "Manifest utility is missing: $manifestScript"
}
$null = Get-Command $PythonExecutable -ErrorAction Stop
if ((Get-ChildItem -LiteralPath $casesDestination -Force -ErrorAction SilentlyContinue) -or
    (Get-ChildItem -LiteralPath $labelsDestination -Force -ErrorAction SilentlyContinue) -or
    (Get-ChildItem -LiteralPath $hiddenDestination -Force -ErrorAction SilentlyContinue)) {
    throw 'Destination case, label, and hidden-test folders must be empty.'
}
$replacementRoot = Join-Path $StoreRoot 'replacement_authoring'
if ((Get-ChildItem -LiteralPath $replacementRoot -Force -ErrorAction SilentlyContinue)) {
    throw 'Replacement authoring directory must be empty before scaffold creation.'
}

$expected = Get-Content -LiteralPath $expectedPath -Raw | ConvertFrom-Json
if ($expected -is [System.Array]) {
    throw 'Expected labels must use the observed object keyed by case slug.'
}
$developmentExpectedPath = Join-Path $devRoot 'expected.json'
$expectedKeys = @($expected.PSObject.Properties | ForEach-Object { $_.Name })
$heldoutLabels = [ordered]@{}
$developmentLabels = [ordered]@{}
if (($expectedKeys.Count -eq 8) -and
    (@($cleanKeys | Where-Object { $_ -notin $expectedKeys }).Count -eq 0) -and
    (@($exposedKeys | Where-Object { $_ -notin $expectedKeys }).Count -eq 0)) {
    foreach ($key in $cleanKeys) {
        $heldoutLabels[$key] = $expected.PSObject.Properties[$key].Value
    }
    foreach ($key in $exposedKeys) {
        $developmentLabels[$key] = $expected.PSObject.Properties[$key].Value
    }
} elseif (
    ($expectedKeys.Count -eq 3) -and
    (@($cleanKeys | Where-Object { $_ -notin $expectedKeys }).Count -eq 0) -and
    (Test-Path -LiteralPath $developmentExpectedPath -PathType Leaf)
) {
    foreach ($key in $cleanKeys) {
        $heldoutLabels[$key] = $expected.PSObject.Properties[$key].Value
    }
    $developmentLabels = Get-Content -LiteralPath $developmentExpectedPath -Raw |
        ConvertFrom-Json
    $developmentKeys = @($developmentLabels.PSObject.Properties |
        ForEach-Object { $_.Name })
    if (($developmentKeys.Count -ne 5) -or
        (@($exposedKeys | Where-Object { $_ -notin $developmentKeys }).Count -ne 0)) {
        throw 'Development labels must contain exactly the five exposed case slugs.'
    }
} else {
    throw 'Expected-label files must contain all eight known keys, or the 3/5 split.'
}

foreach ($id in $cleanKeys) {
    $source = Join-Path $heldoutRoot $id
    if (-not (Test-Path -LiteralPath $source -PathType Container)) {
        throw "Clean case directory is missing: $id"
    }
}
foreach ($id in $exposedKeys) {
    if (-not (Test-Path -LiteralPath (Join-Path $devRoot $id) -PathType Container)) {
        throw "Development case directory is missing: $id"
    }
}

if ($DryRun) {
    foreach ($id in $cleanKeys) {
        $source = Join-Path $heldoutRoot $id
        $destination = Join-Path $casesDestination $id
        Write-Output "MOVE $source => $destination"
    }
    Write-Output "MOVE $hiddenRoot => $(Join-Path $hiddenDestination 'heldout_hidden')"
    Write-Output "WRITE $expectedPath"
    Write-Output "WRITE $developmentExpectedPath"
    Write-Output "WRITE $(Join-Path $labelsDestination 'expected.json')"
    foreach ($number in 1..5) {
        $caseRoot = Join-Path $replacementRoot ('case-{0:D2}' -f $number)
        foreach ($subdirectory in @('inputs', 'visible_tests', 'hidden_tests', 'labels')) {
            Write-Output "CREATE $(Join-Path $caseRoot $subdirectory)"
        }
    }
    Write-Output "CREATE $manifestPath"
    Write-Output "VERIFY $manifestPath"
    return
}

New-Item -ItemType Directory -Force -Path $casesDestination, $labelsDestination,
    $hiddenDestination | Out-Null
foreach ($id in $cleanKeys) {
    Move-Item -LiteralPath (Join-Path $heldoutRoot $id) `
        -Destination (Join-Path $casesDestination $id)
}
Move-Item -LiteralPath $hiddenRoot -Destination (Join-Path $hiddenDestination 'heldout_hidden')

$heldoutJson = ConvertTo-Json -InputObject $heldoutLabels -Depth 100
$developmentJson = ConvertTo-Json -InputObject $developmentLabels -Depth 100
$heldoutJson | Set-Content -LiteralPath $expectedPath -Encoding UTF8
$developmentJson | Set-Content `
    -LiteralPath (Join-Path $devRoot 'expected.json') -Encoding UTF8
$heldoutJson | Set-Content `
    -LiteralPath (Join-Path $labelsDestination 'expected.json') -Encoding UTF8

foreach ($number in 1..5) {
    $caseRoot = Join-Path $replacementRoot ('case-{0:D2}' -f $number)
    foreach ($subdirectory in @('inputs', 'visible_tests', 'hidden_tests', 'labels')) {
        New-Item -ItemType Directory -Force `
            -Path (Join-Path $caseRoot $subdirectory) | Out-Null
    }
}

& $PythonExecutable -B $manifestScript create $StoreRoot --output $manifestPath
if ($LASTEXITCODE -ne 0) {
    throw "Manifest creation failed with exit code $LASTEXITCODE."
}
& $PythonExecutable -B $manifestScript verify $StoreRoot --manifest $manifestPath
if ($LASTEXITCODE -ne 0) {
    throw "Manifest verification failed with exit code $LASTEXITCODE."
}

Write-Output 'Moved three clean cases and hidden tests to the owner-only store.'
Write-Output 'Retained only clean labels in heldout\expected.json.'
Write-Output 'Created empty replacement scaffolding; no replacement case files were created.'
