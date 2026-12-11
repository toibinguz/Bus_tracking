# Khoi tao PC & phat goi cai dat sang Android ARM64 bang 1 lenh HTTP tam (kem kenh /report nhan phan hoi realtime tu Android).
param(
    [int]$Port = 9090,
    [switch]$SkipBuild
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

foreach ($reqKey in @("PC_A_IP", "PC_B_IP", "ANDROID_IP", "SPEED_NATS_URLS")) {
    if (-not $EnvMap[$reqKey]) {
        Write-Error "Thieu $reqKey trong $EnvFile."
        exit 1
    }
}

$PcIp = $EnvMap["PC_A_IP"]
$AndroidIp = $EnvMap["ANDROID_IP"]
$NatsUrls = $EnvMap["SPEED_NATS_URLS"]

if (-not $NatsUrls.Contains($PcIp) -or -not $NatsUrls.Contains($AndroidIp)) {
    Write-Warning "SPEED_NATS_URLS ($NatsUrls) chua chua du PC_A_IP ($PcIp) va ANDROID_IP ($AndroidIp). Hay kiem tra lai $EnvFile!"
}

foreach ($rel in @("data\serving_bus_system.db", "data\metadata", "data\ground_truth")) {
    if (-not (Test-Path (Join-Path $RepoRoot $rel))) {
        Write-Error "Thieu artifact bat buoc: $rel"
        exit 1
    }
}

$AppImage = if ($EnvMap["SPEED_APP_IMAGE"]) { $EnvMap["SPEED_APP_IMAGE"] } else { "bus-tracking-speed-app:t12-local" }
Write-Host "[1/3] Kiem tra Docker image '$AppImage'..."
docker image inspect $AppImage 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    if ($SkipBuild) {
        Write-Error "Chua co Docker image '$AppImage' va da bat -SkipBuild. Hay bo -SkipBuild hoac build image truoc."
        exit 1
    }
    Write-Host "  Chua co image '$AppImage' -> dang build tu infra/speed/Dockerfile..."
    Push-Location $RepoRoot
    try {
        docker build -f infra/speed/Dockerfile -t $AppImage .
        if ($LASTEXITCODE -ne 0) {
            throw "docker build that bai."
        }
    }
    finally {
        Pop-Location
    }
}
else {
    Write-Host "  [OK] Da co image '$AppImage'."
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
    Write-Host "[2/3] Dang dong goi code + .env + 3 artifact du lieu (~30 MB, chuan hoa LF/no-BOM)..."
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
skip_dirs = {'__pycache__', '.pytest_cache', 'logs', 'data_nats_a', 'data_nats_b', 'data_nats_c', '.venv-android'}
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

    $InitSrc = Join-Path $ExpDir "android_init.sh"
    $InitOut = Join-Path $StageDir "android_init.sh"
    $BootstrapUrl = "http://${PcIp}:${Port}"
    $Content = [System.IO.File]::ReadAllText($InitSrc, [System.Text.Encoding]::UTF8)
    $Content = $Content.TrimStart([char]0xFEFF).Replace("__PC_BOOTSTRAP_URL__", $BootstrapUrl).Replace("`r`n", "`n")
    [System.IO.File]::WriteAllText($InitOut, $Content, [System.Text.UTF8Encoding]::new($false))

    Write-Host ""
    Write-Host "============================================================"
    Write-Host "[3/3] Dang mo HTTP tam tai $BootstrapUrl (GET bundle + POST /report)"
    Write-Host "Tren Termux (Android), chi can go DUNG 1 LENH NAY:"
    Write-Host ""
    Write-Host "  curl -fsSL $BootstrapUrl/android_init.sh | bash"
    Write-Host ""
    Write-Host "Phan hoi tung buoc tu Android se hien truc tiep ben duoi."
    Write-Host "Khi Android bao [DONE], bam Ctrl+C o day de dong HTTP tam."
    Write-Host "============================================================"

    & $PyExe -c @"
import datetime, json, pathlib, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

stage = pathlib.Path(r'$StageDir')

class InitHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        rel = self.path.split('?', 1)[0].lstrip('/')
        if rel not in ('android_init.sh', 'android_bundle.zip'):
            self.send_response(404)
            self.end_headers()
            return
        fp = stage / rel
        if not fp.is_file():
            self.send_response(404)
            self.end_headers()
            return
        data = fp.read_bytes()
        ctype = 'text/x-shellscript; charset=utf-8' if rel.endswith('.sh') else 'application/zip'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        print(f'[{ts}][PC HTTP] Sent {rel} ({len(data)} bytes) -> {self.client_address[0]}', flush=True)

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path != '/report':
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(min(length, 65536))
        try:
            payload = json.loads(raw.decode('utf-8', errors='replace') or '{}')
        except Exception:
            payload = {'message': raw.decode('utf-8', errors='replace')}
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        node = payload.get('node', 'android')
        stage_name = payload.get('stage', 'init')
        level = payload.get('level', 'INFO')
        msg = payload.get('message', '')
        print(f'[{ts}][ANDROID {node}][{stage_name}][{level}] {msg}', flush=True)
        body = b'{"ok":true}\n'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return

srv = ThreadingHTTPServer(('0.0.0.0', $Port), InitHandler)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    print('\nDa dong HTTP khoi tao.', flush=True)
"@
}
finally {
    if (Test-Path $StageDir) {
        Remove-Item -Recurse -Force $StageDir -ErrorAction SilentlyContinue
    }
}
