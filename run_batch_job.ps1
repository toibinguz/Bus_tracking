# PowerShell Wrapper & Weekly Scheduler for Canonical Batch Pipeline (pure ASCII for Windows PowerShell 5.1)
# Calls ONE canonical entrypoint: scripts\batch.py run ... --sync-hf
# Does not alter any core Batch/ML/HMM logic.

param(
    [string]$DataRoot = "data",
    [ValidateRange(1, 90)]
    [int]$FitDays = 14,
    [ValidateRange(1, 180)]
    [int]$TrainDays = 18,
    [ValidateRange(0, 30)]
    [int]$ValidDays = 2,
    [ValidateRange(1, 30)]
    [int]$TestDays = 7,
    [switch]$NoValid,
    [string]$EndDate,
    [ValidateRange(1, 200)]
    [int]$MinBusFilesPerDay = 40,
    [ValidateRange(1, 16)]
    [int]$Workers = 4,
    [ValidateRange(10, 10000)]
    [int]$TrainRounds = 3000,
    [ValidateRange(2, 12)]
    [int]$TrainMaxDepth = 6,
    [ValidateSet("cuda", "cpu")]
    [string]$TrainDevice = "cuda",
    [switch]$DryRun,
    [switch]$PlanOnly,
    [switch]$InstallSchedule,
    [switch]$RemoveSchedule,
    [switch]$ScheduleStatus,
    [string]$TaskName = "HanoiBus-WeeklyBatchJob",
    [ValidateSet("SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT")]
    [string]$ScheduleDay = "SUN",
    [ValidatePattern("^\d{2}:\d{2}$")]
    [string]$ScheduleTime = "02:00"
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

# 1. Windows Task Scheduler management modes
if ($ScheduleStatus) {
    Write-Host "[*] Kiem tra lich chay Windows Task Scheduler: $TaskName" -ForegroundColor Cyan
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    $schOut = & schtasks.exe /Query /TN $TaskName /V /FO LIST 2>&1
    $schExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($schExit -ne 0) {
        Write-Host "[*] Chua co lich Task Scheduler '$TaskName'." -ForegroundColor DarkGray
    } else {
        $schOut | ForEach-Object { Write-Host "$_" -ForegroundColor Gray }
    }
    exit 0
}

if ($RemoveSchedule) {
    Write-Host "[*] Dang go lich Task Scheduler: $TaskName" -ForegroundColor Yellow
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    $schOut = & schtasks.exe /Delete /TN $TaskName /F 2>&1
    $schExit = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($schExit -eq 0) {
        Write-Host "[+] Da go lich Task Scheduler '$TaskName'." -ForegroundColor Green
    } else {
        Write-Host "[*] Khong tim thay hoac khong the go lich '$TaskName' (exit=$schExit)." -ForegroundColor DarkGray
    }
    exit $schExit
}

if ($InstallSchedule) {
    $scriptPath = Join-Path $rootDir "run_batch_job.ps1"
    $extra = @("-DataRoot", "`"$DataRoot`"", "-FitDays", "$FitDays", "-TrainDays", "$TrainDays", "-ValidDays", "$ValidDays", "-TestDays", "$TestDays", "-Workers", "$Workers", "-TrainRounds", "$TrainRounds", "-TrainMaxDepth", "$TrainMaxDepth", "-TrainDevice", "$TrainDevice")
    if ($NoValid) { $extra += "-NoValid" }
    if ($DryRun) { $extra += "-DryRun" }
    $taskCmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" $($extra -join ' ')"
    Write-Host "[*] Dang dang ky lich chay hang tuan: $TaskName ($ScheduleDay $ScheduleTime)" -ForegroundColor Cyan
    Write-Host "    Command: $taskCmd" -ForegroundColor Gray
    & schtasks.exe /Create /TN $TaskName /TR $taskCmd /SC WEEKLY /D $ScheduleDay /ST $ScheduleTime /F
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[+] Da dang ky lich thanh cong. Dung -ScheduleStatus de kiem tra, -RemoveSchedule de go." -ForegroundColor Green
    } else {
        Write-Host "[!] Dang ky lich that bai (ma loi $LASTEXITCODE). Thu mo PowerShell bang quyen phu hop." -ForegroundColor Red
    }
    exit $LASTEXITCODE
}

# 2. Locate Python executable
$pythonExe = Join-Path $rootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    $pythonExe = "py"
}

$targetEndDate = if ($EndDate) { $EndDate } else { (Get-Date).AddDays(-1).ToString("yyyy-MM-dd") }
$effectiveValidDays = if ($NoValid) { 0 } else { $ValidDays }
if (-not $NoValid -and $effectiveValidDays -lt 1) {
    Write-Host "[!] ValidDays phai >= 1 (hoac bat co -NoValid de gom sang train)." -ForegroundColor Red
    exit 2
}

Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host " HANOI BUS BATCH LAYER JOB WRAPPER (HF Sync -> Silver -> Gold -> ML)" -ForegroundColor Yellow
Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host "[*] Cau hinh: fit=${FitDays}d | train=${TrainDays}d | valid=${effectiveValidDays}d | test=${TestDays}d | NoValid=$($NoValid.IsPresent) | EndDate<=$targetEndDate" -ForegroundColor Green

# 3. Resolve latest complete causal date window from Hugging Face (read-only metadata query)
$pyResolve = @"
from collections import Counter
import json, sys
from huggingface_hub import HfApi
from config.system_config import HF_DATASET_ID, get_hf_token

end_date = sys.argv[1]
min_files = int(sys.argv[2])
fit_n = int(sys.argv[3])
train_n = int(sys.argv[4])
valid_n = int(sys.argv[5])
test_n = int(sys.argv[6])

api = HfApi(token=get_hf_token())
files = api.list_repo_files(HF_DATASET_ID, repo_type='dataset')
bus_counts = Counter()
inc_counts = Counter()
for f in files:
    parts = f.split('/')
    if len(parts) == 4 and parts[0] == 'raw_data' and parts[3].endswith('.jsonl'):
        day, cat = parts[1], parts[2]
        if day <= end_date:
            if cat == 'bus':
                bus_counts[day] += 1
            elif cat == 'incidents':
                inc_counts[day] += 1

complete = sorted(d for d, cnt in bus_counts.items() if cnt >= min_files and inc_counts.get(d, 0) > 0)
need = fit_n + train_n + valid_n + test_n
if len(complete) < need:
    raise SystemExit(f'Insufficient complete HF days <= {end_date}: need {need}, found {len(complete)} (min_files={min_files})')

picked = complete[-need:]
fit_slice = picked[:fit_n]
train_slice = picked[fit_n:fit_n + train_n]
valid_slice = picked[fit_n + train_n:fit_n + train_n + valid_n]
test_slice = picked[fit_n + train_n + valid_n:]

out = {
    'dataset': HF_DATASET_ID,
    'complete_days_available': len(complete),
    'selected_complete_days': len(picked),
    'fit_start': fit_slice[0],
    'fit_end': fit_slice[-1],
    'train_start': train_slice[0],
    'train_end': train_slice[-1],
    'valid_start': valid_slice[0] if valid_slice else None,
    'valid_end': valid_slice[-1] if valid_slice else None,
    'test_start': test_slice[0],
    'test_end': test_slice[-1],
}
print(json.dumps(out))
"@

$resolveOut = & $pythonExe -c $pyResolve $targetEndDate $MinBusFilesPerDay $FitDays $TrainDays $effectiveValidDays $TestDays 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Khong tinh duoc cua so ngay tu Hugging Face:" -ForegroundColor Red
    Write-Host ($resolveOut | Out-String) -ForegroundColor Red
    exit 1
}
$win = ($resolveOut | Select-Object -Last 1) | ConvertFrom-Json

Write-Host "[*] Cua so nhan qua da chon ($($win.selected_complete_days)/$($win.complete_days_available) ngay du tren HF):" -ForegroundColor Cyan
Write-Host "    Fit   : $($win.fit_start) .. $($win.fit_end)" -ForegroundColor White
Write-Host "    Train : $($win.train_start) .. $($win.train_end)" -ForegroundColor White
if (-not $NoValid) {
    Write-Host "    Valid : $($win.valid_start) .. $($win.valid_end)" -ForegroundColor White
} else {
    Write-Host "    Valid : DISABLED (--no-valid)" -ForegroundColor Yellow
}
Write-Host "    Test  : $($win.test_start) .. $($win.test_end)" -ForegroundColor White

# 4. Build ONE canonical scripts\batch.py run command
$batchArgs = @(
    "scripts\batch.py", "run",
    "--data-root", $DataRoot,
    "--mode", "local",
    "--release-mode", "full_ml",
    "--fit-start", $win.fit_start,
    "--fit-end", $win.fit_end,
    "--train-start", $win.train_start,
    "--train-end", $win.train_end,
    "--test-start", $win.test_start,
    "--test-end", $win.test_end,
    "--sync-hf",
    "--workers", "$Workers",
    "--train-rounds", "$TrainRounds",
    "--train-max-depth", "$TrainMaxDepth",
    "--train-device", $TrainDevice
)
if ($NoValid) {
    $batchArgs += "--no-valid"
} else {
    $batchArgs += @("--valid-start", $win.valid_start, "--valid-end", $win.valid_end)
}
if ($DryRun) {
    $batchArgs += @("--no-publish", "--no-prune")
} else {
    $batchArgs += "--prune-raw"
}

Write-Host "[*] Lenh Batch chuan:" -ForegroundColor DarkGray
Write-Host "    $pythonExe $($batchArgs -join ' ')" -ForegroundColor Gray

if ($PlanOnly) {
    Write-Host "[+] Che do -PlanOnly: khong thuc thi batch job." -ForegroundColor Green
    exit 0
}

# 5. Acquire OS-level exclusive file lock so 2 GPU batch jobs never overlap
$logsDir = Join-Path (Join-Path $rootDir $DataRoot) "logs"
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$lockPath = Join-Path $logsDir "batch_job.lock"
$lockStream = $null
try {
    $lockStream = [System.IO.File]::Open(
        $lockPath,
        [System.IO.FileMode]::OpenOrCreate,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None
    )
    $lockStream.SetLength(0)
    $metaBytes = [System.Text.Encoding]::UTF8.GetBytes("pid=$PID started=$(Get-Date -Format o)`n")
    $lockStream.Write($metaBytes, 0, $metaBytes.Length)
    $lockStream.Flush()
} catch {
    Write-Host "[!] Mot tien trinh Batch Job khac dang giu lock ($lockPath). Huy chay trung lap." -ForegroundColor Red
    exit 2
}

try {
    Write-Host "--------------------------------------------------------------------------" -ForegroundColor DarkGray
    & $pythonExe @batchArgs
    $exitCode = $LASTEXITCODE
    if ($exitCode -eq 0) {
        Write-Host "[+] Batch Job hoan tat thanh cong (exit=0)." -ForegroundColor Green
    } else {
        Write-Host "[!] Batch Job that bai voi ma loi $exitCode." -ForegroundColor Red
    }
    exit $exitCode
} finally {
    if ($lockStream -ne $null) {
        $lockStream.Dispose()
    }
}
