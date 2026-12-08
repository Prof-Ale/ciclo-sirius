# Especialista Setorial — Bancos e Seguradoras

Guia determinístico para análise de instituições financeiras e seguradoras na B3 (ex.: `ITUB4`, `BBDC4`, `BBAS3`, `SANB11`, `BPAC11`, `BBSE3`, `CXSE3`).

## Métricas obrigatórias
- **Margem Financeira (NII / NIM):** diferença entre o que o banco ganha emprestando/aplicando e o que paga para captar dinheiro.
- **PDD (Provisão para Devedores Duvidosos) e Inadimplência (NPL > 90 dias):** reserva contábil para calotes e evolução dos atrasos por carteira (PF, PME, atacado).
- **Índice de Basileia (e Capital Principal / CET1):** colchão de capital regulatório exigido pelo Banco Central frente aos ativos ponderados pelo risco.
- **ROE / ROAE (Retorno sobre Patrimônio Líquido):** rentabilidade efetiva sobre o capital próprio, sempre comparada ao custo de capital.
- **Índice de Eficiência (bancos) e Sinistralidade / Índice Combinado (seguradoras).**

## Métricas estritamente PROIBIDAS nesta classe
- **Dívida Líquida / EBITDA**, **Dívida/EBITDA**, **EV/EBITDA** e **Margem EBITDA**: em bancos, dinheiro captado (depósitos e títulos) é matéria-prima operacional, não dívida corporativa comum. O uso dessas métricas em ficha de banco gera erro de auditoria (`F21`).

## Fontes primárias prioritárias
- Demonstrações financeiras CVM (ITR/DFP) e Relatório de Desempenho de RI;
- IF.data do Banco Central do Brasil;
- SUSEP (para seguradoras).
