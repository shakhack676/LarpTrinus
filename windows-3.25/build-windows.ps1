#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$FfmpegPath,
    [Parameter(Mandatory)][string]$FfmpegNotices,
    [string]$PythonExe = 'python',
    [switch]$OpenVR
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (-not $IsWindows) { throw 'Execute este build no Windows 10/11 x64.' }
$Root = $PSScriptRoot
$FfmpegPath = (Resolve-Path $FfmpegPath).Path
$FfmpegNotices = (Resolve-Path $FfmpegNotices).Path
if (-not (Test-Path $FfmpegNotices -PathType Container)) { throw 'Informe a pasta de avisos/licenças do FFmpeg.' }
function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Comando falhou ($LASTEXITCODE): $Exe" }
}
Invoke-Checked $PythonExe @('-c','import sys,struct,tkinter; assert sys.version_info >= (3,11) and struct.calcsize("P")==8, "Requer Python x64 3.11+ com Tk"')
$devices = (& $FfmpegPath -hide_banner -devices 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0 -or $devices -notmatch 'gdigrab') { throw 'FFmpeg precisa de gdigrab.' }
$encoders = (& $FfmpegPath -hide_banner -encoders 2>&1 | Out-String)
if ($LASTEXITCODE -ne 0 -or $encoders -notmatch '\bmjpeg\b') { throw 'FFmpeg precisa do encoder MJPEG.' }
$Build = Join-Path $Root '.build'
$Dist = Join-Path $Root 'dist'
New-Item -ItemType Directory -Force $Build,$Dist | Out-Null
$Venv = Join-Path $Build 'venv'
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    Invoke-Checked $PythonExe @('-m','venv',$Venv)
}
$Python = "$Venv\Scripts\python.exe"
Invoke-Checked $Python @('-m','pip','install','pyinstaller==6.22.3')
$OldPath = $env:PATH
try {
    $env:PATH = "$(Split-Path $FfmpegPath);$OldPath"
    Invoke-Checked $Python @('-m','unittest','discover','-s',"$Root\tests",'-v')
    Invoke-Checked $Python @("$Root\tests\ui_smoke.py")
    Invoke-Checked $Python @('-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed',
        '--name','Larp-Trinus','--paths',"$Root\src",'--add-binary',"${FfmpegPath};.",
        '--distpath',$Dist,'--workpath',"$Build\pyinstaller",'--specpath',$Build,
        "$Root\src\windows_app.py")
    $NoticesDest = Join-Path $Dist 'Larp-Trinus\notices'
    New-Item -ItemType Directory -Force $NoticesDest | Out-Null
    Copy-Item "$Root\TRANSPORT-LICENSE.txt" $NoticesDest
    Copy-Item "$FfmpegNotices\*" $NoticesDest -Recurse -Force
    Copy-Item "$Root\README.md" "$Dist\Larp-Trinus\README.md" -Force
    if ($OpenVR) {
        Invoke-Checked 'cmake' @('-S',"$Root\openvr",'-B',"$Build\openvr",'-A','x64')
        Invoke-Checked 'cmake' @('--build',"$Build\openvr",'--config','Release')
        Invoke-Checked 'cmake' @('--install',"$Build\openvr",'--config','Release',
            '--prefix',"$Dist\LarpTrinusOpenVR")
    }
} finally { $env:PATH = $OldPath }
Write-Host "Executável: $Dist\Larp-Trinus\Larp-Trinus.exe"
