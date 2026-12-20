# Rebuild NSIS against disposable paths and a private HKCU key. No elevation or live upgrade.
param([Parameter(Mandatory)][string]$BuildDir, [string]$LegacyExe)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$build = (Resolve-Path -LiteralPath $BuildDir).Path
$version = (Get-Item "$build\shiyu.exe").VersionInfo.ProductVersion
$id = [guid]::NewGuid().ToString('N')
$base = "$root\artifacts\upgrade-$id"
$install = "$base\Legacy Path"
$testKey = "Software\ShiyuTest$id"
$reg = "HKCU:\$testKey"
$mutexName = "Local\ShiyuTest$id"
foreach ($sub in 'Desktop','Menu','Data','Legacy Path') {
    New-Item -ItemType Directory -Path "$base\$sub" | Out-Null
}
Copy-Item -LiteralPath "$build\shiyu.exe" -Destination $base
$src = Get-Content "$root\installer\installer.nsi" -Raw -Encoding utf8
$src = $src.Replace('RequestExecutionLevel admin','RequestExecutionLevel user').Replace('HKLM','HKCU')
$src = $src.Replace('Global\fanyi-app-single-instance-mutex',$mutexName)
$src = $src.Replace('Software\Microsoft\Windows\CurrentVersion',$testKey)
$src = $src.Replace('$PROGRAMFILES64\Shiyu',$install).Replace('$DESKTOP',"$base\Desktop")
$src = $src.Replace('$SMPROGRAMS',"$base\Menu").Replace('$LOCALAPPDATA',"$base\Data")
$src = $src.Replace('..\assets\',"$root\assets\").Replace('..\config.example.json',"$root\config.example.json")
if ($src -cmatch 'Software\\Microsoft|HKLM|\$PROGRAMFILES|\$DESKTOP|\$SMPROGRAMS|\$LOCALAPPDATA|Global\\|ExecutionLevel admin') {
    throw "Test isolation failed $($Matches[0])"
}
$src | Set-Content "$base\isolated.nsi" -Encoding utf8BOM
& makensis.exe /V2 "/DVERSION=$version" "/DBUILD_DIR=$base" "$base\isolated.nsi"
if ($LASTEXITCODE) { throw 'NSIS failed' }
$setup = "$base\shiyu_setup_$version.exe"
function Invoke-InstallerTest([string]$Path, [bool]$ShouldPass = $true, [string]$Arguments = '/S') {
    $p = Start-Process -FilePath $Path -ArgumentList $Arguments -PassThru -Wait -WindowStyle Hidden
    if (($p.ExitCode -eq 0) -ne $ShouldPass) { throw "Unexpected exit code $($p.ExitCode) from $Path" }
}
try {
    Invoke-InstallerTest $setup
    $exe = "$install\shiyu.exe"
    $cfg = "$install\config.json"
    $uninstall = "$install\uninstall.exe"
    if ((Get-FileHash $exe).Hash -ne (Get-FileHash "$build\shiyu.exe").Hash) { throw 'Wrong payload' }
    if ((Get-FileHash $cfg).Hash -ne (Get-FileHash "$root\config.example.json").Hash) { throw 'Wrong template' }
    Invoke-InstallerTest $exe $true '--smoke-test'
    Write-Host 'Clean install and EXE check passed'
    Set-Content -LiteralPath $cfg -Value '{"popup":{"width":517},"extra":123}'
    $configHash = (Get-FileHash $cfg).Hash
    if ($LegacyExe) {
        Copy-Item -LiteralPath $LegacyExe -Destination $exe -Force
    } else {
        Set-Content -LiteralPath $exe -Value 'test previous program'
    }
    $oldHash = (Get-FileHash $exe).Hash
    $mutex = [Threading.Mutex]::new($false,$mutexName)
    try { Invoke-InstallerTest $setup $false } finally { $mutex.Dispose() }
    $lock = [IO.File]::OpenRead($uninstall)
    try { Invoke-InstallerTest $setup $false } finally { $lock.Dispose() }
    if ((Get-FileHash $exe).Hash -ne $oldHash) { throw 'Rollback failed' }
    Write-Host 'Running instance and locked uninstaller rollback passed'
    # Simulate interruption between the two renames, then fail the retry.
    $stage = "$install\.shiyu-upgrade"
    if (!(Test-Path "$stage\pending")) { throw 'Recovery marker missing' }
    Move-Item -LiteralPath $exe -Destination "$stage\shiyu.exe.bak"
    $lock = [IO.File]::OpenRead($uninstall)
    try { Invoke-InstallerTest $setup $false } finally { $lock.Dispose() }
    if ((Get-FileHash $exe).Hash -ne $oldHash) { throw 'Interrupted upgrade recovery failed' }
    Write-Host 'Interrupted replacement recovery passed'
    Set-Content "$install\fanyi.exe" 'legacy fixture'
    Copy-Item "$base\Menu\拾语 Shiyu\拾语 Shiyu.lnk" "$base\Desktop\fanyi-app.lnk"
    New-Item "$reg\Run" -Force | Out-Null
    Set-ItemProperty "$reg\Run" 'fanyi-app' 'legacy'
    Invoke-InstallerTest $setup
    if ((Get-FileHash $cfg).Hash -ne $configHash -or (Test-Path "$install\fanyi.exe")) { throw 'Legacy migration failed' }
    if ((Get-ItemPropertyValue "$reg\Run" Shiyu) -ne ('"'+$exe+'"')) { throw 'Startup lost' }
    if (!(Test-Path "$base\Desktop\拾语 Shiyu.lnk")) { throw 'Desktop shortcut lost' }
    Invoke-InstallerTest $exe $true '--smoke-test'
    Write-Host 'Upgrade, retry, shortcuts and startup passed'
    Invoke-InstallerTest $uninstall
    if ((Test-Path $exe) -or (Get-FileHash $cfg).Hash -ne $configHash) { throw 'Uninstall failed' }
    Write-Host 'Silent uninstall retained config'
} finally {
    if ($reg -match '^HKCU:\\Software\\ShiyuTest[a-f0-9]{32}$' -and (Test-Path -LiteralPath $reg)) {
        Remove-Item -LiteralPath $reg -Recurse
    }
}
