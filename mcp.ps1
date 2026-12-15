# Optional stdio server. Start only for a Risk of Rain 2 task.
# No registration, background service, or always-on server is installed.
$ErrorActionPreference = 'Stop'
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Run forge.cmd setup before starting the optional MCP adapter.' }
# -P: the caller's current folder can never shadow the forge package.
& $pythonPath -P (Join-Path $PSScriptRoot 'forge_mcp.py')
exit $LASTEXITCODE
