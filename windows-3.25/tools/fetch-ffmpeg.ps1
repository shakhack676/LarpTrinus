#requires -Version 7.0
[CmdletBinding()]
param(
    [string]$OutputDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) '.build/ffmpeg'),
    [string]$CacheDirectory = ''
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Lock = Get-Content (Join-Path $PSScriptRoot 'ffmpeg-lock.json') -Raw | ConvertFrom-Json
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
if (-not $CacheDirectory) { $CacheDirectory = Join-Path $OutputDirectory 'downloads' }
$CacheDirectory = [IO.Path]::GetFullPath($CacheDirectory)
$Bin = Join-Path $OutputDirectory 'bin'
$Notices = Join-Path $OutputDirectory 'notices'
New-Item -ItemType Directory -Force $CacheDirectory,$Bin,$Notices | Out-Null

function Get-VerifiedFile($Entry) {
    $Path = Join-Path $CacheDirectory $Entry.file
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        $Partial = "$Path.part"
        try {
            Invoke-WebRequest -Uri $Entry.url -OutFile $Partial
            if ((Get-FileHash -LiteralPath $Partial -Algorithm SHA256).Hash -ne $Entry.sha256) {
                throw "SHA-256 inválido para $($Entry.file)"
            }
            Move-Item -LiteralPath $Partial -Destination $Path
        } finally {
            if (Test-Path -LiteralPath $Partial) { Remove-Item -LiteralPath $Partial -Force }
        }
    }
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Entry.sha256) {
        throw "SHA-256 inválido no cache de $($Entry.file)"
    }
    return $Path
}

$Archive = Get-VerifiedFile $Lock.archive
$Source = Get-VerifiedFile $Lock.source
$Recipes = Get-VerifiedFile $Lock.recipes
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Zip = [IO.Compression.ZipFile]::OpenRead($Archive)
try {
    $ExeEntries = @($Zip.Entries | Where-Object { $_.FullName -match '^[^/]+/bin/ffmpeg[.]exe$' })
    $LicenseEntries = @($Zip.Entries | Where-Object { $_.FullName -match '^[^/]+/LICENSE[.]txt$' })
    if ($ExeEntries.Count -ne 1 -or $LicenseEntries.Count -ne 1) { throw 'Estrutura inesperada no arquivo FFmpeg.' }
    [IO.Compression.ZipFileExtensions]::ExtractToFile($ExeEntries[0], (Join-Path $Bin 'ffmpeg.exe'), $true)
    [IO.Compression.ZipFileExtensions]::ExtractToFile($LicenseEntries[0], (Join-Path $Notices 'FFmpeg-LICENSE.txt'), $true)
} finally { $Zip.Dispose() }

# Verifica o cabeçalho PE x64 sem executar o binário.
$Stream = [IO.File]::OpenRead((Join-Path $Bin 'ffmpeg.exe'))
$Reader = [IO.BinaryReader]::new($Stream)
try {
    if ($Reader.ReadUInt16() -ne 0x5A4D) { throw 'FFmpeg não é um executável PE.' }
    $Stream.Position = 0x3c
    $PeOffset = $Reader.ReadUInt32()
    if ($PeOffset -gt $Stream.Length - 6) { throw 'Cabeçalho PE inválido.' }
    $Stream.Position = $PeOffset
    if ($Reader.ReadUInt32() -ne 0x4550 -or $Reader.ReadUInt16() -ne 0x8664) {
        throw 'FFmpeg não é Windows x64.'
    }
} finally { $Reader.Dispose(); $Stream.Dispose() }

Copy-Item -LiteralPath $Source -Destination (Join-Path $Notices 'ffmpeg-source.tar.gz') -Force
Copy-Item -LiteralPath $Recipes -Destination (Join-Path $Notices 'build-recipes.tar.gz') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'ffmpeg-lock.json') -Destination $Notices -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'FFmpeg-NOTICES.txt') -Destination $Notices -Force

if ($IsWindows) {
    $Exe = Join-Path $Bin 'ffmpeg.exe'
    $Version = (& $Exe -version 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0 -or $Version -notmatch [regex]::Escape($Lock.ffmpegCommit.Substring(0, 10))) {
        throw 'A versão executada não corresponde ao commit FFmpeg esperado.'
    }
    $Config = (& $Exe -buildconf 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0 -or $Config -match '(?<!\S)--enable-(gpl|nonfree)(?!\S)') {
        throw 'Configuração FFmpeg inesperada para a variante LGPL.'
    }
    $License = (& $Exe -L 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao consultar a licença do FFmpeg.' }
    Set-Content -LiteralPath (Join-Path $Notices 'FFmpeg-buildconf.txt') -Value $Config -Encoding utf8
    Set-Content -LiteralPath (Join-Path $Notices 'FFmpeg-version.txt') -Value $Version -Encoding utf8
    Set-Content -LiteralPath (Join-Path $Notices 'FFmpeg-license-output.txt') -Value $License -Encoding utf8
}
Write-Host "FFmpeg verificado em $Bin"
