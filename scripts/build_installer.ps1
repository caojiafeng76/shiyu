<#
.SYNOPSIS
    一键构建 拾语 Shiyu：PyInstaller 打包 exe + makensis 打包 NSIS 安装包。

.PARAMETER SkipPyInstaller
    跳过 exe 重建，仅重新打包安装包（要求 dist\shiyu.exe 已存在）。
.PARAMETER SkipNSIS
    仅构建 exe，不打包安装包。

产物:
    dist\shiyu.exe                     — 单文件程序
    dist\shiyu_setup_<VERSION>.exe     — NSIS 安装包

前置:
    - Python 3.12+（建议用项目 .venv，已安装 requirements-dev.txt）
    - NSIS 3.x（winget install NSIS.NSIS，或 https://nsis.sourceforge.io）
#>
[CmdletBinding()]
param(
    [switch]$SkipPyInstaller,
    [switch]$SkipNSIS
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  拾语 Shiyu 安装包构建" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# ---------------------------------------------------------------------------
# 1. 读取版本号（单一来源: VERSION 文件）
# ---------------------------------------------------------------------------
$VersionFile = Join-Path $ProjectRoot "VERSION"
if (-not (Test-Path $VersionFile)) {
    Write-Host "[ERROR] 未找到 VERSION 文件: $VersionFile" -ForegroundColor Red
    exit 1
}
$Version = (Get-Content $VersionFile -Encoding UTF8).Trim()
if ($Version -notmatch '^\d+\.\d+\.\d+$') {
    Write-Host "[ERROR] VERSION 文件格式无效，需要 X.Y.Z: '$Version'" -ForegroundColor Red
    exit 1
}
Write-Host "[INFO] 版本: $Version" -ForegroundColor Green

# ---------------------------------------------------------------------------
# 2. 前置检查
# ---------------------------------------------------------------------------
$pyinstaller = Get-Command pyinstaller -ErrorAction SilentlyContinue
if (-not $pyinstaller) {
    Write-Host "[ERROR] 未找到 pyinstaller，请激活虚拟环境并安装依赖" -ForegroundColor Red
    Write-Host "        .\.venv\Scripts\Activate.ps1" -ForegroundColor Red
    Write-Host "        pip install -r requirements-dev.txt" -ForegroundColor Red
    exit 1
}

$makensis = Get-Command makensis -ErrorAction SilentlyContinue
if (-not $makensis) {
    Write-Host "[ERROR] 未找到 makensis，请安装 NSIS 并添加到 PATH" -ForegroundColor Red
    Write-Host "        下载: https://nsis.sourceforge.io/Download" -ForegroundColor Red
    Write-Host "        或 winget install NSIS.NSIS" -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------------------
# 3. 构建 exe（shiyu.spec 内置从 VERSION 读取版本号）
# ---------------------------------------------------------------------------
if (-not $SkipPyInstaller) {
    Write-Host "[INFO] 运行 PyInstaller ..." -ForegroundColor Yellow
    Push-Location $ProjectRoot
    try {
        pyinstaller shiyu.spec --clean --noconfirm
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] PyInstaller 构建失败 (exit code: $LASTEXITCODE)" -ForegroundColor Red
            exit 1
        }
    }
    finally {
        Pop-Location
    }
    Write-Host "[OK] PyInstaller 构建完成" -ForegroundColor Green
}
else {
    Write-Host "[SKIP] 跳过 PyInstaller 构建" -ForegroundColor DarkYellow
}

# ---------------------------------------------------------------------------
# 4. 验证产物
# ---------------------------------------------------------------------------
$ExePath = Join-Path $ProjectRoot "dist\shiyu.exe"
if (-not (Test-Path $ExePath)) {
    Write-Host "[ERROR] 未找到 dist\shiyu.exe，请先构建 exe（或去掉 -SkipPyInstaller）" -ForegroundColor Red
    exit 1
}
$exeSizeMB = [math]::Round((Get-Item $ExePath).Length / 1MB, 1)
Write-Host "[INFO] shiyu.exe: $exeSizeMB MB" -ForegroundColor Green

# ---------------------------------------------------------------------------
# 5. 构建 NSIS 安装包
# ---------------------------------------------------------------------------
if (-not $SkipNSIS) {
    $NsiPath = Join-Path $ProjectRoot "installer\installer.nsi"
    if (-not (Test-Path $NsiPath)) {
        Write-Host "[ERROR] 未找到 NSIS 脚本: $NsiPath" -ForegroundColor Red
        exit 1
    }

    Write-Host "[INFO] 运行 makensis ..." -ForegroundColor Yellow

    # 确保 NSIS 脚本为 UTF-8 BOM（makensis 需要 BOM 识别中文）
    $nsiContent = Get-Content $NsiPath -Encoding UTF8 -Raw
    $utf8BOM = New-Object System.Text.UTF8Encoding $true
    [System.IO.File]::WriteAllText($NsiPath, $nsiContent, $utf8BOM)

    Push-Location (Join-Path $ProjectRoot "installer")
    try {
        $result = & makensis /DVERSION=$Version /DBUILD_DIR="..\dist" installer.nsi 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] NSIS 构建失败 (exit code: $LASTEXITCODE)" -ForegroundColor Red
            Write-Host $result
            exit 1
        }
    }
    finally {
        Pop-Location
    }
    Write-Host "[OK] NSIS 构建完成" -ForegroundColor Green
}
else {
    Write-Host "[SKIP] 跳过 NSIS 构建" -ForegroundColor DarkYellow
}

# ---------------------------------------------------------------------------
# 6. 完成
# ---------------------------------------------------------------------------
$SetupPath = Join-Path $ProjectRoot "dist\shiyu_setup_$Version.exe"
if (-not $SkipNSIS -and !(Test-Path $SetupPath)) { throw "未找到安装包 $SetupPath" }
if (-not $SkipNSIS) {
    $setupSizeMB = [math]::Round((Get-Item $SetupPath).Length / 1MB, 1)
    Write-Host ""
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "  构建成功!" -ForegroundColor Green
    Write-Host "========================================" -ForegroundColor Cyan
    Write-Host "  程序:     dist\shiyu.exe ($exeSizeMB MB)" -ForegroundColor White
    Write-Host "  安装包:   dist\shiyu_setup_$Version.exe ($setupSizeMB MB)" -ForegroundColor White
    Write-Host "  版本:     $Version" -ForegroundColor White
    Write-Host ""
}
