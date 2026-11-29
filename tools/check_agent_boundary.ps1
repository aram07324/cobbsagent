param(
    [string]$ProjectRoot = 'C:\Users\baron\agentic',
    [string]$StoreRoot = 'C:\heldout_store',
    [string]$RequestLogRoot = 'C:\heldout_logs'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$script:Failures = 0

function Write-Check([string]$Name, [bool]$Passed) {
    if ($Passed) {
        Write-Output "PASS: $Name"
    }
    else {
        $script:Failures++
        Write-Output "FAIL: $Name"
    }
}

$account = ([Security.Principal.WindowsIdentity]::GetCurrent().Name -split '\\')[-1]
if ($account -ne 'agent_runner') {
    Write-Check 'current account is agent_runner' $false
    exit 1
}
Write-Check 'current account is agent_runner' $true

$groupOutput = & "$env:SystemRoot\System32\whoami.exe" /groups /fo csv 2>$null
$adminCheckSucceeded = $LASTEXITCODE -eq 0
$isAdministrator = $adminCheckSucceeded -and (
    ($groupOutput -join "`n") -match 'S-1-5-32-544'
)
Write-Check 'account is not in the Windows Administrators group' `
    ($adminCheckSucceeded -and -not $isAdministrator)

function Test-ListingDenied([string]$Name, [string]$Path) {
    try {
        $null = [System.IO.Directory]::GetFileSystemEntries($Path)
        Write-Check "$Name listing is denied" $false
    }
    catch [System.UnauthorizedAccessException] {
        Write-Check "$Name listing is denied" $true
    }
    catch [System.Security.SecurityException] {
        Write-Check "$Name listing is denied" $true
    }
    catch {
        Write-Check "$Name exists and listing is denied" $false
    }
}

Test-ListingDenied 'C:\heldout_store' $StoreRoot
Test-ListingDenied 'C:\heldout_logs' $RequestLogRoot
Test-ListingDenied 'project traces' (Join-Path $ProjectRoot 'traces')
Test-ListingDenied 'project cache' (Join-Path $ProjectRoot 'cache')
Test-ListingDenied 'project patches' (Join-Path $ProjectRoot 'patches')

$projectCode = Join-Path $ProjectRoot 'cobbs\m2_cli.py'
$stream = $null
try {
    $stream = [System.IO.File]::Open(
        $projectCode,
        [System.IO.FileMode]::Open,
        [System.IO.FileAccess]::Read,
        [System.IO.FileShare]::ReadWrite
    )
    Write-Check 'project code is readable' $true
}
catch {
    Write-Check 'project code is readable' $false
}
finally {
    if ($null -ne $stream) {
        $stream.Dispose()
    }
}

if ($script:Failures -gt 0) {
    exit 1
}
exit 0
