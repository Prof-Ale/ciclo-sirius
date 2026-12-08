# Especialista Setorial — ETFs e BDRs

Guia determinístico para fundos de índice (ETFs) e certificados de depósito de empresas estrangeiras (BDRs) negociados na B3 (ex.: `BOVA11`, `IVVB11`, `SMAL11`, `AAPL34`, `MSFT34`).

## Métricas obrigatórias
- **Índice ou ativo-base replicado:** composição setorial, peso das maiores posições e moeda original.
- **Taxa de administração e *tracking error* (aderência ao índice, para ETFs).**
- **Variação cambial (USD/BRL ou moeda de origem):** explicar quanto do retorno em reais veio do ativo lá fora e quanto veio do dólar.
- **Liquidez na B3 e *spread* de compra/venda (formador de mercado):** essencial para evitar custo oculto na negociação.
- **Tributação e política de proventos:** ETFs locais normalmente reinvestem dividendos; BDRs repassam dividendos sujeitos a retenção na origem e taxa do depositário.

## Métricas estritamente PROIBIDAS nesta classe
- Aplicar **Dívida Líquida/EBITDA** diretamente sobre um ETF de índice amplo ou **vacância física** sobre ETF/BDR (gera erro de auditoria `F21`).

## Fontes primárias prioritárias
- Lâmina e regulamento do ETF na B3/CVM e site da gestora;
- Formulários 10-K / 10-Q (SEC) para o ativo-base de BDRs + BCB SGS 1 (Dólar).
