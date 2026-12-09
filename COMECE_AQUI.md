# Bem-vindo ao CICLO Sirius 3.2.2

O **CICLO Sirius** é o seu assistente de pesquisa para a bolsa brasileira (B3). Ele busca dados reais (cotações, juros, inflação, balanços oficiais da CVM e notícias das últimas 24h), faz as contas automaticamente e traduz o "economês" para português claro — **sem nunca dar ordem de compra ou venda nem prometer lucro**.

Você pode usar o CICLO de **duas formas**:
- **Painel Visual no Navegador (mais simples, 1 clique):** dê duplo clique em **`ABRIR_PAINEL.bat`** na pasta `C:\Users\SeuNome\CICLO` para abrir o painel em `http://127.0.0.1:8765` (Radar 24h, Análise B3 + CVM, Tradutor de Economês, Exportar HTML e Pós-Mortem — sem abrir terminal ou IDE).
- **Chat no Google Antigravity (análise conversacional completa):** siga os **4 passos simples** abaixo.

---

## Passo 1 — Abrir a pasta no Google Antigravity

1. Abra o aplicativo **Google Antigravity** no seu computador.
2. No menu superior, clique em **File → Open Folder** (*Abrir Pasta*) e escolha a pasta onde o CICLO foi instalado (normalmente `C:\Users\SeuNome\CICLO`).
3. Para deixar a tela limpa e confortável, esconda a lista de arquivos clicando no ícone da barra lateral no canto superior esquerdo (ou aperte **`Ctrl + B`**). Assim você fica apenas com a **janela de conversa (chat)** aberta.

---

## Passo 2 — Copie e cole um destes 4 pedidos prontos

Você não precisa decorar comandos. Basta copiar qualquer frase abaixo, colar no chat e apertar **Enter**:

1. **Radar de notícias de hoje:**
   > `Faz o radar de notícias de hoje (últimas 24 horas) e me mostra quais setores da bolsa podem ser afetados, explicando os termos técnicos em português simples.`

2. **Análise completa de uma ação:**
   > `Faz uma análise completa de PETR4 com dados reais de hoje, cenários, riscos e o dicionário rápido dos termos no final.`
   *(Troque `PETR4` pelo código da ação ou FII que você quiser, como `VALE3`, `ITUB4`, `MGLU3`, `HGLG11`.)*

3. **Comparação entre duas ações:**
   > `Compara ITUB4 e BBAS3 mostrando diferenças de risco, oscilação, fundamentos e o que pode dar errado em cada uma, em linguagem simples.`

4. **Explicação de termos financeiros (Tradutor de Economês):**
   > `Me explica em linguagem do dia a dia, com exemplos simples, o que significam Selic, IPCA, P/VP, EBITDA, volatilidade e beta.`

---

## Passo 3 — Como ler o selo do topo e o semáforo do auditor

Todo relatório do CICLO traz **dois sinais rápidos** para você saber o quanto pode confiar nas informações daquela leitura:

### Selo no topo do relatório
- **CONCLUSIVO:** Todos os dados essenciais foram encontrados em fontes confiáveis, as contas foram conferidas e o auditor aprovou a análise.
- **PROVISÓRIO:** Já existe uma leitura útil, mas ainda falta algum dado importante ou uma conferência extra — veja o que falta listado no relatório antes de tirar conclusões.
- **INSUFICIENTE:** Não há dados confiáveis suficientes hoje para formar uma tese; o CICLO avisa com transparência e indica onde você pode consultar.

### Semáforo do Auditor (revisor interno que tenta achar furos na análise)
- 🟢 **APROVADO:** A tese resistiu à checagem de contraevidências e consistência.
- 🟡 **APROVADO COM RESSALVAS:** A ideia principal se sustenta, mas há pontos de atenção ou limitações que você precisa ler com cuidado.
- 🔴 **REPROVADO:** O auditor encontrou falhas graves ou falta de provas; o relatório é rebaixado automaticamente para **PROVISÓRIO**.

---

## Passo 4 — Como atualizar quando houver novidades

Sempre que sair uma versão nova do CICLO:

1. Feche a janela se estiver rodando alguma tarefa.
2. Dê um **duplo clique no arquivo `ATUALIZAR.bat`** dentro da pasta do CICLO.
3. Aguarde a mensagem **"Concluído!"** aparecer na tela.

**Fique tranquilo:** o atualizador renova apenas os motores e regras do sistema. **Suas fichas salvas e seu histórico local (arquivos `.db` e pasta `memoria/`) nunca são apagados.**

---

> *Lembrete: o CICLO Sirius é uma ferramenta informativa e educacional de apoio à pesquisa. Não é recomendação de investimento.*
