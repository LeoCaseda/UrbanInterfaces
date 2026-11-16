# EDI-03: completa SOLO planos_base.jpg faltantes para los fixtures.
# No reemplaza recursos existentes y valida SHA-256 de cada archivo.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$fixtures = Join-Path $root 'tests\fixtures'
$src = Join-Path $fixtures 'EDI-02_02_reabierto_assets\plano_base.jpg'
$expected = '6d1f6928c7d43591a41bd102992c83cc7a427e0d9adfffe989d2458e0f67db6a'
if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
    throw "No se encontro el plano de EDI-02: $src. Recupera primero la carpeta EDI-02_02_reabierto_assets."
}
$srcHash = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()
if ($srcHash -ne $expected) {
    throw "El plano EDI-02 tiene una huella distinta de la evidencia aprobada. Esperado: $expected. Encontrado: $srcHash. No se copiaran recursos."
}
$states = @('EDI-03_00_inicial', 'EDI-03_01_valido', 'EDI-03_02_reabierto', 'EDI-03_03_rechazado')
foreach ($state in $states) {
    $j = Join-Path $fixtures "$state.json"
    if (-not (Test-Path -LiteralPath $j -PathType Leaf)) {
        Write-Host "PENDIENTE: todavia no se guardo $state.json"
        continue
    }
    $folder = Join-Path $fixtures "${state}_assets"
    $dest = Join-Path $folder 'plano_base.jpg'
    if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) {
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
        Copy-Item -LiteralPath $src -Destination $dest
        Write-Host "Copiado: $dest"
    }
    $got = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($got -ne $srcHash) {
        throw "El plano de $state difiere del plano de referencia. No se reemplazo."
    }
    Write-Host "OK: $state -> $got"
}
Write-Host 'Recursos EDI-03 comprobados para los estados existentes.'
