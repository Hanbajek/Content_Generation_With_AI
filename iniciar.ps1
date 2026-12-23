param(
    [string]$ResourcesUrl,
    [string]$ResourcesArchive,
    [switch]$SetupOnly,
    [int]$Port = 8766
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'
$bootstrapArgs = @('-B','-X','utf8',(Join-Path $PSScriptRoot 'tools/bootstrap.py'),'--port',"$Port")
if ($ResourcesUrl) { $bootstrapArgs += @('--resources-url',$ResourcesUrl) }
if ($ResourcesArchive) { $bootstrapArgs += @('--resources-archive',$ResourcesArchive) }
if ($SetupOnly) { $bootstrapArgs += '--setup-only' }
if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.11 @bootstrapArgs
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python @bootstrapArgs
} else {
    throw 'Instale Python 3.11 y vuelva a ejecutar este comando.'
}
if ($LASTEXITCODE -ne 0) { throw 'La preparacion no termino. Revise el error mostrado arriba.' }
