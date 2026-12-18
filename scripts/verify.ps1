# Local pre-push verification (Windows)
#
# Runs the same checks CI runs, but on this machine, so a broken build is
# caught in seconds/minutes instead of after a push and a CI round-trip.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Version 1.7.22
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -SkipAndroid
#   powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -SkipPython
#
# Exit code 0 = green (safe to commit/push). Non-zero = fix before pushing.
#
# Notes:
# - Android unit tests compile the app first, so Kotlin compile errors show up
#   here exactly like the CI "Unit tests" step.
# - The final signed APK/exe/AppImage builds still belong to CI; this gate is
#   for compile + tests, not for packaging.

[CmdletBinding()]
param(
    [string]$Version,
    [switch]$SkipPython,
    [switch]$SkipAndroid
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

$failures = New-Object System.Collections.Generic.List[string]

function Write-Step([string]$text) {
    Write-Host ""
    Write-Host "==> $text" -ForegroundColor Cyan
}

function Resolve-JavaHome {
    if ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME 'bin\java.exe'))) {
        return $env:JAVA_HOME
    }
    $candidates = @()
    foreach ($root in @(
            (Join-Path $env:USERPROFILE 'jdks'),
            'C:\Program Files\Microsoft',
            'C:\Program Files\Java',
            'C:\Program Files\Eclipse Adoptium'
        )) {
        if ($root -and (Test-Path $root)) {
            $candidates += Get-ChildItem $root -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like 'jdk-17*' } |
                Sort-Object Name -Descending |
                Select-Object -ExpandProperty FullName
        }
    }
    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c 'bin\java.exe')) { return $c }
    }
    return $null
}

function Resolve-AndroidSdk {
    foreach ($v in @($env:ANDROID_HOME, $env:ANDROID_SDK_ROOT)) {
        if ($v -and (Test-Path (Join-Path $v 'platforms'))) { return $v }
    }
    $lp = Join-Path $repo 'local.properties'
    if (Test-Path $lp) {
        $line = Get-Content $lp | Where-Object { $_ -match '^\s*sdk\.dir\s*=' } | Select-Object -First 1
        if ($line) {
            $p = ($line -replace '^\s*sdk\.dir\s*=\s*', '').Trim()
            $p = ($p -replace '\\:', ':') -replace '/', '\'
            if (Test-Path (Join-Path $p 'platforms')) { return $p }
        }
    }
    foreach ($p in @(
            (Join-Path $env:USERPROFILE 'android-sdk'),
            (Join-Path $env:LOCALAPPDATA 'Android\Sdk')
        )) {
        if ($p -and (Test-Path (Join-Path $p 'platforms'))) { return $p }
    }
    return $null
}

# --- optional: version sync, same rule as the CI tag check -----------------
if ($Version) {
    Write-Step "Version sync check (v$($Version.TrimStart('v')))"
    $v = $Version.TrimStart('v')
    $initPath = Join-Path $repo 'schnellvpn\__init__.py'
    $gradlePath = Join-Path $repo 'app\build.gradle.kts'
    $initOk = Select-String -Path $initPath -Pattern ('^__version__ = "' + [regex]::Escape($v) + '"$') -Quiet
    $gradleOk = Select-String -Path $gradlePath -Pattern ('versionName = "' + [regex]::Escape($v) + '"') -Quiet
    if (-not $initOk) {
        Write-Host "  [fail] schnellvpn/__init__.py does not report $v" -ForegroundColor Red
        $failures.Add("version sync: schnellvpn/__init__.py")
    }
    if (-not $gradleOk) {
        Write-Host "  [fail] app/build.gradle.kts versionName does not report $v" -ForegroundColor Red
        $failures.Add("version sync: app/build.gradle.kts")
    }
    if ($initOk -and $gradleOk) {
        Write-Host "  [ok] desktop and Android both report $v" -ForegroundColor Green
    }
}

# --- desktop (Python) tests ------------------------------------------------
if (-not $SkipPython) {
    Write-Step "Desktop tests (python -m pytest tests -q)"
    $log = Join-Path $env:TEMP 'verify-pytest.log'
    & python -m pytest tests -q *> $log
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        Write-Host ("  [fail] pytest (exit {0})" -f $code) -ForegroundColor Red
        Get-Content $log -Tail 40 | ForEach-Object { Write-Host "         $_" }
        $failures.Add("pytest: tests/")
    }
    else {
        $summary = (Get-Content $log -Tail 1).Trim()
        Write-Host ("  [ok]   {0}" -f $summary) -ForegroundColor Green
    }
}

# --- Android unit tests (also compiles the app) ----------------------------
if (-not $SkipAndroid) {
    Write-Step "Android unit tests (gradlew testDebugUnitTest)"

    $javaHome = Resolve-JavaHome
    if (-not $javaHome) {
        Write-Host "  [fail] JDK 17 not found. Set JAVA_HOME or install a JDK 17." -ForegroundColor Red
        $failures.Add("android: JDK 17 not found")
    }
    else {
        $env:JAVA_HOME = $javaHome
        $env:Path = (Join-Path $javaHome 'bin') + ';' + $env:Path
        Write-Host "  JAVA_HOME=$javaHome" -ForegroundColor DarkGray
    }

    $sdk = Resolve-AndroidSdk
    if (-not $sdk) {
        Write-Host "  [fail] Android SDK not found. Set ANDROID_HOME or create local.properties." -ForegroundColor Red
        $failures.Add("android: Android SDK not found")
    }
    else {
        $env:ANDROID_HOME = $sdk
        $env:ANDROID_SDK_ROOT = $sdk
        $lp = Join-Path $repo 'local.properties'
        if (-not (Test-Path $lp)) {
            Set-Content -Path $lp -Value ("sdk.dir=" + ($sdk -replace '\\', '/') -replace ':', '\:') -Encoding ASCII
        }
        Write-Host "  ANDROID_HOME=$sdk" -ForegroundColor DarkGray
    }

    if ($javaHome -and $sdk) {
        $log = Join-Path $env:TEMP 'verify-gradle.log'
        # Two flavors (github = direct APK, play = Google Play build), both
        # share the same unit tests; run them for every flavor.
        & (Join-Path $repo 'gradlew.bat') testGithubDebugUnitTest testPlayDebugUnitTest --console=plain *> $log
        $code = $LASTEXITCODE
        if ($code -ne 0) {
            Write-Host ("  [fail] gradlew testGithubDebugUnitTest testPlayDebugUnitTest (exit {0})" -f $code) -ForegroundColor Red
            Get-Content $log -Tail 40 | ForEach-Object { Write-Host "         $_" }
            $failures.Add("android: testGithubDebugUnitTest testPlayDebugUnitTest")
        }
        else {
            $line = Get-Content $log | Select-String -Pattern 'BUILD SUCCESSFUL' | Select-Object -Last 1
            Write-Host ("  [ok]   {0}" -f $line.Line.Trim()) -ForegroundColor Green
        }
    }
}

# --- summary ---------------------------------------------------------------
Write-Host ""
if ($failures.Count -gt 0) {
    Write-Host "LOCAL VERIFY FAILED ($($failures.Count) problem(s)) - do NOT push yet:" -ForegroundColor Red
    $failures | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}

Write-Host "LOCAL VERIFY PASSED - safe to commit and push." -ForegroundColor Green
exit 0
