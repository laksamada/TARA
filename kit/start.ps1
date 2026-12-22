<#
.SYNOPSIS
Starts Tara and three sample sites on this computer.
.DESCRIPTION
Prepares Python and the two front ends only when something is missing or changed. After that it needs no internet.
Run it with: powershell -ExecutionPolicy Bypass -File kit\start.ps1
.PARAMETER Reset
Deletes var\kit first: accounts, reports, sample repositories and logs of the kit. Nothing else is touched.
#>
param([switch]$Reset)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'

function Stop-Kit([string]$Message) {
    Write-Host ''
    Write-Host "  $Message" -ForegroundColor Red
    Write-Host ''
    exit 1
}

function Test-Tool([string]$Name) { $null -ne (Get-Command $Name -ErrorAction SilentlyContinue) }

function Get-Newest([string[]]$Paths) {
    $files = foreach ($path in $Paths) {
        if (Test-Path -LiteralPath $path) { Get-ChildItem -LiteralPath $path -Recurse -File }
    }
    ($files | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1).LastWriteTimeUtc
}

function Update-FrontEnd([string]$Name, [string]$Result, [string[]]$Sources) {
    $folder = Join-Path $root $Name
    $lock = Join-Path $folder 'package-lock.json'
    $Sources = @($Sources | ForEach-Object { Join-Path $root $_ }) + $lock
    $made = Join-Path $folder "dist\$Result"
    if ((Test-Path -LiteralPath $made) -and ((Get-Item -LiteralPath $made).LastWriteTimeUtc -ge (Get-Newest $Sources))) { return }
    if (-not (Test-Tool 'npm.cmd')) { Stop-Kit 'Node.js 24 belum terpasang. Pasang dari https://nodejs.org, lalu jalankan lagi.' }
    $installed = Join-Path $folder 'node_modules\.package-lock.json'
    if (-not (Test-Path -LiteralPath $installed) -or
        (Get-Item -LiteralPath $installed).LastWriteTimeUtc -lt (Get-Item -LiteralPath $lock).LastWriteTimeUtc) {
        Write-Host "  Memasang paket untuk $Name..."
        & npm.cmd --prefix $folder ci --no-audit --no-fund --loglevel=error
        if ($LASTEXITCODE -ne 0) { Stop-Kit "Paket untuk $Name gagal dipasang. Periksa koneksi internet, lalu jalankan lagi." }
    }
    Write-Host "  Membangun $Name..."
    & npm.cmd --prefix $folder run build --silent | Out-Null
    if ($LASTEXITCODE -ne 0) { Stop-Kit "Build $Name gagal. Jalankan npm.cmd --prefix $Name run build untuk melihat sebabnya." }
}

if (-not (Test-Tool 'git')) { Stop-Kit 'Git belum terpasang. Pasang dari https://git-scm.com, lalu jalankan lagi.' }

if (-not (Test-Path -LiteralPath $python)) {
    Write-Host '  Menyiapkan Python...'
    if (Test-Tool 'py') { & py -3.12 -m venv (Join-Path $root '.venv') }
    elseif (Test-Tool 'python') { & python -m venv (Join-Path $root '.venv') }
    if (-not (Test-Path -LiteralPath $python)) { Stop-Kit 'Python 3.12 belum terpasang. Pasang dari https://python.org, lalu jalankan lagi.' }
}
& $python -c 'import sys; sys.exit(sys.version_info < (3, 12))'
if ($LASTEXITCODE -ne 0) { Stop-Kit 'Folder .venv memakai Python lama. Hapus folder itu, pasang Python 3.12, lalu jalankan lagi.' }

# pip runs again only when the list of packages changed.
$wanted = (Get-FileHash -LiteralPath (Join-Path $root 'requirements.txt')).Hash
$stamp = Join-Path $root '.venv\tara-kit.txt'
if (-not (Test-Path -LiteralPath $stamp) -or ((Get-Content -LiteralPath $stamp -TotalCount 1) -ne $wanted)) {
    Write-Host '  Memasang paket Python...'
    & $python -m pip install --disable-pip-version-check --quiet --requirement (Join-Path $root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { Stop-Kit 'Paket Python gagal dipasang. Periksa koneksi internet, lalu jalankan lagi.' }
    Set-Content -LiteralPath $stamp -Value $wanted -Encoding Ascii
}

Update-FrontEnd 'hub' 'index.html' @('hub\src', 'hub\public', 'hub\index.html', 'hub\vite.config.ts', 'storefront\lib')
Update-FrontEnd 'widget' 'assets.json' @('widget\src', 'widget\build.mjs')

$options = @(Join-Path $PSScriptRoot 'run.py')
if ($Reset) { $options += '--reset' }
& $python -X utf8 @options
exit $LASTEXITCODE
