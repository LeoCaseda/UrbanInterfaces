# EDI-02: reparar rutas relativas del plano base en tres fixtures.
# No modifica los JSON ni el codigo de la aplicacion.
$ErrorActionPreference = 'Stop'
$repo = (Get-Location).Path
$fixtures = Join-Path $repo 'tests\fixtures'
$targets = @('EDI-02_00_inicial', 'EDI-02_01_bordes_asignados', 'EDI-02_02_reabierto')
$candidates = @(
    (Join-Path $fixtures 'EDI-02_00_inicial_assets\plano_base.jpg'),
    (Join-Path $fixtures 'GEO-05_02_simplificado_assets\plano_base.jpg')
)
$source = $candidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $source) {
    throw 'No se encontro plano_base.jpg en las carpetas de EDI-02 inicial o GEO-05 simplificado. Localiza el original y guardalo junto a uno de esos JSON, en su carpeta _assets.'
}
$sourceHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
foreach ($name in $targets) {
    $folder = Join-Path $fixtures ($name + '_assets')
    $dest = Join-Path $folder 'plano_base.jpg'
    New-Item -Path $folder -ItemType Directory -Force | Out-Null
    if (Test-Path -LiteralPath $dest -PathType Leaf) {
        $destHash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
        if ($destHash -ne $sourceHash) {
            throw "El recurso $dest ya existe y es diferente del origen. Se requiere revisar antes de reemplazarlo."
        }
        Write-Host "Ya disponible: $dest"
    } else {
        Copy-Item -LiteralPath $source -Destination $dest
        Write-Host "Copiado: $dest"
    }
}
Get-ChildItem -LiteralPath $fixtures -Recurse -Filter 'plano_base.jpg' -File |
    Where-Object { $_.DirectoryName -like '*EDI-02*' } |
    ForEach-Object { Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256 }
