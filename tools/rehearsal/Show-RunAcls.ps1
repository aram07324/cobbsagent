<#
.SYNOPSIS
Displays ACLs for synthetic rehearsal outputs only; makes no changes.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$RunRoot,
    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,
    [switch]$Assert
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$allowedIdentities = @{}
foreach ($name in @('heldout_owner', 'SYSTEM', 'agent_runner')) {
    $allowedIdentities[$name] = $true
}
$allowedIdentities["$env:COMPUTERNAME\heldout_owner"] = $true
$allowedIdentities["$env:COMPUTERNAME\agent_runner"] = $true
$allowedIdentities['NT AUTHORITY\SYSTEM'] = $true
$violations = New-Object System.Collections.Generic.List[string]

function Show-PathAcl([string]$Path) {
    $acl = Get-Acl -LiteralPath $Path
    Write-Output "Path: $Path"
    Write-Output "Owner: $($acl.Owner)"
    Write-Output "Inheritance protected: $($acl.AreAccessRulesProtected)"
    if ($Assert -and -not $acl.AreAccessRulesProtected) {
        $violations.Add("${Path}: inheritance is not protected")
    }
    foreach ($rule in $acl.Access) {
        $identity = [string]$rule.IdentityReference
        $flag = if ($allowedIdentities.ContainsKey($identity)) { '' } else { ' FLAG: UNEXPECTED IDENTITY' }
        if ($Assert) {
            if ($rule.IsInherited) {
                $violations.Add("${Path}: inherited rule for $identity")
            }
            if ($rule.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow) {
                $violations.Add("${Path}: non-Allow rule for $identity")
            }
            if (-not $allowedIdentities.ContainsKey($identity)) {
                $violations.Add("${Path}: unexpected identity $identity")
            }
            $readAndExecute = [int64][System.Security.AccessControl.FileSystemRights]::ReadAndExecute
            $allowedRights = $readAndExecute -bor [int64][System.Security.AccessControl.FileSystemRights]::Synchronize
            $actualRights = [int64]$rule.FileSystemRights
            if (($actualRights -band $allowedRights) -ne $actualRights) {
                $violations.Add("${Path}: extra rights '$($rule.FileSystemRights)' for $identity")
            }
        }
        Write-Output (
            "  Identity: {0}; Rights: {1}; Inherited: {2}; Type: {3}{4}" -f
            $identity, $rule.FileSystemRights, $rule.IsInherited,
            $rule.AccessControlType, $flag
        )
    }
}

$rootItem = Get-Item -LiteralPath $RunRoot -Force
if (-not $rootItem.PSIsContainer) {
    throw 'RunRoot must be a directory.'
}

$paths = New-Object System.Collections.Generic.List[string]
$paths.Add($rootItem.FullName)
if (-not ($rootItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
    $directories = New-Object 'System.Collections.Generic.Stack[string]'
    $directories.Push($rootItem.FullName)
    while ($directories.Count -gt 0) {
        $directory = $directories.Pop()
        foreach ($item in Get-ChildItem -LiteralPath $directory -Force) {
            $paths.Add($item.FullName)
            if ($item.PSIsContainer -and
                -not ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
                $directories.Push($item.FullName)
            }
        }
    }
}
$paths.Add((Get-Item -LiteralPath $ManifestPath -Force).FullName)

foreach ($path in $paths) {
    Show-PathAcl $path
}
if ($Assert -and $violations.Count -gt 0) {
    throw "ACL assertion failed:$([Environment]::NewLine)$($violations -join [Environment]::NewLine)"
}
