# Chay tren PC Windows de dong goi code + .env + 3 artifact nho (~30 MB) va mo HTTP tam cho Termux tai ve bang 1 lenh.
param(
    [int]$Port = 9090
)

$ErrorActionPreference = "Stop"

$ExpDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ExpDir "..\..")).Path
$EnvFile = Join-Path $ExpDir ".env"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Thieu $EnvFile. Hay copy experiments\speed_lan_arm64\env.example thanh .env va dien IP LAN + mat khau truoc."
    exit 1
}

$EnvMap = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $k, $v = $line.Split("=", 2)
        $EnvMap[$k.Trim()] = $v.Trim()
    }
}

$PcIp = $EnvMap["PC_A_IP"]
if (-not $PcIp) {
    Write-Error "Thieu PC_A_IP trong $EnvFile."
    exit 1
}

foreach ($rel in @("data\serving_bus_system.db", "data\metadata", "data\ground_truth")) {
    if (-not (Test-Path (Join-Path $RepoRoot $rel))) {
        Write-Error "Thieu artifact bat buoc: $rel"
        exit 1
    }
}

$PyExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyExe = "python"
}

$StageDir = Join-Path $env:TEMP "speed_android_bundle"
if (Test-Path $StageDir) {
    Remove-Item -Recurse -Force $StageDir
}
New-Item -ItemType Directory -Path $StageDir | Out-Null

try {
    $ZipPath = Join-Path $StageDir "android_bundle.zip"
    Write-Host "[1/2] Dang nen code + .env + 3 artifact (~30 MB)..."
    & $PyExe -c @"
import os, zipfile
from pathlib import Path

repo = Path(r'$RepoRoot')
zip_path = Path(r'$ZipPath')
include_paths = [
    'config',
    'modules',
    'scripts',
    'requirements-speed-runtime.txt',
    'infra/speed/nats/common.conf',
    'experiments/speed_lan_arm64',
    'data/serving_bus_system.db',
    'data/metadata',
    'data/ground_truth',
]
skip_dirs = {'__pycache__', '.pytest_cache', 'logs', 'data_nats_b', 'data_nats_a', 'data_nats_c', '.venv-android'}
text_exts = {'.sh', '.conf', '.txt', '.py', '.json', '.yml', '.yaml', '.md', '.example'}
text_names = {'.env'}

def write_entry(zf, fp: Path, arc: str) -> None:
    if fp.suffix.lower() in text_exts or fp.name in text_names:
        data = fp.read_bytes()
        if data.startswith(b'\xef\xbb\xbf'):
            data = data[3:]
        data = data.replace(b'\r\n', b'\n')
        zf.writestr(arc, data)
    else:
        zf.write(fp, arc)

with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
    for rel in include_paths:
        target = repo / rel
        if target.is_file():
            write_entry(zf, target, rel)
            continue
        for root, dirs, files in os.walk(target):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fn in files:
                if fn.endswith(('.pyc', '.pyo')):
                    continue
                fp = Path(root) / fn
                arc = fp.relative_to(repo).as_posix()
                write_entry(zf, fp, arc)
print(f'Created {zip_path} ({zip_path.stat().st_size / (1024*1024):.1f} MB)')
"@
    if ($LASTEXITCODE -ne 0) {
        throw "Nen android_bundle.zip that bai."
    }

    $BootstrapSrc = Join-Path $ExpDir "android\bootstrap.sh"
    $BootstrapOut = Join-Path $StageDir "bootstrap.sh"
    $BootstrapUrl = "http://${PcIp}:${Port}"
    $Content = [System.IO.File]::ReadAllText($BootstrapSrc, [System.Text.Encoding]::UTF8)
    $Content = $Content.TrimStart([char]0xFEFF).Replace("__PC_BOOTSTRAP_URL__", $BootstrapUrl).Replace("`r`n", "`n")
    [System.IO.File]::WriteAllText($BootstrapOut, $Content, [System.Text.UTF8Encoding]::new($false))

    Write-Host ""
    Write-Host "============================================================"
    Write-Host "[2/2] Dang mo HTTP tam tai $BootstrapUrl"
    Write-Host "Tren Termux (Android), chi can go DUNG 1 LENH NAY:"
    Write-Host ""
    Write-Host "  curl -fsSL $BootstrapUrl/bootstrap.sh | bash"
    Write-Host ""
    Write-Host "Sau khi Android bao [HOAN TAT CAI DAT ANDROID], bam Ctrl+C o day."
    Write-Host "============================================================"

    & $PyExe -m http.server $Port --bind 0.0.0.0 --directory $StageDir
}
finally {
    if (Test-Path $StageDir) {
        Remove-Item -Recurse -Force $StageDir -ErrorAction SilentlyContinue
    }
}
