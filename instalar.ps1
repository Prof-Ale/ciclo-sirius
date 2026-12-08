# Instalador CICLO 3.0 - prepara a maquina (Python + motores + testes). Windows 10/11.
# Nao exige administrador. Nao mexe em nada fora da pasta CICLO e na instalacao do Python do usuario.
$ErrorActionPreference = 'Continue'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Origem = Split-Path -Parent $MyInvocation.MyCommand.Path
$Alvo   = Join-Path $env:USERPROFILE 'CICLO'
$Log    = Join-Path $env:TEMP 'ciclo-instalacao.log'
"Instalacao iniciada em $(Get-Date -Format s)" | Out-File $Log -Encoding utf8

# Chama o Python escolhido com os argumentos dados.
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

# Devolve @{Exe=...; Pre=@(...)} do primeiro Python real >= 3.10 (ignorando o alias WindowsApps), ou $null.
function Eh-WindowsApps($caminho) {
    return ($caminho -and ($caminho -imatch '\\Microsoft\\WindowsApps\\'))
}

function Achar-Python {
    $cands = [System.Collections.ArrayList]::new()
    $vistos = @{}
    function Add-Cand($exe, $pre = @()) {
        if (-not $exe -or (Eh-WindowsApps $exe)) { return }
        $chave = "$($exe.ToLower())|$($pre -join ' ')"
        if (-not $vistos.ContainsKey($chave)) {
            $vistos[$chave] = $true
            [void]$cands.Add(@{Exe=$exe; Pre=$pre})
        }
    }

    # 1. Caminho pre-detectado (ex.: pelo INSTALAR.bat)
    if ($env:CICLO_PYTHON -and (Test-Path $env:CICLO_PYTHON)) {
        Add-Cand $env:CICLO_PYTHON
    }

    # 2. Locais padrao de instalacao real do Python no Windows (evita alias da Store)
    $padroes = @(
        (Join-Path $env:LOCALAPPDATA 'Python\bin\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Python\pythoncore-*\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'),
        (Join-Path $env:ProgramFiles 'Python3*\python.exe'),
        'C:\Python3*\python.exe'
    )
    foreach ($pat in $padroes) {
        Get-Item -Path $pat -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object {
            Add-Cand $_.FullName
        }
    }

    # 3. Executaveis no PATH que NAO sejam o alias vazio em WindowsApps
    foreach ($nome in @('python', 'python3', 'py')) {
        $cmds = Get-Command $nome -All -ErrorAction SilentlyContinue
        foreach ($cmd in $cmds) {
            $src = $cmd.Source
            if (-not $src -or (Eh-WindowsApps $src)) { continue }
            $pre = if ($nome -eq 'py') { @('-3') } else { @() }
            Add-Cand $src $pre
        }
    }

    foreach ($c in $cands) {
        try {
            $a = @() + $c.Pre + @('-c', 'import sys; print(sys.version_info[0]*100 + sys.version_info[1]); print(sys.executable)')
            $linhas = @(& $c.Exe @a 2>$null)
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

# Procura o Google Antigravity em caminhos padrao, PATH ou registro do Windows.
function Achar-Antigravity {
    $caminhos = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Antigravity\Antigravity.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Google Antigravity\Antigravity.exe'),
        (Join-Path $env:ProgramFiles 'Antigravity\Antigravity.exe'),
        (Join-Path $env:ProgramFiles 'Google Antigravity\Antigravity.exe')
    )
    foreach ($p in $caminhos) {
        if ($p -and (Test-Path $p)) { return $p }
    }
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

Clear-Host
Say "=== Instalador CICLO Sirius 3.2.1 ===" Cyan
Say ""
Say "Vou fazer o seguinte neste computador:"
Say "  1. Verificar se existe Python 3.10 ou superior (real, fora de WindowsApps). Se nao existir, baixar e instalar (so para o seu usuario)."
Say "  2. Instalar o componente 'jsonschema' do Python (usado nos testes)."
Say "  3. Copiar o CICLO para a pasta: $Alvo"
Say "  4. Rodar a verificacao, os testes e testar as fontes de dados (Banco Central, CVM, IBGE)."
Say "  5. Verificar se o Google Antigravity esta instalado e mostrar como abrir o CICLO nele."
Say ""
Say "Nao pede senha, nao envia nada seu para a internet e nao executa ordens de nada."
Say ""
$r = Read-Host "Posso continuar? (S/N)"
if ($r -notmatch '^[sSyY]') { Say "Instalacao cancelada. Nada foi alterado." Yellow; exit 0 }

# ---- 1. Python
Say ""; Say "[1/4] Procurando Python..." Cyan
$py = Achar-Python
if ($py) {
    Say "Python ja instalado. Nada a baixar." Green
} else {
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
Say ""; Say "[2/4] Instalando componente de testes..." Cyan
Py -m pip install --user --disable-pip-version-check --quiet jsonschema 2>&1 | Out-File $Log -Append -Encoding utf8
$t = Py -c "import jsonschema; print('ok')" 2>$null
if ($t -ne 'ok') { Falha "Nao consegui instalar o componente jsonschema (precisa de internet)." }
Say "Componente instalado." Green

# ---- 3. copiar (limpeza controlada das pastas gerenciadas preservando *.db, memoria/, fichas/ e config_atualizacao.json)
Say ""; Say "[3/4] Copiando o CICLO para $Alvo ..." Cyan
if ((Resolve-Path $Origem).Path -ne (Resolve-Path -ErrorAction SilentlyContinue $Alvo).Path) {
    New-Item -ItemType Directory -Force -Path $Alvo | Out-Null
    $PastasGerenciadas = @('skills', 'engines', 'schemas', 'tests', 'tools', 'evals', 'docs')
    foreach ($p in $PastasGerenciadas) {
        $srcDir = Join-Path $Origem $p
        $dstDir = Join-Path $Alvo $p
        if (Test-Path $srcDir) {
            if (Test-Path $dstDir) { Remove-Item -Path $dstDir -Recurse -Force }
            & robocopy $srcDir $dstDir /E /XD __pycache__ .cache_cvm /NFL /NDL /NJH /NJS /NP | Out-Null
            if ($LASTEXITCODE -ge 8) { Falha "Falha ao copiar a pasta $p (robocopy codigo $LASTEXITCODE)." }
        }
    }
    $ArqsRaiz = @('versao.json', 'COMECE_AQUI.md', 'GUIA_DE_INSTALACAO_E_USO.md', 'README.md', 'LEIA-ME-INSTALACAO.txt', 'INSTALAR.bat', 'instalar.ps1', 'ATUALIZAR.bat', 'atualizar.ps1', 'ABRIR_PAINEL.bat')
    foreach ($f in $ArqsRaiz) {
        $srcF = Join-Path $Origem $f
        if (Test-Path $srcF) { Copy-Item -Path $srcF -Destination (Join-Path $Alvo $f) -Force }
    }
    $cfgDst = Join-Path $Alvo 'config_atualizacao.json'
    if (-not (Test-Path $cfgDst) -and (Test-Path (Join-Path $Origem 'config_atualizacao.json'))) {
        Copy-Item -Path (Join-Path $Origem 'config_atualizacao.json') -Destination $cfgDst -Force
    }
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
    'title Painel CICLO Sirius 3.2.1',
    "$pyCmd -m engines.ui_server",
    'pause'
) | Out-File $batPainel -Encoding ascii
Say "Copiado. Para abrir o painel visual, de duplo clique em ABRIR_PAINEL.bat; para repetir testes, VERIFICAR.bat." Green

# ---- 4. verificar
Set-Location $Alvo
Say ""; Say "[4/4] Rodando verificacao e testes (alguns segundos)..." Cyan
$saida1 = Py tools\check_specs.py 2>&1
$cod1 = $LASTEXITCODE
$saida1 | Out-File $Log -Append -Encoding utf8
$saida1 | Select-Object -Last 14 | ForEach-Object { Write-Host $_ }
Say ""; Say "Testando fontes de dados na internet..." Cyan
$saida2 = Py tools\validar_conectores.py 2>&1
$cod2 = $LASTEXITCODE
$saida2 | Out-File $Log -Append -Encoding utf8
$saida2 | ForEach-Object { Write-Host $_ }
# ---- 5. Google Antigravity
Say ""; Say "[5/5] Verificando Google Antigravity..." Cyan
$agy = Achar-Antigravity
if ($agy) {
    Say "Google Antigravity encontrado: $agy" Green
    Say "Para usar o CICLO Sirius 3.1:" White
    Say "  1. Abra o Google Antigravity." White
    Say "  2. Clique em 'File > Open Folder' (Abrir Pasta) e selecione: $Alvo" White
    Say "  3. No chat, peca por exemplo: 'Analise completa de MGLU3' ou 'Radar de noticias de hoje'." White
} else {
    Say "Google Antigravity NAO foi encontrado neste computador." Yellow
    Say "Para instalar e abrir o CICLO Sirius 3.1:" White
    Say "  1. Baixe o Google Antigravity no site oficial: https://antigravity.google" Cyan
    Say "  2. Conclua a instalacao e abra o aplicativo." White
    Say "  3. No menu, clique em 'File > Open Folder' (Abrir Pasta) e selecione a pasta: $Alvo" White
    Say "  4. Pronto! O CICLO Sirius 3.1 ja esta pronto para uso com Python configurado." White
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
