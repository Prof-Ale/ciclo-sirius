# Atualizador CICLO Sirius 3.1 — atualiza o pacote via GitHub (.zip) preservando dados locais (*.db, memoria/, fichas/).
param(
    [string]$OrigemZip = "",
    [string]$PastaDestino = ""
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Raiz = if ($PastaDestino) { $PastaDestino } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$ConfigPath = Join-Path $Raiz 'config_atualizacao.json'
$PastasAlvo = @('skills', 'engines', 'schemas', 'tools', 'evals', 'docs')
$ArquivosRaizAtualizaveis = @('versao.json', 'COMECE_AQUI.md', 'README.md', 'LEIA-ME-INSTALACAO.txt', 'INSTALAR.bat', 'instalar.ps1', 'ABRIR_PAINEL.bat', 'GUIA_DE_INSTALACAO_E_USO.md')

function Say($texto, $cor = 'White') { Write-Host $texto -ForegroundColor $cor }

Say "=== Atualizador CICLO Sirius 3.1 ===" Cyan
Say "Pasta local: $Raiz"
Say ""

if (-not (Test-Path $ConfigPath) -and -not $OrigemZip) {
    Say "PROBLEMA: arquivo config_atualizacao.json nao encontrado em $Raiz." Red
    exit 1
}

$cfg = $null
if (Test-Path $ConfigPath) {
    $cfg = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfg.pastas_atualizadas) {
        $PastasAlvo = @($cfg.pastas_atualizadas)
    }
}

$TempDir = Join-Path $env:TEMP ("ciclo-update-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

try {
    $ZipLocal = Join-Path $TempDir 'pacote.zip'
    if ($OrigemZip) {
        if (-not (Test-Path $OrigemZip)) {
            throw "Arquivo ZIP nao encontrado: $OrigemZip"
        }
        Copy-Item -Path $OrigemZip -Destination $ZipLocal -Force
        Say "[1/3] Usando pacote local: $OrigemZip" Cyan
    } else {
        $Url = [string]$cfg.url_zip
        if (-not $Url -or $Url -match 'SEU-USUARIO|SEU-REPOSITORIO') {
            Say "ATENCAO: configure primeiro o link do GitHub em config_atualizacao.json." Yellow
            Say "Abra o arquivo config_atualizacao.json e troque 'url_zip' pelo link .zip do repositorio." White
            exit 2
        }
        Say "[1/3] Baixando atualizacao de: $Url" Cyan
        Invoke-WebRequest -Uri $Url -OutFile $ZipLocal -UseBasicParsing
    }

    $Extraido = Join-Path $TempDir 'extraido'
    Expand-Archive -Path $ZipLocal -DestinationPath $Extraido -Force

    # GitHub ZIPs costumam vir com uma subpasta raiz (ex.: ciclo-sirius-main/)
    $OrigemConteudo = $Extraido
    $filhos = @(Get-ChildItem -Path $Extraido)
    if ($filhos.Count -eq 1 -and $filhos[0].PSIsContainer -and -not (Test-Path (Join-Path $Extraido 'engines'))) {
        $OrigemConteudo = $filhos[0].FullName
    }

    Say "[2/3] Atualizando pastas do sistema (preservando *.db, memoria/ e fichas)..." Cyan
    $atualizadas = @()
    foreach ($pasta in $PastasAlvo) {
        $src = Join-Path $OrigemConteudo $pasta
        if (-not (Test-Path $src)) { continue }
        $dst = Join-Path $Raiz $pasta
        if (Test-Path $dst) {
            Remove-Item -Path $dst -Recurse -Force
        }
        Copy-Item -Path $src -Destination $dst -Recurse -Force
        $atualizadas += $pasta
    }

    foreach ($arq in $ArquivosRaizAtualizaveis) {
        $srcArq = Join-Path $OrigemConteudo $arq
        if (Test-Path $srcArq) {
            Copy-Item -Path $srcArq -Destination (Join-Path $Raiz $arq) -Force
        }
    }

    # Confirma preservacao explicita de bancos *.db e pasta memoria/
    $dbs = @(Get-ChildItem -Path $Raiz -Filter '*.db' -File -ErrorAction SilentlyContinue)
    Say "[3/3] Concluido!" Green
    Say ("Pastas atualizadas: " + ($atualizadas -join ', ')) Green
    if ($dbs.Count -gt 0) {
        Say ("Bancos locais preservados: " + (($dbs | ForEach-Object { $_.Name }) -join ', ')) Cyan
    }
    if (Test-Path (Join-Path $Raiz 'memoria')) {
        Say "Pasta memoria/ preservada intacta." Cyan
    }
    Say "Configuracao config_atualizacao.json preservada." Cyan
    exit 0
} catch {
    Say "PROBLEMA durante a atualizacao: $($_.Exception.Message)" Red
    exit 1
} finally {
    if (Test-Path $TempDir) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
