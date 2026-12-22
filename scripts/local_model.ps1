<#
Starts the optional local model for Tara on this computer only.

  powershell -ExecutionPolicy Bypass -File scripts/local_model.ps1 -CheckOnly
  powershell -ExecutionPolicy Bypass -File scripts/local_model.ps1

Nothing is downloaded before you answer the question. Stop the server with Ctrl+C.
See "Use a model on your own computer" in README.md.
#>
param(
    [int]$Port = 8081,
    [switch]$TriageOnly,            # Turns thinking off for every request. Code analysis then becomes weaker.
    [int]$ContextSize = 0,          # 0 lets llama-server choose, with room for code analysis as the minimum.
    [switch]$CheckOnly,             # Runs the checks, prints the command and stops.
    [string]$Server = 'llama-server'
)
$ErrorActionPreference = 'Stop'
$Model = 'unsloth/Qwen4-35B-A3B-GGUF:UD-Q3_K_XL'
$Alias = 'qwen4-35b-a3b'            # Tara refuses answers from a model with another name.
$WeightsGB = 19.4
$TableGB = 11.5
$SpareGB = 5

function Stop-Setup($Text) {
    Write-Host "STOP: $Text" -ForegroundColor Red
    exit 1
}

function Read-Tool($Arguments) {
    # llama.cpp writes notices to stderr. Windows PowerShell would treat those as failures.
    $ErrorActionPreference = 'Continue'
    (& $exe @Arguments 2>$null) | Out-String
}

if ($Port -lt 1024 -or $Port -gt 65535) { Stop-Setup 'Choose a port between 1024 and 65535.' }

# 1. The server program, new enough to leave the n-gram table on disk.
$found = Get-Command $Server -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $found) {
    Stop-Setup 'llama-server was not found. Install llama.cpp, for example with: winget install ggml.llamacpp'
}
$exe = $found.Source
Write-Host "OK    llama-server: $exe"
$help = Read-Tool @('--help')
foreach ($flag in '--lazy-mode', '--load-mode', '--fit-ctx', '--reasoning ', '--offline') {
    if (-not $help.Contains($flag)) {
        Stop-Setup "This llama.cpp is too old: it has no $($flag.Trim()) option. Update it (winget upgrade ggml.llamacpp) or build the current version."
    }
}
Write-Host 'OK    llama.cpp has the options this model needs'

# 2. Is the model here already?
$cached = (Read-Tool @('--cache-list')).ToLower().Contains($Model.ToLower())
$cache = if ($env:LLAMA_CACHE) { $env:LLAMA_CACHE }
         elseif ($env:HF_HUB_CACHE) { $env:HF_HUB_CACHE }
         elseif ($env:HF_HOME) { Join-Path $env:HF_HOME 'hub' }
         else { Join-Path $env:USERPROFILE '.cache\huggingface\hub' }
$needGB = [math]::Round($WeightsGB + $TableGB, 1)
if ($cached) {
    Write-Host 'OK    the model is already downloaded'
} else {
    $drive = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($cache))
    $freeGB = [math]::Round(([IO.DriveInfo]$drive).AvailableFreeSpace / 1e9, 1)
    if ($freeGB -lt $needGB + $SpareGB) {
        Stop-Setup "Drive $drive has $freeGB GB free. The download needs $needGB GB and some room to spare. Set LLAMA_CACHE to a folder on a larger drive."
    }
    Write-Host "OK    drive $drive has $freeGB GB free"
}

# 3. Memory. The weights are shared between the graphics card and RAM.
$ramGB = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1e9, 1)
$gpuGB = 0
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $sizes = & { $ErrorActionPreference = 'Continue'; nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>$null }
    foreach ($size in $sizes) { if ($size -match '^\s*(\d+)\s*$') { $gpuGB += [int]$Matches[1] * 1048576 / 1e9 } }
    $gpuGB = [math]::Round($gpuGB, 1)
}
if ($ramGB + $gpuGB -lt $WeightsGB + $SpareGB) {
    Stop-Setup "RAM ($ramGB GB) and graphics memory ($gpuGB GB) together are too small for $WeightsGB GB of weights."
}
Write-Host "OK    memory: $ramGB GB RAM, $gpuGB GB graphics"
if ($gpuGB -lt $WeightsGB + 2) {
    Write-Host 'NOTE  the model does not fit on the graphics card. Part of it runs from RAM, which is slower.' -ForegroundColor Yellow
}

# 4. A second program on the port would receive the reports instead.
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
try { $listener.Start(); $listener.Stop() } catch { Stop-Setup "Port $Port is already in use. Close that program or choose -Port." }
Write-Host "OK    port $Port is free"

$options = @('-hf', $Model, '--alias', $Alias, '--host', '127.0.0.1', '--port', "$Port",
             '--load-mode', 'mmap', '--lazy-mode', 'on', '--fit-ctx', '98304')
if ($TriageOnly) { $options += @('--reasoning', 'off') }
if ($ContextSize -gt 0) { $options += @('-c', "$ContextSize") }
if ($cached) { $options += '--offline' }
Write-Host ''
Write-Host "Command: llama-server $($options -join ' ')"
if ($CheckOnly) { exit 0 }

# 5. Ask before a large download.
if (-not $cached) {
    Write-Host ''
    Write-Host "This downloads about $needGB GB from Hugging Face to ${cache}:"
    Write-Host "  $WeightsGB GB of model weights and an n-gram table of $TableGB GB that stays on disk."
    Write-Host '  Model: Qwen4-35B-A3B, Apache-2.0 licence, 3-bit version by Unsloth.'
    if ((Read-Host 'Type yes to download and start') -ne 'yes') {
        Write-Host 'Nothing was downloaded.'
        exit 0
    }
}
Write-Host ''
Write-Host "When the server says it is listening, run in a second window: python -m tara.ai.check local"
$ErrorActionPreference = 'Continue'
& $exe @options
exit $LASTEXITCODE
