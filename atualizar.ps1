# Atualizador Transacional CICLO Sirius 3.2.1 — staging, smoke test e rollback automatico.
# Preserva sempre bancos locais (*.db), pasta memoria/, fichas/ e config_atualizacao.json.
param(
    [string]$OrigemZip = "",
    [string]$PastaDestino = "",
    [switch]$SimularFalhaPromocao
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

function Achar-PythonReal {
    $padroes = @(
        (Join-Path $env:LOCALAPPDATA 'Python\bin\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-*\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'),
        (Join-Path $env:ProgramFiles 'Python3*\python.exe'),
        'C:\Python3*\python.exe'
    )
    foreach ($pat in $padroes) {
        $found = Get-Item -Path $pat -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($found -and ($found.FullName -notmatch '\\Microsoft\\WindowsApps\\')) { return $found.FullName }
    }
    foreach ($nome in @('python', 'python3')) {
        foreach ($cmd in (Get-Command $nome -All -ErrorAction SilentlyContinue)) {
            if ($cmd.Source -and ($cmd.Source -notmatch '\\Microsoft\\WindowsApps\\')) { return $cmd.Source }
        }
    }
    return $null
}

Say "=== Atualizador Transacional CICLO Sirius 3.2.1 ===" Cyan
Say "Pasta local: $Raiz"
Say ""

if (-not (Test-Path $ConfigPath) -and -not $OrigemZip) {
    Say "PROBLEMA: arquivo config_atualizacao.json nao encontrado em $Raiz." Red
    exit 1
}

$cfg = $null
if (Test-Path $ConfigPath) {
    $cfg = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($cfg.pastas_atualizadas) { $PastasAlvo = @($cfg.pastas_atualizadas) }
}

$TempDir    = Join-Path $env:TEMP ("ciclo-update-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$StagingDir = Join-Path $Raiz '_staging_update'
$BackupDir  = Join-Path $Raiz '_backup_update'
$BackupFeito = $false
$PastasMovidasParaBackup = @()
$ArqsMovidosParaBackup   = @()

New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

try {
    # ---- FASE 1: Download e validacao estrutural do ZIP
    $ZipLocal = Join-Path $TempDir 'pacote.zip'
    if ($OrigemZip) {
        if (-not (Test-Path $OrigemZip)) { throw "Arquivo ZIP nao encontrado: $OrigemZip" }
        Copy-Item -Path $OrigemZip -Destination $ZipLocal -Force
        Say "[1/5] Validando pacote local: $OrigemZip" Cyan
    } else {
        $Url = [string]$cfg.url_zip
        if (-not $Url -or $Url -match 'SEU-USUARIO|SEU-REPOSITORIO') {
            Say "ATENCAO: configure primeiro o link do GitHub em config_atualizacao.json." Yellow
            exit 2
        }
        Say "[1/5] Baixando atualizacao de: $Url" Cyan
        Invoke-WebRequest -Uri $Url -OutFile $ZipLocal -UseBasicParsing
    }

    $Extraido = Join-Path $TempDir 'extraido'
    Expand-Archive -Path $ZipLocal -DestinationPath $Extraido -Force

    $OrigemConteudo = $Extraido
    $filhos = @(Get-ChildItem -Path $Extraido)
    if ($filhos.Count -eq 1 -and $filhos[0].PSIsContainer -and -not (Test-Path (Join-Path $Extraido 'versao.json'))) {
        $OrigemConteudo = $filhos[0].FullName
    }

    $VersaoZip = Join-Path $OrigemConteudo 'versao.json'
    if (-not (Test-Path $VersaoZip)) {
        throw "Pacote invalido: versao.json ausente no ZIP."
    }
    $metaVersao = Get-Content -Path $VersaoZip -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $metaVersao.versao) {
        throw "Pacote invalido: campo 'versao' ausente em versao.json."
    }
    if (-not (Test-Path (Join-Path $OrigemConteudo 'engines'))) {
        throw "Pacote invalido: pasta 'engines/' ausente no ZIP."
    }
    Say "Pacote validado: versao $($metaVersao.versao)" Green

    # ---- FASE 2: Copiar arquivos novos para _staging_update limpa
    Say "[2/5] Preparando staging (_staging_update)..." Cyan
    if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $StagingDir | Out-Null

    $PastasNoStaging = @()
    foreach ($pasta in $PastasAlvo) {
        $src = Join-Path $OrigemConteudo $pasta
        if (Test-Path $src) {
            Copy-Item -Path $src -Destination (Join-Path $StagingDir $pasta) -Recurse -Force
            $PastasNoStaging += $pasta
        }
    }
    $ArqsNoStaging = @()
    foreach ($arq in $ArquivosRaizAtualizaveis) {
        $srcArq = Join-Path $OrigemConteudo $arq
        if (Test-Path $srcArq) {
            Copy-Item -Path $srcArq -Destination (Join-Path $StagingDir $arq) -Force
            $ArqsNoStaging += $arq
        }
    }

    # ---- FASE 3: Smoke test no staging (py_compile nos modulos Python)
    Say "[3/5] Executando smoke test no staging..." Cyan
    $pyExe = Achar-PythonReal
    if ($pyExe) {
        $pyFiles = @(Get-ChildItem -Path (Join-Path $StagingDir 'engines') -Filter '*.py' -Recurse -File -ErrorAction SilentlyContinue)
        if ($pyFiles.Count -gt 0) {
            $caminhosPy = @($pyFiles | ForEach-Object { $_.FullName })
            & $pyExe -m py_compile @caminhosPy 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) {
                throw "Smoke test falhou: erro de sintaxe Python (py_compile) no staging."
            }
        }
        Say "Smoke test (py_compile em $($pyFiles.Count) arquivo(s)): PASSOU" Green
    } else {
        Say "Aviso: Python real nao encontrado no PATH; smoke test py_compile pulado." Yellow
    }

    # ---- FASE 4: Backup atomico (_backup_update) e promocao do staging
    Say "[4/5] Promovendo staging com backup de seguranca (_backup_update)..." Cyan
    if (Test-Path $BackupDir) { Remove-Item -Path $BackupDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
    $BackupFeito = $true

    foreach ($pasta in $PastasNoStaging) {
        $dst = Join-Path $Raiz $pasta
        if (Test-Path $dst) {
            Move-Item -Path $dst -Destination (Join-Path $BackupDir $pasta) -Force
            $PastasMovidasParaBackup += $pasta
        }
    }
    foreach ($arq in $ArqsNoStaging) {
        $dstArq = Join-Path $Raiz $arq
        if (Test-Path $dstArq) {
            Move-Item -Path $dstArq -Destination (Join-Path $BackupDir $arq) -Force
            $ArqsMovidosParaBackup += $arq
        }
    }

    if ($SimularFalhaPromocao) {
        throw "Falha simulada durante a promocao para teste de rollback."
    }

    foreach ($pasta in $PastasNoStaging) {
        Move-Item -Path (Join-Path $StagingDir $pasta) -Destination (Join-Path $Raiz $pasta) -Force
    }
    foreach ($arq in $ArqsNoStaging) {
        Move-Item -Path (Join-Path $StagingDir $arq) -Destination (Join-Path $Raiz $arq) -Force
    }

    # ---- FASE 5: Limpeza e confirmacao
    Say "[5/5] Finalizando e limpando temporarios..." Cyan
    if (Test-Path $BackupDir)  { Remove-Item -Path $BackupDir  -Recurse -Force }
    if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force }

    $dbs = @(Get-ChildItem -Path $Raiz -Filter '*.db' -File -ErrorAction SilentlyContinue)
    Say "Concluido! Atualizado para versao $($metaVersao.versao)." Green
    Say ("Pastas atualizadas: " + ($PastasNoStaging -join ', ')) Green
    if ($dbs.Count -gt 0) {
        Say ("Bancos locais preservados: " + (($dbs | ForEach-Object { $_.Name }) -join ', ')) Cyan
    }
    if (Test-Path (Join-Path $Raiz 'memoria')) { Say "Pasta memoria/ preservada intacta." Cyan }
    Say "Configuracao config_atualizacao.json preservada." Cyan
    exit 0
} catch {
    Say "PROBLEMA durante a atualizacao: $($_.Exception.Message)" Red
    if ($BackupFeito -and (Test-Path $BackupDir)) {
        Say "Acionando ROLLBACK automatico a partir de _backup_update..." Yellow
        foreach ($pasta in $PastasNoStaging) {
            $dst = Join-Path $Raiz $pasta
            if (Test-Path $dst) { Remove-Item -Path $dst -Recurse -Force -ErrorAction SilentlyContinue }
        }
        foreach ($pasta in $PastasMovidasParaBackup) {
            $bkp = Join-Path $BackupDir $pasta
            if (Test-Path $bkp) { Move-Item -Path $bkp -Destination (Join-Path $Raiz $pasta) -Force }
        }
        foreach ($arq in $ArqsMovidosParaBackup) {
            $bkpArq = Join-Path $BackupDir $arq
            if (Test-Path $bkpArq) { Move-Item -Path $bkpArq -Destination (Join-Path $Raiz $arq) -Force }
        }
        Remove-Item -Path $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
        Say "ROLLBACK concluido: instalacao anterior restaurada intacta." Yellow
    }
    if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force -ErrorAction SilentlyContinue }
    exit 1
} finally {
    if (Test-Path $TempDir) { Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue }
}
