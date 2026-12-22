# PowerShell Controller for Standalone Speed Layer Worker (pure ASCII for Windows PowerShell 5.1)

param(
    [string]$DbPath,
    [string]$ViewDbPath,
    [ValidateRange(5, 3600)]
    [int]$IntervalSec = 45,
    [switch]$Status,
    [switch]$StopAll
)

chcp 65001 >$null
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8NoBom
[Console]::InputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$rootDir = $PSScriptRoot
if ($rootDir) {
    Set-Location -Path $rootDir
} else {
    $rootDir = Get-Location
}

function Get-SpeedWorkerRawProcesses {
    $procs = Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and (
                $_.CommandLine -match 'run_speed_layer\.py' -or
                $_.CommandLine -match 'modules\.eta\.serving\.speed_worker'
            )
        }
    return @($procs)
}

function Get-SpeedWorkerProcesses {
    # On Windows, .venv\Scripts\python.exe spawns a child python.exe with the exact same
    # CommandLine. Deduplicate parent launcher stubs so each real worker counts as 1.
    $raw = Get-SpeedWorkerRawProcesses
    if ($raw.Count -le 1) {
        return $raw
    }
    $parentIds = @{}
    foreach ($p in $raw) {
        if ($null -ne $p.ParentProcessId) {
            $parentIds[[int]$p.ParentProcessId] = $true
        }
    }
    $workers = @($raw | Where-Object { -not $parentIds.ContainsKey([int]$_.ProcessId) })
    if ($workers.Count -eq 0) {
        return $raw
    }
    return $workers
}

function Show-SpeedWorkerProcesses {
    param([array]$Procs)
    $count = $Procs.Count
    Write-Host "[*] So tien trinh Speed Layer dang chay: $count" -ForegroundColor $(if ($count -gt 1) { "Yellow" } elseif ($count -eq 1) { "Green" } else { "DarkGray" })
    if ($count -gt 0) {
        foreach ($p in $Procs) {
            $started = if ($p.CreationDate) { $p.CreationDate.ToString("yyyy-MM-dd HH:mm:ss") } else { "--" }
            Write-Host ("    - PID={0,-6} | started={1} | cmd={2}" -f $p.ProcessId, $started, $p.CommandLine) -ForegroundColor Gray
        }
    }
}

function Stop-AllSpeedWorkers {
    param([array]$Procs)
    $raw = Get-SpeedWorkerRawProcesses
    if ($raw.Count -eq 0) {
        Write-Host "[*] Khong co tien trinh Speed Layer nao dang chay." -ForegroundColor DarkGray
        return
    }
    foreach ($p in $Procs) {
        Write-Host "[*] Dang dung tien trinh Speed Layer PID=$($p.ProcessId)..." -ForegroundColor Yellow
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    foreach ($p in $raw) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 400
    $remaining = Get-SpeedWorkerProcesses
    Write-Host "[+] Da dung xong. So tien trinh Speed Layer con lai: $($remaining.Count)" -ForegroundColor Green
}

Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host " HANOI BUS SPEED LAYER WORKER (Standalone 45s BusMap + TimBus Gap-Filler)" -ForegroundColor Yellow
Write-Host "==========================================================================" -ForegroundColor Cyan

$running = Get-SpeedWorkerProcesses
Show-SpeedWorkerProcesses -Procs $running

if ($Status) {
    exit 0
}

if ($StopAll) {
    Stop-AllSpeedWorkers -Procs $running
    exit 0
}

if ($running.Count -gt 0) {
    Write-Host ""
    Write-Host "[!] Canh bao: Dang co $($running.Count) tien trinh Speed Layer chay tren may." -ForegroundColor Yellow
    Write-Host "    Chay nhieu worker SQLite cung luc se nhan doi request BusMap/TimBus va ghi de poller_health." -ForegroundColor DarkYellow
    Write-Host "    Chon hanh dong:" -ForegroundColor White
    Write-Host "      [K] Tat tat ca tien trinh cu va khoi dong moi" -ForegroundColor Cyan
    Write-Host "      [C] Van khoi dong them tien trinh song song" -ForegroundColor Yellow
    Write-Host "      [Q] Thoat (khong lam gi, mac dinh)" -ForegroundColor Gray
    $choice = (Read-Host "    Lua chon [K/C/Q]").Trim().ToUpperInvariant()
    if ($choice -eq "K") {
        Stop-AllSpeedWorkers -Procs $running
    } elseif ($choice -eq "C") {
        Write-Host "[!] Tiep tuc khoi dong them 1 tien trinh Speed Layer song song..." -ForegroundColor Yellow
    } else {
        Write-Host "[*] Da huy khoi dong. Giu nguyen $($running.Count) tien trinh dang chay." -ForegroundColor DarkGray
        exit 0
    }
}

$workerArgs = @("scripts\run_speed_layer.py", "--interval", "$IntervalSec")
if ($DbPath) {
    $resolvedDb = (Resolve-Path -LiteralPath $DbPath -ErrorAction Stop).Path
    $env:SERVING_DB_PATH = $resolvedDb
    $workerArgs += @("--db-path", $resolvedDb)
} else {
    Remove-Item Env:\SERVING_DB_PATH -ErrorAction SilentlyContinue
}
if ($ViewDbPath) {
    $resolvedView = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ViewDbPath)
    $env:SPEED_VIEW_DB_PATH = $resolvedView
    $workerArgs += @("--view-db", $resolvedView)
} else {
    Remove-Item Env:\SPEED_VIEW_DB_PATH -ErrorAction SilentlyContinue
}
$env:SPEED_VIEW_BACKEND = "sqlite"

$pythonExe = Join-Path $rootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    $pythonExe = "py"
}

Write-Host "[*] Che do doc lap: KHONG khoi dong Serving Layer / FastAPI / Uvicorn." -ForegroundColor Green
Write-Host "[*] Dung -Status de xem tien trinh, -StopAll de tat thu cong." -ForegroundColor DarkGray
Write-Host "[*] Nhan Ctrl+C 1 lan de dung Speed Layer Worker sach se." -ForegroundColor DarkGray
Write-Host "--------------------------------------------------------------------------" -ForegroundColor DarkGray

& $pythonExe @workerArgs
$exitCode = $LASTEXITCODE
if ($exitCode -ne 0 -and $exitCode -ne -1073741510) {
    Write-Host ""
    Write-Host "[!] Speed Layer thoat voi ma loi $exitCode. Nhan phim bat ky de dong..." -ForegroundColor Red
    [void][System.Console]::ReadKey($true)
}
exit 0
