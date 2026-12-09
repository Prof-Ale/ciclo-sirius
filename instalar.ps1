# Instalador Transacional CICLO Sirius 3.2.2 - staging, manifesto SHA-256 estrito, journal, backup, validacao pos-promocao obrigatoria e rollback seguro. Windows 10/11.
# Nao exige administrador. Nao mexe em nada fora da pasta CICLO e na instalacao do Python do usuario.
param(
    [string]$OrigemPasta = "",
    [string]$PastaDestino = "",
    [switch]$NaoInterativo,
    [switch]$PularPip,
    [switch]$PularConectores,
    [switch]$SimularFalhaCopia,
    [switch]$SimularFalhaRollback
)

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Origem = if ($OrigemPasta) { $OrigemPasta } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$Alvo   = if ($PastaDestino) { $PastaDestino } else { Join-Path $env:USERPROFILE 'CICLO' }
$Log    = Join-Path $env:TEMP 'ciclo-instalacao.log'
$PastasGerenciadas = @('skills', 'engines', 'schemas', 'tests', 'tools', 'evals', 'docs')
$ArqsRaiz = @(
    'versao.json', 'empacotar_v322.py', 'manifesto_release.json', 'COMECE_AQUI.md', 'GUIA_DE_INSTALACAO_E_USO.md',
    'README.md', 'LEIA-ME-INSTALACAO.txt', 'INSTALAR.bat', 'instalar.ps1',
    'ATUALIZAR.bat', 'atualizar.ps1', 'ABRIR_PAINEL.bat'
)
"Instalacao iniciada em $(Get-Date -Format s)" | Out-File $Log -Encoding utf8

function Py { $a = @() + $script:py.Pre + $args; & $script:py.Exe @a }
function Say($t, $cor = 'White') { Write-Host $t -ForegroundColor $cor; $t | Out-File $Log -Append -Encoding utf8 }
function Falha($t) {
    Say ""; Say "PROBLEMA: $t" Red
    Say "Mande este arquivo para quem lhe passou o instalador: $Log" Yellow
    exit 1
}

function Atualizar-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$m;$u"
}

function Eh-WindowsApps($caminho) {
    if (-not $caminho) { return $true }
    return ($caminho -like '*\WindowsApps\*')
}

function Achar-Python {
    $candidatos = @()
    $locais = @(
        (Join-Path $env:LOCALAPPDATA 'Python\bin\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python310\python.exe'),
        (Join-Path $env:ProgramFiles 'Python314\python.exe'),
        (Join-Path $env:ProgramFiles 'Python313\python.exe'),
        (Join-Path $env:ProgramFiles 'Python312\python.exe'),
        (Join-Path $env:ProgramFiles 'Python311\python.exe'),
        (Join-Path $env:ProgramFiles 'Python310\python.exe')
    )
    foreach ($p in $locais) {
        if ($p -and (Test-Path $p) -and -not (Eh-WindowsApps $p)) {
            $candidatos += @{Exe=$p; Pre=@()}
        }
    }
    foreach ($cmd in @('py', 'python', 'python3')) {
        $c = Get-Command $cmd -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($c -and $c.Source -and -not (Eh-WindowsApps $c.Source)) {
            $pre = if ($cmd -eq 'py') { @('-3') } else { @() }
            $candidatos += @{Exe=$c.Source; Pre=$pre}
        }
    }
    foreach ($cand in $candidatos) {
        try {
            $args = @() + $cand.Pre + @('-c', 'import sys; print(sys.version_info[0]*100+sys.version_info[1]); print(sys.executable)')
            $out = & $cand.Exe @args 2>$null
            $linhas = @($out | Where-Object { $_ -and $_.ToString().Trim() })
            if ($linhas.Count -ge 2 -and $linhas[0] -match '^\d+$') {
                $ver = [int]$linhas[0]
                $realExe = $linhas[1].Trim()
                if ($ver -ge 310 -and -not (Eh-WindowsApps $realExe) -and (Test-Path $realExe)) {
                    return @{Exe=$realExe; Pre=@()}
                }
            }
        } catch { }
    }
    return $null
}

