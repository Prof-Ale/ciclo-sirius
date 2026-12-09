# Atualizador Transacional CICLO Sirius 3.2.2 — allowlist HTTPS, manifesto SHA-256 estrito, journal, staging, validacao pos-promocao obrigatoria e rollback item a item.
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
$PastasAlvo = @('skills', 'engines', 'schemas', 'tests', 'tools', 'evals', 'docs')
$ArquivosRaizAtualizaveis = @(
    'versao.json', 'empacotar_v322.py', 'manifesto_release.json', 'COMECE_AQUI.md', 'README.md',
    'LEIA-ME-INSTALACAO.txt', 'INSTALAR.bat', 'instalar.ps1',
    'ATUALIZAR.bat', 'ABRIR_PAINEL.bat', 'GUIA_DE_INSTALACAO_E_USO.md'
)
$AllowlistPrefix = 'https://github.com/Prof-Ale/ciclo-sirius/'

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
        if ($found -and $found.FullName -notlike '*\WindowsApps\*') { return $found.FullName }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*') { return $cmd.Source }
    return $null
}

function Validar-ManifestoOrigem($pastaOrigem) {
    $manPath = Join-Path $pastaOrigem 'manifesto_release.json'
    if (-not (Test-Path $manPath)) {
        throw "Pacote invalido: manifesto_release.json ausente no pacote."
    }
    $man = Get-Content -Path $manPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $man.versao -or -not $man.arquivos) {
        throw "Pacote invalido: manifesto_release.json sem campos 'versao' ou 'arquivos'."
    }
    $props = @($man.arquivos.PSObject.Properties)
    $total = $props.Count
    if ($total -eq 0) {
        throw "Pacote invalido: manifesto_release.json nao lista arquivos."
    }
    if ($null -eq $man.total_arquivos -or [int]$man.total_arquivos -ne $total) {
        throw "Pacote invalido: total_arquivos ($($man.total_arquivos)) diverge da quantidade de entradas ($total)."
    }

    $declarados = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($prop in $props) {
        $rel = ($prop.Name -replace '/', '\').TrimStart('\')
        [void]$declarados.Add($rel)
        $esperado = [string]$prop.Value.sha256
        $arqPath = Join-Path $pastaOrigem $rel
        if (-not (Test-Path $arqPath)) {
            throw "Falha de integridade: arquivo ausente no pacote ($($prop.Name))."
        }
        $real = (Get-FileHash -Path $arqPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($real -ne $esperado.ToLowerInvariant()) {
            throw "Falha de integridade SHA-256 em '$($prop.Name)': esperado=$esperado real=$real"
        }
    }

    # Rejeita arquivos extras nao declarados no manifesto dentro das pastas gerenciadas
    $extras = @()
    $raizNorm = (Resolve-Path $pastaOrigem).Path.TrimEnd('\')
    foreach ($pasta in $PastasAlvo) {
        $dirP = Join-Path $raizNorm $pasta
        if (Test-Path $dirP) {
            foreach ($f in @(Get-ChildItem -Path $dirP -Recurse -File -ErrorAction SilentlyContinue)) {
                $relF = $f.FullName.Substring($raizNorm.Length).TrimStart('\')
                if ($relF -like '*\__pycache__\*' -or $relF -like '*\.cache_cvm\*' -or $relF -like '*\.pytest_cache\*' -or $f.Extension -eq '.pyc') {
                    continue
                }
                if (-not $declarados.Contains($relF)) {
                    $extras += $relF
                }
            }
        }
    }
    if ($extras.Count -gt 0) {
        throw ("Falha de integridade: arquivo(s) extra(s) nao declarado(s) no manifesto: " + ($extras -join ', '))
    }

    return @{ Manifesto = $man; TotalValidados = $total }
}

function Gravar-Journal($caminho, $dados) {
    $dados | ConvertTo-Json -Depth 6 | Out-File -FilePath $caminho -Encoding utf8
}

Say "=== Atualizador Transacional CICLO Sirius 3.2.2 ===" Cyan

$TempDir = Join-Path $env:TEMP ("ciclo-update-" + [guid]::NewGuid().ToString("N"))
$StagingDir = Join-Path $Raiz '_staging_update'
$JournalPath = Join-Path $Raiz 'journal_transacao.json'
$BackupDir = Join-Path $Raiz '_backup_update_3.2.2'
$BackupFeito = $false
$PastasMovidasParaBackup = @()
$ArqsMovidosParaBackup = @()
$PastasNoStaging = @()
$ArqsNoStaging = @()

try {
    New-Item -ItemType Directory -Force -Path $TempDir | Out-Null
    $ZipLocal = Join-Path $TempDir 'release.zip'

    # ---- FASE 1: Obter ZIP (com allowlist HTTPS) e validar manifesto SHA-256 estrito
    if ($OrigemZip) {
        if (-not (Test-Path $OrigemZip)) {
            throw "Arquivo ZIP informado nao existe: $OrigemZip"
        }
        Copy-Item -Path $OrigemZip -Destination $ZipLocal -Force
        Say "[1/6] Usando pacote local: $OrigemZip" Cyan
    } else {
        if (-not (Test-Path $ConfigPath)) {
            throw "Arquivo config_atualizacao.json nao encontrado em $Raiz"
        }
        $Cfg = Get-Content -Path $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $Url = [string]$Cfg.url_zip
        if (-not $Url -or $Url -match 'SEU-USUARIO') {
            Say "ATENCAO: configure primeiro o link do GitHub em config_atualizacao.json." Yellow
            exit 2
        }
        if (-not $Url.StartsWith($AllowlistPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "URL bloqueada pela allowlist HTTPS de seguranca (permitido apenas '$AllowlistPrefix...'): $Url"
        }
        Say "[1/6] Baixando atualizacao de: $Url" Cyan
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

    $validMan = Validar-ManifestoOrigem $OrigemConteudo
    $VersaoAlvo = [string]$metaVersao.versao
    $BackupDir = Join-Path $Raiz ("_backup_update_" + $VersaoAlvo)
    Say "Pacote validado: versao $VersaoAlvo ($($validMan.TotalValidados) arquivo(s) com SHA-256 conferido)" Green

    # ---- FASE 2: Preparar staging limpo (_staging_update)
    Say "[2/6] Preparando staging (_staging_update)..." Cyan
    if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $StagingDir | Out-Null

    foreach ($pasta in $PastasAlvo) {
        $src = Join-Path $OrigemConteudo $pasta
        if (Test-Path $src) {
            Copy-Item -Path $src -Destination (Join-Path $StagingDir $pasta) -Recurse -Force
            $PastasNoStaging += $pasta
        }
    }
    foreach ($arq in $ArquivosRaizAtualizaveis) {
        $srcArq = Join-Path $OrigemConteudo $arq
        if (Test-Path $srcArq) {
            Copy-Item -Path $srcArq -Destination (Join-Path $StagingDir $arq) -Force
            $ArqsNoStaging += $arq
        }
    }

    # ---- FASE 3: Smoke test obrigatorio no staging (Python real obrigatorio)
    Say "[3/6] Executando smoke test no staging..." Cyan
    $pyExe = Achar-PythonReal
    if (-not $pyExe) {
        throw "Python 3.10+ obrigatorio nao encontrado; atualizacao abortada sem tocar na instalacao."
    }
    $pyFiles = @(Get-ChildItem -Path (Join-Path $StagingDir 'engines') -Filter '*.py' -Recurse -File -ErrorAction SilentlyContinue)
    if ($pyFiles.Count -gt 0) {
        $caminhosPy = @($pyFiles | ForEach-Object { $_.FullName })
        & $pyExe -m py_compile @caminhosPy 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Smoke test falhou: erro de sintaxe Python (py_compile) no staging."
        }
    }
    Say "Smoke test pre-promocao (py_compile em $($pyFiles.Count) arquivo(s)): PASSOU" Green

    # ---- FASE 4: Persistir journal_transacao.json, mover para _backup_update_<versao> e promover staging
    Say "[4/6] Gravando journal_transacao.json e promovendo staging com backup ($($BackupDir | Split-Path -Leaf))..." Cyan
    if (Test-Path $BackupDir) { Remove-Item -Path $BackupDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

    Gravar-Journal $JournalPath @{
        versao_alvo = $VersaoAlvo
        timestamp_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        estado = "INICIADO"
        backup_dir = $BackupDir
        staging_dir = $StagingDir
        pastas_alvo = $PastasNoStaging
        arquivos_raiz = $ArqsNoStaging
    }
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

    Gravar-Journal $JournalPath @{
        versao_alvo = $VersaoAlvo
        timestamp_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        estado = "BACKUP_CONCLUIDO"
        backup_dir = $BackupDir
        pastas_backup = $PastasMovidasParaBackup
        arquivos_backup = $ArqsMovidosParaBackup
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

    # Remove arquivos obsoletos dentro das pastas gerenciadas que nao constem no manifesto
    $manifestoSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($prop in $validMan.Manifesto.arquivos.PSObject.Properties) {
        [void]$manifestoSet.Add(($prop.Name -replace '/', '\'))
    }
    foreach ($pasta in $PastasNoStaging) {
        $dirProm = Join-Path $Raiz $pasta
        if (Test-Path $dirProm) {
            foreach ($f in @(Get-ChildItem -Path $dirProm -Recurse -File -ErrorAction SilentlyContinue)) {
                $relF = $f.FullName.Substring($Raiz.Length).TrimStart('\')
                if ($relF -notlike '*\__pycache__\*' -and $relF -notlike '*\.cache_cvm\*' -and -not $manifestoSet.Contains($relF)) {
                    Remove-Item -Path $f.FullName -Force -ErrorAction SilentlyContinue
                }
            }
        }
    }

    # ---- FASE 5: Validacao pos-promocao OBRIGATORIA (retendo backup ate passar com codigo 0)
    Say "[5/6] Validando instalacao promovida (smoke test + tools/check_specs.py obrigatorios)..." Cyan
    if (Test-Path (Join-Path $Raiz 'engines\cli.py')) {
        Push-Location $Raiz
        try {
            & $pyExe -c "import engines.cli, engines.memory_engine, engines.ui_server" 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) {
                throw "Smoke test pos-promocao falhou na importacao dos motores."
            }
        } finally {
            Pop-Location
        }
    }
    $checkSpecs = Join-Path $Raiz 'tools\check_specs.py'
    if (-not (Test-Path $checkSpecs)) {
        throw "Validacao pos-promocao falhou: tools/check_specs.py obrigatorio ausente apos promocao."
    }
    Push-Location $Raiz
    try {
        & $pyExe $checkSpecs 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Validacao pos-promocao falhou: tools/check_specs.py retornou codigo $LASTEXITCODE."
        }
    } finally {
        Pop-Location
    }
    Say "Pos-promocao (check_specs.py): PASSOU" Green

    # ---- FASE 6: Commit (somente apos check_specs.py retornar 0)
    Say "[6/6] Confirmando transacao e limpando temporarios..." Cyan
    if (Test-Path $BackupDir)   { Remove-Item -Path $BackupDir   -Recurse -Force }
    if (Test-Path $StagingDir)  { Remove-Item -Path $StagingDir  -Recurse -Force }
    if (Test-Path $JournalPath) { Remove-Item -Path $JournalPath -Force }

    $dbs = @(Get-ChildItem -Path $Raiz -Filter '*.db' -File -ErrorAction SilentlyContinue)
    Say "Concluido! Atualizado para versao $VersaoAlvo." Green
    Say ("Pastas atualizadas: " + ($PastasNoStaging -join ', ')) Green
    if ($dbs.Count -gt 0) {
        Say ("Bancos locais preservados: " + (($dbs | ForEach-Object { $_.Name }) -join ', ')) Cyan
    }
    if (Test-Path (Join-Path $Raiz 'memoria')) { Say "Pasta memoria/ preservada intacta." Cyan }
    Say "Configuracao config_atualizacao.json preservada." Cyan
    exit 0
} catch {
    Say "PROBLEMA durante a atualizacao: $($_.Exception.Message)" Red
    $errosRollback = @()
    if ($BackupFeito -and (Test-Path $BackupDir)) {
        Say "Acionando ROLLBACK automatico item a item a partir de $($BackupDir | Split-Path -Leaf)..." Yellow
        foreach ($pasta in $PastasNoStaging) {
            try {
                $dst = Join-Path $Raiz $pasta
                if (Test-Path $dst) { Remove-Item -Path $dst -Recurse -Force }
            } catch {
                $errosRollback += "Falha ao limpar pasta promovida '$pasta': $($_.Exception.Message)"
            }
        }
        foreach ($arq in $ArqsNoStaging) {
            try {
                $dstArq = Join-Path $Raiz $arq
                if (Test-Path $dstArq) { Remove-Item -Path $dstArq -Force }
            } catch {
                $errosRollback += "Falha ao limpar arquivo promovido '$arq': $($_.Exception.Message)"
            }
        }
        foreach ($pasta in $PastasMovidasParaBackup) {
            try {
                $bkp = Join-Path $BackupDir $pasta
                if (Test-Path $bkp) { Move-Item -Path $bkp -Destination (Join-Path $Raiz $pasta) -Force }
            } catch {
                $errosRollback += "Falha ao restaurar pasta '$pasta': $($_.Exception.Message)"
            }
        }
        foreach ($arq in $ArqsMovidosParaBackup) {
            try {
                $bkpArq = Join-Path $BackupDir $arq
                if (Test-Path $bkpArq) { Move-Item -Path $bkpArq -Destination (Join-Path $Raiz $arq) -Force }
            } catch {
                $errosRollback += "Falha ao restaurar arquivo '$arq': $($_.Exception.Message)"
            }
        }
        if ($errosRollback.Count -eq 0) {
            Remove-Item -Path $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-Path $JournalPath) { Remove-Item -Path $JournalPath -Force -ErrorAction SilentlyContinue }
            Say "ROLLBACK concluido: instalacao anterior restaurada intacta." Yellow
        } else {
            Say ("ROLLBACK parcial com erros (backup preservado em $BackupDir): " + ($errosRollback -join '; ')) Red
        }
    }
    if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force -ErrorAction SilentlyContinue }
    exit 1
} finally {
    if (Test-Path $TempDir) { Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue }
}
