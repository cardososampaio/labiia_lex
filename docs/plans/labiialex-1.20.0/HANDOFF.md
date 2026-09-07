# Handoff E006 → E007

## Regra permanente de créditos

NUNCA consumir créditos de restauração: o usuário controla pessoalmente reservas e resets. Não chamar consume_usage_reset nem equivalentes. "Tenho créditos", "continue" ou "gaste tudo" não autorizam reset. A afirmação anterior de autorização pelo assistente era incorreta. Transmitir esta proibição aos subagentes. Lote atual autorizado até E010, utilizando apenas cota já disponível.

## Estado atual

- Versão alvo: LabiiaLex 1.20.0; produto atual: 1.10.1.
- Checkout canônico: C:\Users\cardo\Desktop\labiia_lex, mantido em main com as alterações pessoais protegidas.
- Worktree desta rodada: C:\Users\cardo\.codex\worktrees\labiialex-1.20.0, branch codex/labiialex-1.20.0.
- Base do produto: 2cb6d9e03e6d296bcef59a341de4b288e4362a50.
- E001 está integrada localmente; commit de execução ad2953eb0c63f5082e32f5d969edc2ebe25f0340; revisão do Astra em 288df20667c5cda9f7097b2ce37311dc02bf5083.
- E002 foi revisada e aprovada pelo Astra, com execução Luna Max em 20c1a943100ec47251c9842feb6432241925fcd3, integrada localmente em main. Conferir ancestralidade com git merge-base --is-ancestor 20c1a943100ec47251c9842feb6432241925fcd3 main.
- E003 foi revisada e aprovada pelo Astra; inventário e relatório foram integrados no commit `be3680d`. O inventário é estático e não substitui a E004.
- E004 foi aprovada pelo Astra como fallback documental no commit `d40b3c7`; o Luna Max estava sem cota semanal para revisar. O relatório registra essa limitação.
- E005 foi aprovada pelo Astra como fallback documental no commit `c08471f`; registrou o ambiente Windows/Python, hardware, manifests, Java e a ausência de Rscript no PATH desta sessão.
- E006 foi aprovada pelo Astra no commit `a9496d2`; o manifesto registra 59 arquivos em quatro grupos, com hashes e dimensões, sem incluir os textos no Git. A seleção do caso problemático principal ainda deve ser explicitada na E008.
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
- reports/E005.md registra que o corpus real ainda não foi indicado e que R não está no PATH desta sessão.
- reports/E006.md e `corpus-manifest-E006.json` registram a coleção fornecida pelo usuário e preservam as fontes em `Corpus para testes`.
- tasks/E001.md até tasks/E096.md foram geradas a partir da tabela. E001 aponta para o relatório retrospectivo; E003 registra a leitura focalizada executada; as fichas posteriores são rascunhos não despacháveis.
- reports/E002.md e reports/E003.md registram os fatos e validações documentais das rodadas.
- reports/E001.md não foi alterado.

## Próxima ação exata

E011 em execução no worktree `C:\Users\cardo\.codex\worktrees\labiialex-contracts-review` (base `891397b`). Há alterações parciais em `src/core/corpus_builder.py` e `src/ui/main_window.py`: corpo do parser movido para core e janela delegando. Comparação AST do corpo antigo/novo, normalizando acesso ao corpus e constante keep_caract, deu equivalente. Ainda não havia testes novos materializados no checkpoint desta anotação; NÃO integrar nem declarar E011 concluída sem caracterização e teste sem UI. Executor foi interrompido após longo período sem status e retomado com escopo reduzido a testes/referências. Conferir diff e estado real antes de retomar. Nenhum reset acionado.

ATUALIZAÇÃO E010: correção Luna Max integrada em main no commit `7ab085ac7567e9787107fd32bc1a7a90e280d713`. Astra revisou código e conformidade e confirmou 105 testes passando; o segundo Luna atingiu limite sem entregar parecer. Próxima etapa: corrigir E011 conforme auditoria em `reports/E011.md`; não avançar à E012 enquanto o builder importar MainWindow ou ignorar legacy. Não acionar reset. E008 segue pendente; última etapa contígua concluída permanece E007. O parágrafo seguinte descreve o checkpoint anterior, superado por esta atualização.

Checkpoint mais recente: E009 corrigida pelo Luna Max e integrada em main no commit de execução `c201121c95a26526337407542ac9a496e86d32bf`, com revisão independente e 72 testes focalizados passando. O worktree `labiialex-contracts-review` está integrado; não retomar código antigo do worktree `labiialex-1.20.0` sem sincronizar. E010 e E011 permanecem reabertas pelos achados abaixo. Próxima ação: corrigir E010, depois extrair de verdade o parser E011 e testar equivalência strict/legacy antes de E012. E008 permanece pendente; `last_integrated=E007` indica a última etapa contígua aceita, não ausência do código E009 em main.

1. Ler STATE.json, este HANDOFF.md, DECISIONS.md, CONTRACTS.md, INVENTORY.md e tasks/E007.md; consultar PLAN.md nos pontos relevantes.
2. Conferir a quota, a branch main, os commits e as alterações pessoais preservadas. O backup E001 está em C:\Users\cardo\.codex\recovery\labiialex-1.20.0\e001-20260905T181022Z. Não restaurar a exclusão pessoal de history/analysis_history.json nem incluir arquivos pessoais nos commits.
3. E007 foi implementada e revisada no commit `b99fd6a235040c4ae74be4c3c04aef38d8ebd60d`; a suíte focalizada passou com 8 testes e a sonda Windows confirmou RSS/CPU.
4. E008 está bloqueada: o pré-voo de Python/R/Java/corpus foi registrado em `reports/E008.md`, mas o executor ficou sem cota antes de criar o harness watchdog e executar a baseline. Retomar exatamente pela criação desse harness; não inventar métricas e não consumir créditos de restauração.
5. Revisão de retomada: E009-E011 foram reabertas. As aprovações anteriores eram prematuras. E009 aceita versões booleanas, IDs vazios e datas inválidas, sem desserialização de eventos/resultados; E010 classifica ausência de R como erro interno; E011 ainda importa a UI e ignora `strict=False`. Há código integrado, mas não critérios completos cumpridos. Corrigir e revisar essas etapas antes da E012. O executor Luna Max recebeu a correção E009 no worktree `C:\Users\cardo\.codex\worktrees\labiialex-contracts-review`, branch `codex/review-contracts-e009`; conferir estado real antes de retomar.

Decisões que não devem ser modificadas nesta retomada: Python + R, UI preservada inicialmente, referência de 16 GB, meta CHD de 600 s ainda não atingida, uma etapa por rodada, Luna Max como executor e Astra como revisor. Não fazer push.
