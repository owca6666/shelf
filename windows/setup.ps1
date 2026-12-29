# Installs, updates or removes Shelf for the current Windows user. No administrator rights needed.
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'
$Source  = Split-Path -Parent $MyInvocation.MyCommand.Path
$Home2   = Join-Path $env:LOCALAPPDATA 'Shelf'
$App     = Join-Path $Home2 'app'
$Venv    = Join-Path $Home2 'python'
$Data    = Join-Path $Home2 'data'
$Links   = @(
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Shelf.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'Shelf.lnk')
)

function Say($text) { Write-Host "  $text" }

# Runs a program and returns its exit code. Its messages never stop this script.
function Invoke-Program([string]$File, [string[]]$Arguments) {
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $File @Arguments | Out-Host; return $LASTEXITCODE }
    finally { $ErrorActionPreference = $old }
}

function Stop-Shelf {
    foreach ($port in 8420..8429) {
        try {
            $r = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/health" -TimeoutSec 1
            if ($r.app -eq 'shelf' -and $r.desktop) {
                Say 'Closing the running copy of Shelf...'
                Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/quit" -Method Post -Headers @{ 'X-Shelf' = '1' } -TimeoutSec 5 | Out-Null
                Start-Sleep -Seconds 6
            }
        } catch { }
    }
}

# The full path of a suitable Python (3.11 to 3.14, 64-bit or ARM64), or $null.
function Find-Python {
    $candidates = @()
    if ($env:SHELF_PYTHON) { $candidates += $env:SHELF_PYTHON }  # to choose one yourself
    foreach ($v in '313', '314', '312', '311') {
        $candidates += Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
        $candidates += Join-Path $env:ProgramFiles "Python$v\python.exe"
    }
    $old = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if (Get-Command py.exe -ErrorAction SilentlyContinue) {
            foreach ($v in '3.13', '3.14', '3.12', '3.11') {
                $found = & py.exe "-$v" -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0 -and $found) { $candidates += "$found".Trim() }
            }
        }
        foreach ($c in $candidates) {
            if (-not (Test-Path -LiteralPath $c)) { continue }
            & $c -c 'import sys, venv, sqlite3; sys.exit(0 if (3,11) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) { return $c }
        }
    } finally { $ErrorActionPreference = $old }
    return $null
}

function Install-Shelf {
    Write-Host ''
    Write-Host 'Installing Shelf' -ForegroundColor Magenta
    $python = Find-Python
    if (-not $python) {
        Say 'Shelf needs Python, which is free. Installing it for you...'
        if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
            Invoke-Program 'winget.exe' @('install', '--id', 'Python.Python.3.13', '--exact', '--source', 'winget', '--scope', 'user',
                '--silent', '--accept-package-agreements', '--accept-source-agreements') | Out-Null
            $python = Find-Python
        }
        if (-not $python) {
            throw "Python could not be installed automatically. Install Python 3.13 from https://www.python.org/downloads/ and then run this again."
        }
    }
    Say "Using $python"

    $builder = Join-Path $Source 'build_web.py'
    if (Test-Path -LiteralPath $builder) {
        if ((Invoke-Program $python @('-I', $builder)) -ne 0) {
            throw 'Could not build the interface. Check your connection to nodejs.org and registry.npmjs.org and run Install Shelf again.'
        }
    }
    Stop-Shelf
    New-Item -ItemType Directory -Force -Path $Home2 | Out-Null

    Say 'Preparing the parts it needs (this takes a minute the first time)...'
    $venvPython = Join-Path $Venv 'Scripts\python.exe'
    $ready = $false
    if (Test-Path -LiteralPath $venvPython) {
        $ready = (Invoke-Program $venvPython @('-c', 'import sys')) -eq 0
    }
    if (-not $ready) {
        if (Test-Path -LiteralPath $Venv) { Remove-Item -LiteralPath $Venv -Recurse -Force }
        if ((Invoke-Program $python @('-m', 'venv', $Venv)) -ne 0) { throw 'Python could not set up a folder for Shelf.' }
    }
    $code = Invoke-Program $venvPython @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '--only-binary', ':all:',
        '-r', (Join-Path $Source 'requirements.txt'))
    if ($code -ne 0) { throw 'The parts Shelf needs could not be downloaded. Check your internet connection and run this again.' }

    Say 'Copying the app...'
    if (Test-Path -LiteralPath $App) { Remove-Item -LiteralPath $App -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $App | Out-Null
    foreach ($item in 'app', 'web', 'shelf_windows.py', 'requirements.txt', 'shelf.ico') {
        Copy-Item -LiteralPath (Join-Path $Source $item) -Destination $App -Recurse -Force
    }

    Say 'Adding shortcuts...'
    $shell = New-Object -ComObject WScript.Shell
    foreach ($path in $Links) {
        $s = $shell.CreateShortcut($path)
        $s.TargetPath = Join-Path $Venv 'Scripts\pythonw.exe'
        $s.Arguments = '"' + (Join-Path $App 'shelf_windows.py') + '"'
        $s.WorkingDirectory = $App
        $s.IconLocation = (Join-Path $App 'shelf.ico') + ',0'
        $s.Description = 'Shelf - book, manga and light novel tracker'
        $s.Save()
    }

    Write-Host ''
    Write-Host 'Done. Shelf is opening now. Next time, use the Shelf icon on your desktop.' -ForegroundColor Green
    Start-Process -FilePath (Join-Path $Venv 'Scripts\pythonw.exe') -ArgumentList ('"' + (Join-Path $App 'shelf_windows.py') + '"') -WorkingDirectory $App
}

function Uninstall-Shelf {
    Write-Host ''
    Write-Host 'Removing Shelf' -ForegroundColor Magenta
    Stop-Shelf
    foreach ($path in @($Links) + @($App, $Venv)) {
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
    }
    Write-Host ''
    Write-Host 'Shelf is removed. Your library was kept, in case you install it again:' -ForegroundColor Green
    Say $Data
    Say 'Delete that folder yourself if you no longer want it.'
}

try {
    if ($Uninstall) { Uninstall-Shelf } else { Install-Shelf }
    exit 0
} catch {
    Write-Host ''
    Write-Host "Something went wrong: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
