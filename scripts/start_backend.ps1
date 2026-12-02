$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "services\backend"
$py = Join-Path $env:LOCALAPPDATA "Python\bin\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
$env:PYTHONPATH = $backend
Set-Location $backend
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8765
