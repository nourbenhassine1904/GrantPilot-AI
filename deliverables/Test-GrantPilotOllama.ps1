# Run from the repository on the machine selected for local generation.
[CmdletBinding()]
param(
    [ValidateSet('smoke','tools','pilot','full')][string]$Stage='smoke',
    [ValidatePattern('^[A-Za-z0-9_-]{1,60}$')][string]$RunId='qwen-local',
    [string]$Model='qwen3:4b-instruct',
    [string]$OllamaUrl='http://127.0.0.1:11434',
    [ValidateRange(2048,131072)][int]$Context=8192,
    [ValidateRange(1,900)][int]$TimeoutSec=180,
    [ValidateRange(1,65536)][int]$MaxTokens=768,
    [switch]$Run
)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$py='.\.venv\Scripts\python.exe'
$env:PYTHONUTF8='1'
$env:PYTHON_DOTENV_DISABLED='1'
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
$env:OLLAMA_MODEL=$Model
$env:OLLAMA_BASE_URL=$OllamaUrl
$env:OLLAMA_NUM_CTX="$Context"
$env:OLLAMA_TIMEOUT="$TimeoutSec"
$env:OLLAMA_NUM_PREDICT="$MaxTokens"
$arguments=@('eval/ollama_benchmark.py','--stage',$Stage,'--run-id',$RunId)
if ($Run) {
    foreach ($path in 'data/processed/catalog.db','data/raw/cluster5.pdf','data/raw/general_annexes.pdf','data/raw/general_intro.pdf','.cache/huggingface/hub') {
        if (-not (Test-Path -LiteralPath $path)) { throw "Missing $path. Restore the prepared data first." }
    }
    $q=$null
    foreach ($name in 'grantpilot_minilm_final_v1','grantpilot_minilm_v1') {
        try { $q=(Invoke-RestMethod "http://127.0.0.1:6333/collections/$name" -TimeoutSec 8).result; $env:QDRANT_COLLECTION=$name; break } catch { }
    }
    if (-not $q) { throw 'No GrantPilot Qdrant collection. Start Docker Desktop and docker compose up -d.' }
    if ($q.status -ne 'green' -or $q.points_count -ne 1450 -or $q.config.params.vectors.size -ne 384 -or $q.config.params.vectors.distance -ne 'Cosine') {
        throw 'Unexpected collection. Do not re-ingest.'
    }
    $env:GP_CPU=((Get-CimInstance Win32_Processor).Name -join ', ')
    $env:GP_RAM=(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
    $env:GP_GPU=((Get-CimInstance Win32_VideoController).Name -join ', ')
    Write-Output "Real Ollama inference requested for $Stage on this computer."
    $arguments += '--run'
}
& $py @arguments
if ($LASTEXITCODE) { throw 'Evaluation incomplete or checks failed. Inspect the run directory.' }
