# Delegate to the cross-platform Python packager (scripts/package.py),
# which writes forward-slash zip entries with a single top-level folder
# product-sourcing/ so macOS/Linux unpack a proper directory tree.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

$python = $null
foreach ($candidate in @("python", "py")) {
    $found = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($found) { $python = $candidate; break }
}
if (-not $python) {
    Write-Error "python/py interpreter not found; cannot package."
    exit 1
}

& $python (Join-Path $root "scripts\package.py")
exit $LASTEXITCODE