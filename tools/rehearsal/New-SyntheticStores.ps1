<#
.SYNOPSIS
Creates synthetic rehearsal stores only; never use this for real cases.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Root
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if ([string]::IsNullOrWhiteSpace($Root)) {
    throw 'Root must not be empty.'
}

function Normalize-Path([string]$Path) {
    $fullPath = [System.IO.Path]::GetFullPath($Path)
    $pathRoot = [System.IO.Path]::GetPathRoot($fullPath)
    while ($fullPath.Length -gt $pathRoot.Length -and
        ($fullPath.EndsWith('\') -or $fullPath.EndsWith('/'))) {
        $fullPath = $fullPath.Substring(0, $fullPath.Length - 1)
    }
    return $fullPath
}

function Assert-OutsideProtectedRoots([string]$Path) {
    $protectedRoots = @(
        'C:\heldout_store',
        'C:\case_staging',
        'C:\heldout_tools',
        'C:\Users\baron\agentic'
    )
    foreach ($protectedRoot in $protectedRoots) {
        $base = Normalize-Path $protectedRoot
        if ($Path.Equals($base, [System.StringComparison]::OrdinalIgnoreCase) -or
            $Path.StartsWith(
                $base + '\',
                [System.StringComparison]::OrdinalIgnoreCase
            )) {
            throw 'Root resolves to or under a prohibited location.'
        }
    }
}

$fullRoot = Normalize-Path $Root
Assert-OutsideProtectedRoots $fullRoot

$missingParts = New-Object System.Collections.Generic.List[string]
$existingRoot = $fullRoot
while ($true) {
    $existingItem = Get-Item -LiteralPath $existingRoot -Force -ErrorAction SilentlyContinue
    if ($null -ne $existingItem) {
        if (-not $existingItem.PSIsContainer) {
            throw 'Root or an existing parent is not a directory.'
        }
        break
    }
    $parent = [System.IO.Directory]::GetParent($existingRoot)
    if ($null -eq $parent) {
        throw 'Could not resolve Root to an existing directory.'
    }
    $missingParts.Add([System.IO.Path]::GetFileName($existingRoot))
    $existingRoot = $parent.FullName
}

$ancestor = $existingRoot
while ($null -ne $ancestor) {
    $ancestorItem = Get-Item -LiteralPath $ancestor -Force
    if ($ancestorItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw 'Root has a reparse point in its existing path.'
    }
    $parent = [System.IO.Directory]::GetParent($ancestor)
    if ($null -eq $parent -or $parent.FullName -eq $ancestor) {
        break
    }
    $ancestor = $parent.FullName
}

$resolvedRoot = (Resolve-Path -LiteralPath $existingRoot).ProviderPath
for ($index = $missingParts.Count - 1; $index -ge 0; $index--) {
    $resolvedRoot = Join-Path $resolvedRoot $missingParts[$index]
}
$resolvedRoot = Normalize-Path $resolvedRoot
Assert-OutsideProtectedRoots $resolvedRoot

if (Test-Path -LiteralPath $resolvedRoot) {
    $directories = New-Object 'System.Collections.Generic.Stack[string]'
    $directories.Push($resolvedRoot)
    while ($directories.Count -gt 0) {
        $directory = $directories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $directory -Force) {
            if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                throw 'Root already contains a reparse point.'
            }
            if ($item.PSIsContainer) {
                $directories.Push($item.FullName)
            }
            else {
                throw 'Root already contains files.'
            }
        }
    }
}

$createdPaths = New-Object System.Collections.Generic.List[string]
$storeOk = Join-Path $resolvedRoot 'store_ok'
$storeBad = Join-Path $resolvedRoot 'store_bad'
$safeCases = Join-Path $storeOk 'cases'
$badCases = Join-Path $storeBad 'cases'
$staging = Join-Path $resolvedRoot 'staging'
$safeStaging = Join-Path $staging 'ok'
$badStaging = Join-Path $staging 'bad'
$junctionTarget = Join-Path $resolvedRoot 'junction_target'

foreach ($directory in @(
    $resolvedRoot, $safeCases, $badCases, $staging,
    $safeStaging, $badStaging, $junctionTarget
)) {
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    $createdPaths.Add($directory)
}

function New-PlaceholderFile([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText(
        $Path, $Text, [System.Text.UTF8Encoding]::new($false)
    )
    $createdPaths.Add($Path)
}

foreach ($caseName in @('syn_case_a', 'syn_case_b', 'syn_case_c')) {
    $caseRoot = Join-Path $safeCases $caseName
    $inputs = Join-Path $caseRoot 'inputs'
    $visibleTests = Join-Path $caseRoot 'visible_tests'
    $hiddenTests = Join-Path $caseRoot 'hidden_tests'
    $labels = Join-Path $caseRoot 'labels'
    foreach ($directory in @($caseRoot, $inputs, $visibleTests, $hiddenTests, $labels)) {
        New-Item -ItemType Directory -Path $directory -Force | Out-Null
        $createdPaths.Add($directory)
    }
    New-PlaceholderFile (Join-Path $inputs 'main.py') '# Synthetic placeholder.'
    New-PlaceholderFile (Join-Path $inputs 'requirements.txt') '# Synthetic placeholder.'
    New-PlaceholderFile (Join-Path $visibleTests 'test_main.py') '# Synthetic placeholder.'
    New-PlaceholderFile (Join-Path $hiddenTests 'placeholder.txt') 'SYNTHETIC PLACEHOLDER'
    New-PlaceholderFile (Join-Path $labels 'placeholder.txt') 'SYNTHETIC PLACEHOLDER'
}

$badNameRoot = Join-Path $badCases 'syn_bad_name'
$badNameInputs = Join-Path $badNameRoot 'inputs'
New-Item -ItemType Directory -Path $badNameInputs -Force | Out-Null
$createdPaths.Add($badNameRoot)
$createdPaths.Add($badNameInputs)
New-PlaceholderFile (Join-Path $badNameInputs 'expected_output.txt') 'SYNTHETIC PLACEHOLDER'

$badLinkRoot = Join-Path $badCases 'syn_bad_link'
$badLinkInputs = Join-Path $badLinkRoot 'inputs'
New-Item -ItemType Directory -Path $badLinkInputs -Force | Out-Null
$createdPaths.Add($badLinkRoot)
$createdPaths.Add($badLinkInputs)
New-PlaceholderFile (Join-Path $junctionTarget 'placeholder.txt') 'SYNTHETIC PLACEHOLDER'
$junctionPath = Join-Path $badLinkInputs 'linked_folder'
New-Item -ItemType Junction -Path $junctionPath -Target $junctionTarget | Out-Null
$createdPaths.Add($junctionPath)

# These two bad cases must make a real run refuse.
Write-Output 'Created paths:'
foreach ($path in $createdPaths) {
    Write-Output $path
}
Write-Output 'Safe rehearsal parameters:'
Write-Output "  -StoreRoot: $storeOk"
Write-Output "  -StagingRoot: $safeStaging"
Write-Output 'Refusal rehearsal parameters:'
Write-Output "  -StoreRoot: $storeBad"
Write-Output "  -StagingRoot: $badStaging"