function Achar-Antigravity {
    $caminhos = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Antigravity\Antigravity.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Google Antigravity\Antigravity.exe'),
        (Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe'),
        (Join-Path $env:ProgramFiles 'Google Antigravity\Antigravity.exe')
    )
    foreach ($p in $caminhos) { if ($p -and (Test-Path $p)) { return $p } }
    foreach ($cmd in @('antigravity', 'agy')) {
        $c = Get-Command $cmd -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($c -and $c.Source) { return $c.Source }
    }
    $chaves = @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )
    foreach ($k in $chaves) {
        $item = Get-ItemProperty -Path $k -ErrorAction SilentlyContinue |
            Where-Object { $_.DisplayName -and $_.DisplayName -like '*Antigravity*' } |
            Select-Object -First 1
        if ($item) {
            if ($item.InstallLocation) { return $item.InstallLocation }
            if ($item.DisplayIcon) { return ($item.DisplayIcon -replace ',\d+$', '').Trim('"') }
            return $item.DisplayName
        }
    }
    return $null
}

function Validar-ManifestoOrigem($pastaOrigem) {
    $manPath = Join-Path $pastaOrigem 'manifesto_release.json'
    if (-not (Test-Path $manPath)) {
        throw "Pacote invalido: manifesto_release.json obrigatorio ausente na origem."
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
        if (-not (Test-Path $arqPath)) { throw "Arquivo ausente no pacote: $($prop.Name)" }
        $real = (Get-FileHash -Path $arqPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($real -ne $esperado.ToLowerInvariant()) {
            throw "Falha de integridade SHA-256 em '$($prop.Name)': esperado=$esperado real=$real"
        }
    }

    # Rejeita arquivos extras nao declarados no manifesto dentro das pastas gerenciadas
    $extras = @()
    $raizNorm = (Resolve-Path $pastaOrigem).Path.TrimEnd('\')
    foreach ($pasta in $PastasGerenciadas) {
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
    return $man
}

function Gravar-Journal($caminho, $dados) {
    $dados | ConvertTo-Json -Depth 6 | Out-File -FilePath $caminho -Encoding utf8
}

if (-not $NaoInterativo) { try { Clear-Host } catch { } }
Say "=== Instalador CICLO Sirius 3.2.2 ===" Cyan
Say ""
Say "Vou fazer o seguinte neste computador:"
Say "  1. Verificar se existe Python 3.10 ou superior (real, fora de WindowsApps). Se nao existir, baixar e instalar (so para o seu usuario)."
Say "  2. Instalar o componente 'jsonschema' do Python (usado nos testes)."
Say "  3. Copiar o CICLO de forma transacional (manifesto SHA-256 + staging + journal + backup + validacao pos-promocao + rollback) para: $Alvo"
Say "  4. Rodar a verificacao, os testes e testar as fontes de dados (Banco Central, CVM, IBGE)."
Say "  5. Verificar se o Google Antigravity esta instalado e mostrar como abrir o CICLO nele."
Say ""
Say "Nao pede senha, nao envia nada seu para a internet e nao executa ordens de nada."
Say ""
if (-not $NaoInterativo) {
    $r = Read-Host "Posso continuar? (S/N)"
    if ($r -notmatch '^[sSyY]') { Say "Instalacao cancelada. Nada foi alterado." Yellow; exit 0 }
}

# ---- 1. Python (obrigatorio)
Say ""; Say "[1/4] Procurando Python..." Cyan
$py = Achar-Python
if ($py) {
    Say "Python ja instalado. Nada a baixar." Green
} else {
    if ($NaoInterativo) { Falha "Python 3.10+ obrigatorio nao encontrado em modo nao interativo." }
    Say "Python nao encontrado. Instalando (pode levar alguns minutos)..." Yellow
    $ok = $false
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Say "Tentando pelo winget..."
        & winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-File $Log -Append -Encoding utf8
        Atualizar-Path
        $py = Achar-Python
        if ($py) { $ok = $true }
    }
    if (-not $ok) {
        Say "Baixando do site oficial python.org..."
        $url = 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe'
        $arq = Join-Path $env:TEMP 'python-instalador.exe'
        try { Invoke-WebRequest -Uri $url -OutFile $arq -UseBasicParsing } catch { Falha "Nao consegui baixar o Python. Verifique a internet. Detalhe: $($_.Exception.Message)" }
        $p = Start-Process -FilePath $arq -ArgumentList '/quiet','InstallAllUsers=0','PrependPath=1','Include_test=0','Include_launcher=1' -Wait -PassThru
        if ($p.ExitCode -ne 0) { Falha "O instalador do Python terminou com codigo $($p.ExitCode)." }
        Atualizar-Path
        $py = Achar-Python
    }
    if (-not $py) { Falha "Instalei o Python, mas nao consegui encontra-lo. Feche esta janela, abra de novo o INSTALAR.bat e tente outra vez." }
    Say "Python instalado." Green
}
$versao = Py --version 2>&1
Say "Usando: $versao"

# ---- 2. jsonschema
if (-not $PularPip) {
    Say ""; Say "[2/4] Instalando componente de testes..." Cyan
    Py -m pip install --user --disable-pip-version-check --quiet jsonschema 2>&1 | Out-File $Log -Append -Encoding utf8
    $t = Py -c "import jsonschema; print('ok')" 2>$null
    if ($t -ne 'ok') { Falha "Nao consegui instalar o componente jsonschema (precisa de internet)." }
    Say "Componente instalado." Green
} else {
    Say ""; Say "[2/4] Etapa pip pulada (-PularPip)." Yellow
}

# ---- 3. Copia transacional + validacao pos-promocao obrigatoria (retendo backup ate check_specs passar)
Say ""; Say "[3/4] Copiando e validando o CICLO (modo transacional) para $Alvo ..." Cyan
$origRes = (Resolve-Path $Origem).Path
$alvoRes = if (Test-Path $Alvo) { (Resolve-Path $Alvo).Path } else { $Alvo }
$cod1 = 0
$cod2 = 0
if ($origRes -ne $alvoRes) {
    New-Item -ItemType Directory -Force -Path $Alvo | Out-Null
    $StagingDir  = Join-Path $Alvo '_staging_install'
    $BackupDir   = Join-Path $Alvo '_backup_install'
    $JournalPath = Join-Path $Alvo 'journal_transacao.json'
    $PastasNoStaging = @()
    $ArqsNoStaging = @()
    $PastasBackup = @()
    $ArqsBackup = @()
    $BackupFeito = $false
    $prevErrPref = $ErrorActionPreference
    $ErrorActionPreference = 'Stop'
    try {
        $manValid = Validar-ManifestoOrigem $Origem

        if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $StagingDir | Out-Null

        foreach ($p in $PastasGerenciadas) {
            $srcDir = Join-Path $Origem $p
            if (Test-Path $srcDir) {
                $stgDst = Join-Path $StagingDir $p
                & robocopy $srcDir $stgDst /E /XD __pycache__ .cache_cvm /NFL /NDL /NJH /NJS /NP | Out-Null
                if ($LASTEXITCODE -ge 8) { throw "Falha ao copiar pasta '$p' para staging (robocopy codigo $LASTEXITCODE)." }
                $PastasNoStaging += $p
            }
        }
        foreach ($f in $ArqsRaiz) {
            $srcF = Join-Path $Origem $f
            if (Test-Path $srcF) {
                Copy-Item -Path $srcF -Destination (Join-Path $StagingDir $f) -Force
                $ArqsNoStaging += $f
            }
        }

        # Smoke test no staging antes de tocar na instalacao atual
        $pyFiles = @(Get-ChildItem -Path (Join-Path $StagingDir 'engines') -Filter '*.py' -Recurse -File -ErrorAction SilentlyContinue)
        if ($pyFiles.Count -gt 0) {
            $caminhosPy = @($pyFiles | ForEach-Object { $_.FullName })
            Py -m py_compile @caminhosPy 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Smoke test py_compile falhou no staging do instalador." }
        }

        # Journal + Backup da instalacao anterior (preservando *.db, memoria/, fichas/, config_atualizacao.json)
        if (Test-Path $BackupDir) { Remove-Item -Path $BackupDir -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
        Gravar-Journal $JournalPath @{
            operacao = "instalacao"
            versao_alvo = [string]$manValid.versao
            timestamp_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
            estado = "INICIADO"
            backup_dir = $BackupDir
            staging_dir = $StagingDir
            pastas_alvo = $PastasNoStaging
            arquivos_raiz = $ArqsNoStaging
        }
        $BackupFeito = $true

        foreach ($p in $PastasNoStaging) {
            $dstDir = Join-Path $Alvo $p
            if (Test-Path $dstDir) {
                Move-Item -Path $dstDir -Destination (Join-Path $BackupDir $p) -Force
                $PastasBackup += $p
            }
        }
        foreach ($f in $ArqsNoStaging) {
            $dstF = Join-Path $Alvo $f
            if (Test-Path $dstF) {
                Move-Item -Path $dstF -Destination (Join-Path $BackupDir $f) -Force
                $ArqsBackup += $f
            }
        }

        Gravar-Journal $JournalPath @{
            operacao = "instalacao"
            versao_alvo = [string]$manValid.versao
            timestamp_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
            estado = "BACKUP_CONCLUIDO"
            backup_dir = $BackupDir
            pastas_backup = $PastasBackup
            arquivos_backup = $ArqsBackup
        }

        if ($SimularFalhaCopia) {
            throw "Falha simulada durante promocao da copia no instalador."
        }

        foreach ($p in $PastasNoStaging) {
            Move-Item -Path (Join-Path $StagingDir $p) -Destination (Join-Path $Alvo $p) -Force
        }
        foreach ($f in $ArqsNoStaging) {
            Move-Item -Path (Join-Path $StagingDir $f) -Destination (Join-Path $Alvo $f) -Force
        }

        $cfgDst = Join-Path $Alvo 'config_atualizacao.json'
        if (-not (Test-Path $cfgDst) -and (Test-Path (Join-Path $Origem 'config_atualizacao.json'))) {
            Copy-Item -Path (Join-Path $Origem 'config_atualizacao.json') -Destination $cfgDst -Force
        }

        # Validacao pos-promocao OBRIGATORIA (retendo _backup_install ate passar com codigo 0)
        if (Test-Path (Join-Path $Alvo 'engines\cli.py')) {
            Push-Location $Alvo
            try {
                Py -c "import engines.cli, engines.memory_engine, engines.ui_server" 2>&1 | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "Smoke test pos-promocao falhou na importacao dos motores." }
            } finally {
                Pop-Location
            }
        }
        $checkSpecsAlvo = Join-Path $Alvo 'tools\check_specs.py'
        if (-not (Test-Path $checkSpecsAlvo)) {
            throw "Validacao pos-promocao falhou: tools/check_specs.py obrigatorio ausente em $Alvo."
        }
        Say ""; Say "[4/4] Rodando verificacao pos-promocao obrigatoria (tools/check_specs.py)..." Cyan
        Push-Location $Alvo
        try {
            $saida1 = Py $checkSpecsAlvo 2>&1
            $cod1 = $LASTEXITCODE
            $saida1 | Out-File $Log -Append -Encoding utf8
            $saida1 | Select-Object -Last 14 | ForEach-Object { Write-Host $_ }
            if ($cod1 -ne 0) {
                throw "Validacao pos-promocao falhou: tools/check_specs.py retornou codigo $cod1."
            }
        } finally {
            Pop-Location
        }

        # Commit: somente remove backup e journal apos check_specs.py retornar 0
        if (Test-Path $BackupDir)   { Remove-Item -Path $BackupDir   -Recurse -Force }
        if (Test-Path $StagingDir)  { Remove-Item -Path $StagingDir  -Recurse -Force }
        if (Test-Path $JournalPath) { Remove-Item -Path $JournalPath -Force }
    } catch {
        $msgErro = $_.Exception.Message
        Say "ERRO na instalacao transacional: $msgErro" Red
        $errosRollback = @()
        if ($BackupFeito -and (Test-Path $BackupDir)) {
            Say "Acionando ROLLBACK automatico item a item do instalador..." Yellow
            foreach ($p in $PastasNoStaging) {
                try {
                    $d = Join-Path $Alvo $p
                    if (Test-Path $d) { Remove-Item -Path $d -Recurse -Force }
                } catch {
                    $errosRollback += "Falha ao remover pasta promovida '$p': $($_.Exception.Message)"
                }
            }
            foreach ($f in $ArqsNoStaging) {
                try {
                    $df = Join-Path $Alvo $f
                    if (Test-Path $df) { Remove-Item -Path $df -Force }
                } catch {
                    $errosRollback += "Falha ao remover arquivo promovido '$f': $($_.Exception.Message)"
                }
            }
            foreach ($p in $PastasBackup) {
                try {
                    if ($SimularFalhaRollback) { throw "Falha simulada na restauracao da pasta '$p'." }
                    $bp = Join-Path $BackupDir $p
                    if (Test-Path $bp) { Move-Item -Path $bp -Destination (Join-Path $Alvo $p) -Force }
                } catch {
                    $errosRollback += "Falha ao restaurar pasta '$p': $($_.Exception.Message)"
                }
            }
            foreach ($f in $ArqsBackup) {
                try {
                    $bf = Join-Path $BackupDir $f
                    if (Test-Path $bf) { Move-Item -Path $bf -Destination (Join-Path $Alvo $f) -Force }
                } catch {
                    $errosRollback += "Falha ao restaurar arquivo '$f': $($_.Exception.Message)"
                }
            }
            if ($errosRollback.Count -eq 0) {
                Remove-Item -Path $BackupDir -Recurse -Force -ErrorAction SilentlyContinue
                if (Test-Path $JournalPath) { Remove-Item -Path $JournalPath -Force -ErrorAction SilentlyContinue }
                Say "ROLLBACK concluido: instalacao anterior preservada intacta." Yellow
            } else {
                Say ("ROLLBACK INCOMPLETO — backup preservado em $BackupDir; erros: " + ($errosRollback -join '; ')) Red
            }
        }
        if (Test-Path $StagingDir) { Remove-Item -Path $StagingDir -Recurse -Force -ErrorAction SilentlyContinue }
        $ErrorActionPreference = $prevErrPref
        Falha $msgErro
    }
    $ErrorActionPreference = $prevErrPref
} else {
    $checkSpecsLocal = Join-Path $Alvo 'tools\check_specs.py'
    if (-not (Test-Path $checkSpecsLocal)) { Falha "tools/check_specs.py obrigatorio ausente em $Alvo." }
    Set-Location $Alvo
    $saida1 = Py $checkSpecsLocal 2>&1
    $cod1 = $LASTEXITCODE
    $saida1 | Out-File $Log -Append -Encoding utf8
    $saida1 | Select-Object -Last 14 | ForEach-Object { Write-Host $_ }
}

$bat = Join-Path $Alvo 'VERIFICAR.bat'
$pyCmd = if ($py.Pre.Count -gt 0) { "`"$($py.Exe)`" $($py.Pre -join ' ')" } else { "`"$($py.Exe)`"" }
@(
    '@echo off', 'chcp 65001 >nul', 'set PYTHONUTF8=1', 'cd /d "%~dp0"',
    "$pyCmd tools\check_specs.py",
    "$pyCmd tools\validar_conectores.py",
    'pause'
) | Out-File $bat -Encoding ascii

$batPainel = Join-Path $Alvo 'ABRIR_PAINEL.bat'
@(
    '@echo off', 'chcp 65001 >nul', 'set PYTHONUTF8=1', 'cd /d "%~dp0"',
    'title Painel CICLO Sirius 3.2.2',
    "$pyCmd -m engines.ui_server",
    'pause'
) | Out-File $batPainel -Encoding ascii
Say "Copiado. Para abrir o painel visual, de duplo clique em ABRIR_PAINEL.bat; para repetir testes, VERIFICAR.bat." Green

Set-Location $Alvo
if (-not $PularConectores -and (Test-Path (Join-Path $Alvo 'tools\validar_conectores.py'))) {
    Say ""; Say "Testando fontes de dados na internet..." Cyan
    $saida2 = Py tools\validar_conectores.py 2>&1
    $cod2 = $LASTEXITCODE
    $saida2 | Out-File $Log -Append -Encoding utf8
    $saida2 | ForEach-Object { Write-Host $_ }
}

# ---- 5. Google Antigravity
Say ""; Say "[5/5] Verificando Google Antigravity..." Cyan
$agy = Achar-Antigravity
if ($agy) {
    Say "Google Antigravity encontrado: $agy" Green
    Say "Para usar o CICLO Sirius 3.2.2:" White
    Say "  1. Abra o Google Antigravity." White
    Say "  2. Clique em 'File > Open Folder' (Abrir Pasta) e selecione: $Alvo" White
    Say "  3. No chat, peca por exemplo: 'Analise completa de MGLU3' ou 'Radar de noticias de hoje'." White
} else {
    Say "Google Antigravity NAO foi encontrado neste computador." Yellow
    Say "Para instalar e abrir o CICLO Sirius 3.2.2:" White
    Say "  1. Baixe o Google Antigravity no site oficial: https://antigravity.google" Cyan
    Say "  2. Conclua a instalacao e abra o aplicativo." White
    Say "  3. No menu, clique em 'File > Open Folder' (Abrir Pasta) e selecione a pasta: $Alvo" White
    Say "  4. Pronto! O CICLO Sirius 3.2.2 ja esta pronto para uso com Python configurado." White
}

Copy-Item $Log (Join-Path $Alvo 'instalacao.log') -Force -ErrorAction SilentlyContinue

Say ""; Say "=== RESULTADO ===" Cyan
if ($cod1 -eq 0) { Say "Verificacao e testes: PASSOU" Green } else { Say "Verificacao e testes: FALHOU" Red }
switch ($cod2) {
    0 { Say "Fontes de dados (BCB, CVM, IBGE): PASSOU" Green }
    3 { Say "Fontes de dados: sem internet ou bloqueio. Tente de novo em outra rede." Yellow }
    default { Say "Fontes de dados: alguma fonte falhou (veja acima)." Yellow }
}
if ($agy) { Say "Google Antigravity: ENCONTRADO" Green } else { Say "Google Antigravity: NAO INSTALADO (baixe em https://antigravity.google)" Yellow }
Say ""
Say "Pasta instalada: $Alvo"
Say "Se algo falhou, mande o arquivo instalacao.log dessa pasta."
if ($cod1 -ne 0) { exit 1 }
exit 0
