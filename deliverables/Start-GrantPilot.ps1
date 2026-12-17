# Offline by default. Live and recorded replay are mutually exclusive.
[CmdletBinding(DefaultParameterSetName='Offline')]
param(
    [Parameter(ParameterSetName='Replay')][switch]$Replay,
    [Parameter(ParameterSetName='Live')][switch]$Live,
    [ValidateRange(1024,65535)][int]$Port = 8000
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$py = '.\.venv\Scripts\python.exe'
$env:GRANTPILOT_MODE = 'offline'
Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
if ($Live) {
    Remove-Item Env:PYTHON_DOTENV_DISABLED -ErrorAction SilentlyContinue
    $env:GRANTPILOT_MODE = 'live'
    $env:GROQ_MODEL = 'openai/gpt-oss-20b'
    $env:GROQ_API_BASE = 'https://api.groq.com'
} else {
    $env:PYTHON_DOTENV_DISABLED = '1'
    Write-Output 'Offline | Live generation disabled. Recorded turns only with -Replay.'
}
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HOME = (Resolve-Path .cache/huggingface).Path
$env:PYTHONUTF8 = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING = 'false'
$env:LANGSMITH_TRACING_V2 = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:QDRANT_COLLECTION = 'grantpilot_minilm_final_v1'
$env:QDRANT_URL = 'http://127.0.0.1:6333'
foreach ($f in $py,'data/processed/catalog.db','data/raw/cluster5.pdf','data/raw/general_intro.pdf','data/raw/general_annexes.pdf','frontend/dist/index.html') {
    if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "Missing file: $f" }
}
$q = (Invoke-RestMethod "$env:QDRANT_URL/collections/$env:QDRANT_COLLECTION" -TimeoutSec 10).result
if ($q.status -ne 'green' -or $q.points_count -ne 1450 -or $q.config.params.vectors.size -ne 384 -or $q.config.params.vectors.distance -ne 'Cosine') {
    throw 'Check the final Qdrant collection. Do not ingest during the demo.'
}
Write-Output 'Qdrant OK | 1450 x 384 | Cosine'
if ($Replay) {
    $api = "http://127.0.0.1:$Port/api"
    $health = Invoke-RestMethod "$api/health" -TimeoutSec 10
    if (-not $health.catalog -or $health.mcp -ne 'ready') { throw 'Wait for API and MCP warm-up, then retry.' }
    if ((Invoke-RestMethod "$api/calls").count -ne 4) { throw 'Check catalog.' }
    # Windows PowerShell can classify progress on stderr as a native error.
    $ErrorActionPreference = 'Continue'
    Write-Output 'Local retrieval'
    & $py -m grantpilot search 'total indicative budget HORIZON-CL5-2026-09-D4-01' -k 3
    if ($LASTEXITCODE -ne 0) { throw 'Search failed.' }
    Write-Output 'Real MCP and LangGraph | Recorded model turns'
    & $py eval/demo_offline.py
    if ($LASTEXITCODE -ne 0) { throw 'Demo failed.' }
} else {
    Write-Output "Open http://127.0.0.1:$Port/explorer after warm-up. Ctrl+C to stop."
    $ErrorActionPreference = 'Continue'
    & $py -m grantpilot.serve --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw 'Server stopped. Check the port and local configuration.' }
}
