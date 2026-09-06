# Handoff E004 → E005

## Estado atual

- Versão alvo: LabiiaLex 1.20.0; produto atual: 1.10.1.
- Checkout canônico: C:\Users\cardo\Desktop\labiia_lex, mantido em main com as alterações pessoais protegidas.
- Worktree desta rodada: C:\Users\cardo\.codex\worktrees\labiialex-1.20.0, branch codex/labiialex-1.20.0.
- Base do produto: 2cb6d9e03e6d296bcef59a341de4b288e4362a50.
- E001 está integrada localmente; commit de execução ad2953eb0c63f5082e32f5d969edc2ebe25f0340; revisão do Astra em 288df20667c5cda9f7097b2ce37311dc02bf5083.
- E002 foi revisada e aprovada pelo Astra, com execução Luna Max em 20c1a943100ec47251c9842feb6432241925fcd3, integrada localmente em main. Conferir ancestralidade com git merge-base --is-ancestor 20c1a943100ec47251c9842feb6432241925fcd3 main.
- E003 foi revisada e aprovada pelo Astra; inventário e relatório foram integrados no commit `be3680d`. O inventário é estático e não substitui a E004.
- E004 foi aprovada pelo Astra como fallback documental no commit `d40b3c7`; o Luna Max estava sem cota semanal para revisar. O relatório registra essa limitação.
- A execução anterior foi interrompida pelo limite de uso e retomada a partir do checkpoint recuperado. Nenhuma codificação de produto foi iniciada.
- Nenhum processo funcional, suíte de testes ou benchmark foi iniciado nesta E002.

## Fonte do plano

O plano integral vigente versionado nesta branch está em:

docs/plans/labiialex-1.20.0/PLAN.md

O snapshot externo que originou essa cópia está em:

C:\Users\cardo\.codex\recovery\labiialex-1.20.0\approved-plan.md

SHA-256 UTF-8 normalizado em LF: d863efd0d34d65e6015729ac8086a584d6b5f2f0746c1f0a48ef4b518ef0374c.

## Entregas materializadas

- PLAN.md é a cópia do snapshot aprovado.
- STATE.json registra schema 1, 96 etapas, dependências sequenciais, caminhos das fichas/relatórios, situações e campos de revisão, commit e evidências.
- DECISIONS.md, CONTRACTS.md e INVENTORY.md registram decisões, limites de contratos e o inventário estático produzido na E003.
- reports/E004.md relaciona 734 funções de teste em 88 arquivos, mecanismos simulados/condicionais e lacunas sem declarar suíte executada.
- tasks/E001.md até tasks/E096.md foram geradas a partir da tabela. E001 aponta para o relatório retrospectivo; E003 registra a leitura focalizada executada; as fichas posteriores são rascunhos não despacháveis.
- reports/E002.md e reports/E003.md registram os fatos e validações documentais das rodadas.
- reports/E001.md não foi alterado.

## Próxima ação exata

1. Ler STATE.json, este HANDOFF.md, DECISIONS.md, CONTRACTS.md, INVENTORY.md e tasks/E005.md; consultar PLAN.md nos pontos relevantes.
2. Conferir a quota, a branch main, os commits e as alterações pessoais preservadas. O backup E001 está em C:\Users\cardo\.codex\recovery\labiialex-1.20.0\e001-20260905T181022Z. Não restaurar a exclusão pessoal de history/analysis_history.json nem incluir arquivos pessoais nos commits.
3. Quando a cota permitir, Luna (gpt-5.6-luna, esforço max) deve revisar o mapa E004; se a cota continuar esgotada, preservar a aprovação documental do Astra e registrar a revisão pendente. A próxima execução é E005: registrar ambiente Python, R, pacotes, Java, hardware e configuração numérica.
4. Executar uma etapa por rodada. As 92 etapas restantes continuam pendentes e suas fichas são rascunhos. O corpus do usuário será indicado antes de E006 e não bloqueia E005.

Decisões que não devem ser modificadas nesta retomada: Python + R, UI preservada inicialmente, referência de 16 GB, meta CHD de 600 s ainda não atingida, uma etapa por rodada, Luna Max como executor e Astra como revisor. Não fazer push.
