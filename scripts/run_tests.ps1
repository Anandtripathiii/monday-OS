$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "services\backend"
$py = Join-Path $env:LOCALAPPDATA "Python\bin\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$env:PYTHONPATH = $backend
& $py -m pytest (Join-Path $root "tests") -v
