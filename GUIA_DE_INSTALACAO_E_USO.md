# Guia Passo a Passo — Instalação e Uso do CICLO Sirius 3.2.2

Este guia foi feito para qualquer pessoa conseguir instalar e usar o **CICLO Sirius 3.2.2** no Windows, **sem precisar saber programação**.

> **O que é o CICLO Sirius?**
> É um assistente de pesquisa para a bolsa brasileira (B3). Ele busca dados reais (cotações, juros, inflação e notícias das últimas 24h), faz as contas automaticamente e explica tudo em português simples — **sem nunca dar ordem de compra ou venda nem prometer lucro**.

---

## Antes de começar: o que você precisa
- Um computador com **Windows 10 ou Windows 11**;
- Acesso à **internet**;
- Uma **conta do Google** (Gmail) para entrar no aplicativo Google Antigravity;
- O arquivo **`CICLO-3.2.2-Pacote-Completo.zip`** que você recebeu.

---

## Passo 1 — Extrair (descompactar) o arquivo `.zip`

> **Importante:** não tente abrir os arquivos diretamente de dentro do `.zip`. Primeiro extraia a pasta.

1. Encontre o arquivo **`CICLO-3.2.2-Pacote-Completo.zip`** (normalmente na pasta **Downloads**).
2. Clique com o **botão direito** em cima dele e escolha **Extrair Tudo...** (*Extract All*).
3. Clique no botão **Extrair**.
4. Uma nova pasta aberta vai aparecer com vários arquivos dentro, incluindo **`INSTALAR.bat`**.

---

## Passo 2 — Rodar o instalador automático (`INSTALAR.bat`)

1. Dentro da pasta extraída, dê um **duplo clique em `INSTALAR.bat`**.
2. Se o Windows mostrar uma janela azul dizendo *"O Windows protegeu o computador"*:
   - Clique em **Mais informações**;
   - Depois clique em **Executar assim mesmo**.
3. Uma janela de texto vai abrir explicando o que será feito. Quando perguntar **`Posso continuar? (S/N)`**, digite **`S`** e aperte **Enter**.
4. Aguarde alguns instantes (pode levar 2 a 3 minutos se o computador ainda não tiver Python). O instalador vai fazer tudo sozinho:
   - Verificar (e instalar, se faltar) o Python;
   - Copiar o CICLO para a sua pasta pessoal: **`C:\Users\SeuNome\CICLO`**;
   - Rodar os testes automáticos para confirmar que tudo está funcionando;
   - Verificar se o **Google Antigravity** já está instalado.
5. No final, confira se apareceu **`Verificacao e testes: PASSOU`** em verde. Aperte qualquer tecla para fechar a janela.

---

## Passo 3 — Instalar o Google Antigravity (se ainda não tiver)

Se o instalador avisou que o **Google Antigravity não foi encontrado**:

1. Abra seu navegador e acesse: **https://antigravity.google**
2. Clique para baixar a versão para **Windows** e execute o instalador normalmente.
3. Ao abrir o Google Antigravity pela primeira vez, faça login com a sua **conta Google**.

*(Se o instalador já encontrou o Google Antigravity no seu computador, pode pular este passo!)*

---

## Passo 4 — Abrir o CICLO Sirius no Antigravity

1. Abra o aplicativo **Google Antigravity**.
2. No menu superior esquerdo, clique em **File → Open Folder** (*Arquivo → Abrir Pasta*).
3. Selecione a pasta **`C:\Users\SeuNome\CICLO`** (clique em *Este Computador → Disco Local (C:) → Usuários → SeuNome → CICLO*) e clique em **Selecionar Pasta**.
4. **Dica para deixar a tela limpa:** aperte **`Ctrl + B`** no teclado para esconder a lista de arquivos na lateral. Assim você fica apenas com a **janela de conversa (chat)** aberta.

---

## Passo 5 — Comece a usar (4 pedidos prontos para copiar e colar)

Basta copiar qualquer frase abaixo, colar no chat do Antigravity e apertar **Enter**:

1. **Radar de notícias de hoje (últimas 24 horas):**
   > `Faz o radar de notícias de hoje (últimas 24 horas) e me mostra quais setores da bolsa podem ser afetados, explicando os termos técnicos em português simples.`

2. **Análise completa de uma ação (com relatório visual HTML):**
   > `Faça a análise completa de PETR4 usando o pipeline do CICLO, aplique o Tradutor de Economês, rode o auditor e gere também o relatório visual em HTML.`
   *(Troque `PETR4` por qualquer código da B3: `VALE3`, `ITUB4`, `MGLU3`, `BBAS3`, `HGLG11`, etc.)*

3. **Comparação entre duas ações:**
   > `Compara ITUB4 e BBAS3 mostrando diferenças de risco, oscilação, fundamentos e o que pode dar errado em cada uma, em linguagem simples.`

4. **Entender termos financeiros ("Tradutor de Economês"):**
   > `Me explica em linguagem do dia a dia, com exemplos simples, o que significam Selic, IPCA, P/VP, EBITDA, volatilidade e beta.`

---

## Como ler o resultado (Selo + Semáforo)

No topo de cada relatório, o CICLO mostra um **selo de confiança**:
- **CONCLUSIVO:** dados essenciais completos e aprovados pelo auditor interno.
- **PROVISÓRIO:** análise útil, mas faltou algum dado importante (o próprio relatório lista o que falta).
- **INSUFICIENTE:** ainda não há dados confiáveis suficientes para concluir.

E no final, o **Auditor Interno** dá um semáforo:
- 🟢 **APROVADO:** resistiu à checagem de riscos e contraevidências.
- 🟡 **APROVADO COM RESSALVAS:** tese se sustenta, mas exige atenção aos pontos listados.
- 🔴 **REPROVADO:** foram encontradas falhas ou falta de provas; o relatório é rebaixado para **PROVISÓRIO**.

---

## Passo 6 — Como atualizar quando sair uma versão nova

Sempre que houver melhorias, o próprio CICLO vai avisar no chat e no topo do relatório HTML:
> *"Nova versão do CICLO Sirius disponível... Dê duplo clique em `ATUALIZAR.bat`."*

Para atualizar:
1. Abra a pasta **`C:\Users\SeuNome\CICLO`**.
2. Dê um **duplo clique em `ATUALIZAR.bat`**.
3. Espere aparecer **`Concluido!`** e aperte qualquer tecla para fechar.

**Fique tranquilo:** a atualização renova apenas as regras e os motores do programa. **Suas fichas salvas e seu histórico local nunca são apagados.**

---

## Dúvidas rápidas (se algo der errado)
- **"Cliquei no `INSTALAR.bat` e não aconteceu nada ou deu erro de caminho":** verifique se você **extraiu** o `.zip` antes (Passo 1). Não rode de dentro do arquivo compactado.
- **"Apareceu alerta azul do Windows":** é normal em scripts novos; clique em *Mais informações → Executar assim mesmo*.
- **"Deu erro no teste de fontes de dados":** verifique se a internet está conectada (ou se a rede da empresa não bloqueia sites do Banco Central/CVM) e rode `VERIFICAR.bat` na pasta `C:\Users\SeuNome\CICLO`.
- **Precisa de ajuda?** Dentro de `C:\Users\SeuNome\CICLO` existe um arquivo chamado **`instalacao.log`** — basta enviar esse arquivo para quem te passou o CICLO.

---

> *Aviso: O CICLO Sirius é uma ferramenta informativa e educacional de apoio à pesquisa. Não é recomendação de investimento nem executa ordens em corretoras.*
