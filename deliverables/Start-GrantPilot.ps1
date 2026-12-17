# Starts GrantPilot (API + built frontend) in one explicit generation mode. Default: Replay (no live inference).
#   -Mode Replay   recorded model turns from the browser; real MCP tools and LangGraph; no provider call
#   -Mode Ollama   local generation on this computer (free); requires the Ollama server and the model tag
#   -Mode Groq     Groq free tier; reads GROQ_API_KEY from .env; rate limits are reported, never bypassed
#   -Replay        terminal check against an API already running (search + offline MCP demo)
#   -Live          same as -Mode Ollama (kept for the earlier guides)
[CmdletBinding()]
param(
    [ValidateSet('Replay','Ollama','Groq')][string]$Mode = 'Replay',
    [switch]$Replay,
    [switch]$Live,
    [string]$Model = 'qwen3:4b-instruct',
    [string]$GroqModel = 'openai/gpt-oss-20b',
    [string]$OllamaUrl = 'http://127.0.0.1:11434',
    [ValidateRange(2048,131072)][int]$Context = 8192,
    [ValidateRange(1,900)][int]$TimeoutSec = 180,
    [ValidateRange(1,65536)][int]$MaxTokens = 768,
    [ValidateRange(1024,65535)][int]$Port = 8000
)
$ErrorActionPreference = 'Stop'
if ($Replay -and $Live) { throw 'Choose -Replay (terminal check) or -Live, not both.' }
if ($Live) { $Mode = 'Ollama' }
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$py = '.\.venv\Scripts\python.exe'
$env:GRANTPILOT_MODE = 'offline'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:GRANTPILOT_PROVIDER = 'disabled'
Remove-Item Env:GROQ_API_KEY,Env:OLLAMA_API_KEY -ErrorAction SilentlyContinue
if ($Mode -eq 'Ollama' -and -not $Replay) {
    $env:GRANTPILOT_MODE = 'live'
    $env:GRANTPILOT_PROVIDER = 'ollama'
    $env:OLLAMA_MODEL = $Model
    $env:OLLAMA_BASE_URL = $OllamaUrl
    $env:OLLAMA_NUM_CTX = "$Context"
    $env:OLLAMA_TIMEOUT = "$TimeoutSec"
    $env:OLLAMA_NUM_PREDICT = "$MaxTokens"
    try { $tags = (Invoke-RestMethod "$OllamaUrl/api/tags" -TimeoutSec 5).models.name } catch { throw "Ollama is not answering at $OllamaUrl. Start Ollama, or use -Mode Replay." }
    if ($tags -notcontains $Model) { throw "Model $Model is not installed. Run: ollama pull $Model (or use -Mode Replay)." }
    Write-Output "Ollama Local | $Model | inference on this computer, only when a question is sent"
} elseif ($Mode -eq 'Groq' -and -not $Replay) {
    # Read only the key line from .env; never print it.
    $line = Get-Content -LiteralPath .env -ErrorAction SilentlyContinue | Where-Object { $_ -match '^\s*GROQ_API_KEY\s*=\s*\S' } | Select-Object -First 1
    if (-not $line) { throw 'GROQ_API_KEY is empty in .env. Use -Mode Ollama or -Mode Replay.' }
    $env:GROQ_API_KEY = ($line -split '=', 2)[1].Trim().Trim('"')
    $env:GRANTPILOT_MODE = 'live'
    $env:GRANTPILOT_PROVIDER = 'groq'
    $env:GROQ_MODEL = $GroqModel
    Write-Output "Groq Live | $GroqModel | free tier only: a 429 is shown to the user, never retried endlessly"
} else {
    Write-Output 'Replay | No live inference. Recorded model turns with real local MCP tools and LangGraph.'
}
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HOME = (Resolve-Path .cache/huggingface).Path
$env:PYTHONUTF8 = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING = 'false'
$env:LANGSMITH_TRACING_V2 = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:QDRANT_URL = 'http://127.0.0.1:6333'
foreach ($f in $py,'data/processed/catalog.db','data/raw/cluster5.pdf','data/raw/general_intro.pdf','data/raw/general_annexes.pdf','frontend/dist/index.html') {
    if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { throw "Missing file: $f" }
}
# The same 1450-passage index carries a different name on some team machines.
$q = $null
foreach ($name in 'grantpilot_minilm_final_v1','grantpilot_minilm_v1') {
    try { $q = (Invoke-RestMethod "$env:QDRANT_URL/collections/$name" -TimeoutSec 10).result; $env:QDRANT_COLLECTION = $name; break } catch { }
}
if (-not $q) { throw 'Qdrant is not running or has no GrantPilot collection. Start Docker Desktop, then: docker compose up -d' }
if ($q.status -ne 'green' -or $q.points_count -ne 1450 -or $q.config.params.vectors.size -ne 384 -or $q.config.params.vectors.distance -ne 'Cosine') {
    throw 'Check the final Qdrant collection. Do not ingest during the demo.'
}
Write-Output "Qdrant OK | $env:QDRANT_COLLECTION | 1450 x 384 | Cosine"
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
    Write-Output "Open http://127.0.0.1:$Port/ after warm-up (about 40 s). Ctrl+C to stop."
    $ErrorActionPreference = 'Continue'
    & $py -m grantpilot.serve --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) { throw 'Server stopped. Check the port and local configuration.' }
}
