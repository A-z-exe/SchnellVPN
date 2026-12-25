param(
    [Parameter(Mandatory = $true)][string]$ExePath,
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$OutputPath = "",
    [string]$IdentityName = "SchnellVPN",
    [string]$Publisher = "CN=A-z-exe",
    [string]$PublisherDisplayName = "A-z-exe",
    [string]$Description = "Open-source Xray-core VPN client for Windows",
    [string]$CertPath = "",
    [string]$CertPassword = ""
)

# Build a Microsoft Store-ready MSIX package around the built SchnellVPN.exe.
#
# For a real Store submission, pass the exact identity shown in Partner Center
# (App identity): -IdentityName, -Publisher and -PublisherDisplayName. The
# Store re-signs packages uploaded through Partner Center, so -CertPath is only
# needed when you want to sideload/test the MSIX locally with a trusted cert.
#
# Example:
#   powershell -File windows\build-msix.ps1 -ExePath windows\dist\SchnellVPN.exe `
#       -Version 1.7.27 -IdentityName "12345A-z-exe.SchnellVPN" `
#       -Publisher "CN=01234567-89ab-cdef-0123-456789abcdef" `
#       -PublisherDisplayName "A-z-exe" -OutputPath dist\SchnellVPN-1.7.27.msix

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot          # repository root
$msixDir = Join-Path $PSScriptRoot "msix"
$template = Join-Path $msixDir "AppxManifest.xml.template"
$assets = Join-Path $msixDir "Assets"

if (-not (Test-Path $ExePath)) { throw "Exe not found: $ExePath" }
if (-not (Test-Path $template)) { throw "Manifest template not found: $template" }
if (-not (Test-Path $assets)) { throw "MSIX assets not found: $assets (run tools/make_msix_assets.py)" }

$exe = (Resolve-Path $ExePath).Path

# 1.7.27 -> 1.7.27.0 (MSIX requires exactly four numeric parts).
$v = $Version.TrimStart("v", "V")
$parts = @($v -split '\.' | Where-Object { $_ -ne '' })
while ($parts.Count -lt 4) { $parts += "0" }
$msixVersion = ($parts[0..3] -join '.')
if ($msixVersion -notmatch '^\d+\.\d+\.\d+\.\d+$') {
    throw "Version '$Version' is not a valid MSIX version"
}

function Find-SdkTool([string]$name) {
    $roots = @()
    if ($env:WindowsSdkVerBinPath) { $roots += $env:WindowsSdkVerBinPath }
    $kits = Join-Path ${env:ProgramFiles(x86)} "Windows Kits\10\bin"
    if (Test-Path $kits) {
        $roots += Get-ChildItem $kits -Directory |
            Sort-Object Name -Descending |
            ForEach-Object { Join-Path $_.FullName "x64" }
    }
    foreach ($r in $roots) {
        $candidate = Join-Path $r $name
        if (Test-Path $candidate) { return $candidate }
    }
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "$name not found. Install the Windows 10/11 SDK (makeappx/makepri)."
}

$makeappx = Find-SdkTool "makeappx.exe"
$makepri = Find-SdkTool "makepri.exe"
$signtool = $null
try { $signtool = Find-SdkTool "signtool.exe" } catch { $signtool = $null }

$stage = Join-Path $env:TEMP ("schnellvpn-msix-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $stage | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $stage "Assets") | Out-Null

try {
    Copy-Item -Path $exe -Destination (Join-Path $stage "SchnellVPN.exe") -Force
    Copy-Item -Path (Join-Path $assets "*.png") -Destination (Join-Path $stage "Assets") -Force

    $manifest = Get-Content -Path $template -Raw -Encoding UTF8
    $manifest = $manifest.Replace("{{IDENTITY_NAME}}", $IdentityName)
    $manifest = $manifest.Replace("{{PUBLISHER}}", $Publisher)
    $manifest = $manifest.Replace("{{PUBLISHER_DISPLAY_NAME}}", $PublisherDisplayName)
    $manifest = $manifest.Replace("{{VERSION}}", $msixVersion)
    $manifest = $manifest.Replace("{{DESCRIPTION}}", $Description)
    if ($manifest -match '\{\{[A-Z_]+\}\}') {
        throw "Unreplaced manifest token: $($Matches[0])"
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $stage "AppxManifest.xml"), $manifest, $utf8NoBom)

    # Generate resources.pri so localized names and tile assets resolve.
    $priconfig = Join-Path $stage "priconfig.xml"
    & $makepri createconfig /cf $priconfig /dq en-US /o | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "makepri createconfig failed ($LASTEXITCODE)" }
    & $makepri new /pr $stage /cf $priconfig /of (Join-Path $stage "resources.pri") /o | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "makepri new failed ($LASTEXITCODE)" }
    Remove-Item -Path $priconfig -Force -ErrorAction SilentlyContinue

    if (-not $OutputPath) {
        $OutputPath = Join-Path $root ("dist\SchnellVPN-" + $v + ".msix")
    }
    $outDir = Split-Path -Parent $OutputPath
    if ($outDir -and -not (Test-Path $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
    if (Test-Path $OutputPath) { Remove-Item -Path $OutputPath -Force }

    & $makeappx pack /d $stage /p $OutputPath /o
    if ($LASTEXITCODE -ne 0) { throw "makeappx pack failed ($LASTEXITCODE)" }

    if ($CertPath) {
        if (-not $signtool) { throw "signtool.exe not found but -CertPath was given" }
        if (-not (Test-Path $CertPath)) { throw "Certificate not found: $CertPath" }
        if ($CertPassword) {
            & $signtool sign /fd SHA256 /f $CertPath /p $CertPassword $OutputPath
        }
        else {
            & $signtool sign /fd SHA256 /f $CertPath $OutputPath
        }
        if ($LASTEXITCODE -ne 0) { throw "signtool sign failed ($LASTEXITCODE)" }
    }
    else {
        Write-Host "No certificate supplied: the MSIX is unsigned (Partner Center re-signs Store submissions)."
    }

    $hash = (Get-FileHash $OutputPath -Algorithm SHA256).Hash.ToLower()
    Write-Host "Built $OutputPath"
    Write-Host "MSIX version: $msixVersion"
    Write-Host "SHA-256: $hash"
}
finally {
    Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue
}
