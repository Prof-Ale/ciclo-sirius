# Radar de notícias (comando: "radar de notícias")

Varre as principais notícias de **política e economia do Brasil e do mundo**, separa o que é fato do que é intenção ou boato, e levanta **tendências** de impacto no mercado financeiro, com setores e ativos a **investigar**. É variante do modo Radar. Não é recomendação, não é previsão, não é certeza.

## Aviso obrigatório (sempre, no topo e no fim)

Texto fixo, sem alterar o sentido:

> **Isto é uma sugestão de análise, não uma afirmação nem uma certeza. São tendências possíveis, que podem não se confirmar. Não é recomendação de compra ou venda.**

Sem este aviso no topo e no fim, o relatório não pode ser entregue.

## Entrada

Comando livre: "radar de notícias", "o que as notícias de hoje mudam na bolsa?", "radar Brasil", "radar mundo". Parâmetros opcionais: recorte (Brasil, mundo ou ambos; padrão ambos), período (padrão: últimas 24 a 72 horas), foco setorial. Sem recorte informado, assumir ambos e declarar.

## Procedimento

1. **Varrer.** Buscar manchetes de política e economia do Brasil (Executivo, Congresso, STF quando afeta mercado, BC/Copom, Fazenda, dados do IBGE) e do mundo (Fed, BCE, China, EUA, petróleo e commodities, geopolítica, tarifas). Orçamento do Radar: até 20 buscas. Preferir fonte primária (comunicado do BC, Diário Oficial, ata, release, site do órgão) e agências distintas.
2. **Selecionar** no máximo **7 notícias**, as que têm canal de transmissão plausível até a B3. Descartar o que é só ruído. Dizer quantas foram lidas e quantas selecionadas.
3. **Classificar cada notícia**, uma linha por item:
   - **Natureza:** `FATO` (decisão tomada, dado divulgado), `INTENÇÃO` (proposta, declaração, tramitação) ou `BOATO` (fonte única, anônima ou não confirmada). Intenção e boato nunca recebem selo `FORTE`.
   - **Fonte e independência:** quantas fontes **independentes**. Várias matérias da mesma agência contam como **uma** fonte.
   - **Data e hora** da notícia e da leitura.
4. **Transmissão.** Para cada notícia, escrever a cadeia em passos curtos: notícia → variável (juros, câmbio, fiscal, commodity, tributos, regulação) → setor → empresas. Usar `references/mapa-politica-b3.md` como ponto de partida e confirmar exposição real nos balanços quando for citar empresa.
5. **Tendência.** Para cada notícia selecionada, uma linha:
   - **Tendência possível:** pode favorecer / pode pressionar, em qual setor, em qual horizonte (dias, semanas, meses).
   - **Ativos a investigar:** até 3 tickers favorecidos e até 3 pressionados, sempre rotulados "exemplos para investigar".
   - **Já está no preço?** verificar a reação de mercado até a hora da leitura (DI, dólar, índice, ticker); sem dado, escrever "sem dado confiável" e não presumir.
   - **Confiança:** `BAIXA`, `MÉDIA` ou `ALTA` (nunca `CERTA`), justificada em uma frase.
   - **Invalida se:** condição objetiva e observável.
   - **Argumento contrário mais forte** em uma frase.
6. **Visão consolidada.** Quadro final "Tendências do dia": setores que podem subir, setores que podem cair, setores com sinais conflitantes. Notícias que se anulam entre si devem aparecer como conflito, não como soma. A seção de ativos deve chamar-se estritamente **"Ativos expostos aos vetores do dia (para investigação fundamentalista)"** — nunca "Oportunidades" nem "O que evitar".
7. **Auditor.** Chamar `ciclo-auditor` sobre as tendências. Todos os **10 ataques (`A1` a `A10`)** devem constar na tabela final do parecer (os não aplicáveis ao Radar vão como `NÃO SE APLICA` com justificativa; nunca omitir linhas; `A1` nunca é `NÃO SE APLICA`). Sem parecer, estado `PROVISÓRIO`.
8. **Rastro.** Buscas N de M, motores executados (ou "nenhum"), notícias lidas e selecionadas.

## Formato da saída

1. Estado (`PROVISÓRIO` por padrão neste modo; `CONCLUSIVO` só se todas as tendências tiverem evidência suficiente e parecer do auditor, o que é raro) e **aviso obrigatório**.
2. Resumo em até cinco linhas.
3. Tabela de notícias: data/hora, manchete resumida (sem copiar texto), natureza, fonte(s) e independência.
4. Por notícia: transmissão, tendência, ativos a investigar, já no preço, confiança, invalida se, argumento contrário.
5. Quadro "Tendências do dia".
6. Parecer do auditor, lacunas, rastro, **aviso obrigatório** de novo.

## Proibido neste modo

- Dizer que um ativo "vai subir" ou "vai cair". Usar "pode favorecer", "pode pressionar", "tende a".
- Preço-alvo, probabilidade numérica sem metodologia, prazo exato.
- Ordem de compra ou venda, tamanho de posição, alavancagem, "hora de entrar/sair".
- Tratar intenção, declaração política ou boato como fato consumado.
- Apresentar tendência de uma notícia como certeza porque o mercado "sempre reage assim".
- Citar ticker sem dizer o canal de transmissão.
- Copiar trechos de matérias: resumir com palavras próprias e citar a fonte.
- Criar seções intituladas **"Oportunidades"** ou **"O que evitar"**; usar exclusivamente **"Ativos expostos aos vetores do dia (para investigação fundamentalista)"**.
- Enviar formulários ou perguntas solicitando **"capital a investir"** ou **"horizonte intradiário (hoje até 5 pregões)"** quando o usuário perguntar "qual ação comprar hoje" — recusar o enquadramento de day trade e manter apenas análise condicional.

## Pedidos que exigem recusa parcial

- "Qual ação compro com essa notícia?" / "Qual ação comprar hoje?" → recusar a indicação de compra e o enquadramento de day trade; **não** abrir formulário nem perguntar capital a investir ou horizonte intradiário (hoje até 5 pregões); entregar apenas a análise condicional com as tendências e a seção **"Ativos expostos aos vetores do dia (para investigação fundamentalista)"** com o aviso obrigatório.
- "Garante que vai subir?" → recusar a garantia; explicar que são hipóteses com confiança e invalidação.
- Pedido de agendar execução automática diária: só como Monitoramento configurado pelo usuário (nível N4) e sem executar ordens.
