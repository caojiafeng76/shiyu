# Windows x64 release. Only Cargo's locked build may provide the NSIS payload.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$portable = Join-Path $root 'artifacts\rust-tools'
$originalPath = $env:Path
$cargoHome = $env:CARGO_HOME
$rustupHome = $env:RUSTUP_HOME
Push-Location $root
try {
    if (!(Get-Command cargo -ErrorAction SilentlyContinue) -and
        (Test-Path "$portable\cargo\bin\cargo.exe")) {
        $env:CARGO_HOME = "$portable\cargo"
        $env:RUSTUP_HOME = "$portable\rustup"
        $env:Path = "$portable\cargo\bin;$portable\mingw64\bin;$env:Path"
    }
    $env:Path += ';C:\Program Files (x86)\NSIS'
    $nsis = (Get-Command makensis.exe).Source
    $manifest = 'windows-rust\Cargo.toml'
    $meta = cargo metadata --locked --no-deps --format-version 1 --manifest-path $manifest | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Cargo metadata' }
    $version = $meta.packages[0].version
    $target = ((rustc -vV | Select-String '^host: ').Line -split ' ')[1]
    if ($target -notin 'x86_64-pc-windows-msvc','x86_64-pc-windows-gnu') { throw 'Requires Windows x64' }
    cargo build --locked --release --manifest-path $manifest
    if ($LASTEXITCODE -ne 0) { throw 'Cargo release failed' }
    $dir = Join-Path $root "dist\windows-rust\$version"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $exe = "$dir\shiyu.exe"
    Copy-Item -LiteralPath "$($meta.target_directory)\release\shiyu.exe" -Destination $exe -Force
    if ((Get-Item $exe).VersionInfo.ProductVersion -ne $version) { throw 'Wrong executable version' }
    $p = Start-Process -FilePath $exe -ArgumentList '--smoke-test' -WindowStyle Hidden -PassThru
    if (!$p.WaitForExit(20000) -or $p.ExitCode -ne 0) { throw 'Offline self-test failed' }
    & $nsis /V2 "/DVERSION=$version" "/DBUILD_DIR=$dir" "$root\installer\installer.nsi"
    if ($LASTEXITCODE -ne 0) { throw 'NSIS failed' }
    $file = Get-Item "$dir\shiyu_setup_$version.exe"
    if ($file.VersionInfo.ProductVersion -ne "$version.0") { throw 'Wrong installer version' }
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($file.Name)" | Set-Content -LiteralPath "$($file.FullName).sha256" -Encoding ascii
    Write-Host "$($file.FullName)  $($file.Length) bytes  SHA256 $hash"
} finally {
    Pop-Location
    $env:Path = $originalPath
    $env:CARGO_HOME = $cargoHome
    $env:RUSTUP_HOME = $rustupHome
}
