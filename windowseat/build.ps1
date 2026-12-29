param([switch]$VerifyOnly)
$ErrorActionPreference='Stop'
$root=(Get-Item -LiteralPath $PSScriptRoot).Parent.FullName
$python=Join-Path $root '.venv\Scripts\python.exe'
$iscc=Join-Path $root '.tools\Inno Setup 7\ISCC.exe'
if (!(Test-Path -LiteralPath $iscc)) { $iscc=(Get-Command ISCC.exe).Source }
$stamp=Get-Date -Format yyyyMMdd-HHmmss
$out=Join-Path $root "artifacts\station\build-$stamp"
$dist=Join-Path $out 'dist'
$work=Join-Path $out 'work'
$program=Join-Path $dist 'BiDuanWindow'
if (Test-Path -LiteralPath $out) { throw 'Build directory already exists' }
Push-Location -LiteralPath $PSScriptRoot
try {
    $version=& $python -X utf8 -c 'from app_version import VERSION; print(VERSION)'
    if ($LASTEXITCODE -or $version -notmatch '^\d+\.\d+\.\d+$') {throw 'Invalid application version'}
    New-Item -ItemType Directory -Path $out -ErrorAction Stop | Out-Null
    $versionInfo=(Get-Content -LiteralPath 'version_info.txt' -Raw -Encoding utf8).Replace('@VERSION@',$version).Replace('@VERSION_COMPONENTS@',$version.Replace('.',', '))
    [IO.File]::WriteAllText("$out\version_info.txt",$versionInfo,[Text.UTF8Encoding]::new($false))
    & $python -X utf8 verify_pack.py pack
    if ($LASTEXITCODE) {throw 'Original GIF verification failed'}
    & $python -m PyInstaller --onedir --windowed --name BiDuanWindow --log-level WARN --noupx --icon "$root\assets\branding\biduan-window.ico" --version-file "$out\version_info.txt" `
        --specpath $out --distpath $dist --workpath $work `
        --add-data "$PSScriptRoot\pack;pack" --add-data "$PSScriptRoot\style.qss;." `
        --add-data "$PSScriptRoot\status;status" `
        --add-data "$PSScriptRoot\guide.pdf;." --add-data "$PSScriptRoot\relay.txt;." `
        --add-data "$PSScriptRoot\art\window.png;art" --add-data "$root\assets\branding\biduan-window.ico;assets\branding" `
        --add-data "$PSScriptRoot\art\icons-more.json;art" --add-data "$root\assets\branding\icons.json;assets\branding" `
        --add-data "$root\assets\branding\lucide-LICENSE.txt;assets\branding" `
        --hidden-import _cffi_backend --copy-metadata PySide6-Essentials --copy-metadata shiboken6 --copy-metadata PyNaCl --copy-metadata cffi `
        "$PSScriptRoot\main.py"
    if ($LASTEXITCODE) {throw 'Program build failed'}
    & $python -X utf8 verify_pack.py "$program\_internal\pack" --release
    if ($LASTEXITCODE) {throw 'Packaged resources differ'}
    $probe=Start-Process -FilePath "$program\BiDuanWindow.exe" -WindowStyle Hidden -PassThru -ArgumentList '--check-startup'
    if (!$probe.WaitForExit(30000) -or $probe.ExitCode -ne 0) {throw 'Packaged application did not start correctly'}
    Write-Output 'Verified executable: offline startup check passed'
    Write-Output "Application: $program"
    if (!$VerifyOnly) {
        & $iscc /Q "/DBuildVersion=$version" "/DPackageRoot=$program" "$PSScriptRoot\setup.iss"
        if ($LASTEXITCODE) {throw 'Installer build failed'}
        $installer="$root\release\BiDuan_Window_Setup_${version}_x64.exe"
        & $python -X utf8 -c 'from updates import verify_identity; import sys; verify_identity(sys.argv[1],sys.argv[2])' $installer $version
        if ($LASTEXITCODE) {throw 'Installer identity check failed'}
        & $python -X utf8 verify_pack.py --icon $installer
        if ($LASTEXITCODE) {throw 'Installer icon verification failed'}
        Copy-Item -LiteralPath "$PSScriptRoot\guide.pdf" -Destination "$root\release\彼端窗边使用说明_$version.pdf"
        Write-Output "Installer: $installer"
    }
} finally {
    Pop-Location
}
