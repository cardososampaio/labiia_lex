# Retomada — E037 integrada; preparar E038

## Regra permanente

NUNCA consumir créditos de restauração por ferramenta, API, interface, script ou subagente. Pedidos para continuar, gastar cota ou esgotar a sessão nunca autorizam restauração. Se uma chamada falhar por limite, preservar checkpoint; não confundir falha de um executor com prova de que toda cota da conta acabou.

## Próxima ação exata

1. E016 foi integrada em `main` no commit `c9bc244`. O launcher Windows cria trabalhador suspenso, associa ao Job privado antes de retomar, restringe handles herdados e aguarda a árvore completa. Não anexar supervisor ou processo externo.
2. Reexecutar a suíte focalizada se o código E016 for alterado; a aceitação atual tem 34 testes em 19,78 s, py_compile e diff-check, mais gates reais de árvore, handles, Unicode, snapshot responsivo e exit code 259. Não confundir com benchmark R/CHD.
3. E017 foi integrada em `main` no commit `0e70a21`: sinal cooperativo, escalada somente no Job próprio, corridas terminalizadas e identificação de arquivos incompletos.
4. E018 foi integrada em `main` no commit `de15b3f`: monitor de `MeterLimits` na fila, relatório `performance.json`, parada por recurso e estado bounded para excedente/indisponibilidade.
5. E019 foi integrada em `main` no commit `3f715f7`: `result.json` publicado por temporário, `fsync` e `os.replace`; falha não deixa resultado parcial.
6. E020 foi integrada em `main` no commit `9de465a`: gates reais de sucesso, erro, cancelamento cooperativo e morte do trabalhador com reap confirmado.
7. E021 foi integrada em `main` no commit `b31dcbf`: esquema SQLite versionado com migração não destrutiva e recusa de versões futuras.
8. E022 foi integrada em `main` no commit `51bcc3d`: schema v2 persiste documentos, metadados, segmentos, ordem, origem e IDs com round-trip e migração v1.
9. E023 foi integrada em `main` no commit `d3bd427`: consultas SQL exatas por UCE/forma e índices apropriados, com fallback legado.
10. E024 foi integrada em `main` no commit `eaa2320`: `save_corpus` confirma pendências incrementais, reconstrói tabelas em `BEGIN IMMEDIATE` com `executemany` em lotes e faz rollback integral em erro. Focal: 46 testes; suíte: 970 passados, 3 ignorados e 1 aviso.
11. E025 foi integrada em `main` no commit `830e8f8`: `PreparationRevision` separa fingerprints de fonte, extração, preparação e análise, valida `revision_id` e calcula derivados downstream a invalidar. Focal: 6 testes; suíte: 976 passados, 3 ignorados e 1 aviso.
12. E026 foi integrada em `main` no commit `a4779a0`: `iter_uces` e `iter_occurrences` usam cursores paginados; `load_corpus(load_occurrence_index=False)` mantém ocorrências no SQLite e preserva v1. Focal: 46 testes; suíte: 982 passados, 3 ignorados e 1 aviso.
13. E027 foi integrada em `main` no commit `871e307`: `build_dtm` usa ocorrências persistidas e consulta texto apenas para UCEs sem cobertura; a regressão final passou com 983 testes, 3 ignorados e 1 aviso.
14. E028 foi integrada em `main` no commit `d2d55cc`: contagens e presença têm MatrixMarket separado, mapas UCE/termo e manifesto; a suíte passou com 986 testes, 3 ignorados e 1 aviso.
15. E029 foi integrada em `main` no commit `fc78388`: `MatrixCache` grava CSR em `.npz` e manifesto JSON por chave determinística de revisão/etapa/parâmetros, valida a revisão completa na leitura e limpa publicação parcial. Focal: 13 testes; suíte completa: 989 passados, 4 ignorados e 1 aviso.
16. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
17. E030 foi integrada em `main` no commit `acf9c79`: reabertura prioriza o SQLite persistido, mantém snapshot como fallback explícito, fecha conexões anteriores e remove somente bancos temporários. Focal: 41 testes; suíte completa: 992 passados, 5 ignorados e 1 aviso.
18. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
19. E031 foi integrada em `main` no commit `e50b9f9`: `file_selection.py` centraliza descoberta/normalização; pastas não truncam após 500 arquivos; pastas, ZIPs e seleção múltipla publicam contadores de solicitado, selecionado, importado, falho, ignorado e truncado, com 997 testes completos passando, 4 ignorados e 1 aviso.
20. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
21. E032 foi integrada em `main` no commit `16de5fc`: importadores tabulares preservam fronteiras por linha, texto e campos; cabeçalhos homônimos recebem sufixos estáveis; metadados declaram `document_count` e `document_boundary`; suíte completa com 998 passados, 5 ignorados e 1 aviso.
22. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
23. E033 foi integrada em `main` no commit `d1e49ab`: DOCX preserva a ordem de parágrafos/tabelas, ODT evita duplicação de itens de lista e ZIP mantém `archive_path`; suíte completa com 1002 passados, 4 ignorados e 1 aviso.
24. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
25. E034 foi integrada em `main` no commit `cbbb393`: PDF grava páginas em arquivo temporário JSONL e relê uma por vez (`page_buffer_pages=1`), preservando texto/marcadores; margens temporais de testes de processo foram estabilizadas; suíte completa com 1002 passados, 5 ignorados e 1 aviso.
26. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
27. E035 foi implementada em `main` no commit `a144859`: executor compartilhado mantém no máximo dois extratores pendentes, limita o orçamento a dois, preserva a ordem de pastas/ZIPs, captura falhas por arquivo e publica `max_parallel_extractors`; suíte completa com 1012 passados, 3 ignorados e 1 aviso.
28. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
29. E036 foi implementada em `main` no commit `2d3e102`: `PreparationPipeline` nomeia e categoriza limpeza, léxico e normalização; `CorpusCleaner` preserva a ordem e registra as opções executadas; suíte completa com 1015 passados, 3 ignorados e 1 aviso.
30. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
31. E037 foi integrada em `main` no commit `fe9e04b`: `Corpus.segment_text` percorre UCEs com cursores absolutos, preserva os cortes anteriores e elimina cópias repetidas do restante. Focal: 47 passados; suíte completa: 1017 passados, 3 ignorados e 1 aviso.
32. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.
33. Preparar e despachar E038 para integrar preparação opcional e cache por etapa. A E038 ainda não foi iniciada.

## Estado integrado

Evidência E016 (2026-09-08): Astra executou novamente 34 testes focalizados em 19,78 s no worktree final, com compilação e diff-check. QA independente confirmou child-end antes de second-start com fábrica padrão; 8 ciclos medidos sem aumento de handles (230 -> 230), stdin e argv Unicode corretos, evento externo herdável excluído e snapshot responsivo (29,7 ms). Executável inválido foi classificado como environment. Integração canônica: `c9bc244`.

Evidência E017 (2026-09-08): `tests/test_cancellation_integration.py` passou com 4 testes em 3,26 s; regressão combinada de contratos, trabalhador, fila, Job Object e cancelamento passou com 162 testes em 51,03 s. A escalada real preservou sentinel externo e a finalização terminal não foi sobrescrita por resultado tardio. Integração canônica: `0e70a21`.

- Plano aprovado: 96 etapas para 1.20.0; produto atual ainda 1.10.1 até E096.
- E001–E007 integradas; E008 pendente; E009–E023 integradas após correções. Não afirmar 23 etapas consecutivas concluídas porque E008 permanece pendente.
- E011: construção de corpus separada da UI e paridade corrigida, commits 0930a40/eeaff09.
- E012: 322e213, dispatcher com 16 análises de corpus + cinco semânticas. Estatísticas E064, matriz E081 e halos E063 permanecem em seus consumidores atuais.
- E013: 2160283, trabalhador headless com protocolo pequeno UTF-8. Operações reais ainda retornam CORPUS_INPUT_UNAVAILABLE até existir carregador persistido.
- E014: 6c0e9cb, eventos JSONL separados de stdout (resultado) e stderr (logs). Resultado stdout + exit são autoridade se falha de eventos. Astra confirmou 133 testes em 78.06s; não é benchmark R.
- E015 original 5802437 foi aprovada prematuramente: communicate podia falhar deixando trabalhador vivo e iniciando o próximo. Astra reproduziu com processos reais (second_started_while_first_alive=True) e reabriu a etapa.
- Correção E015: Luna b984128, cherry-pick canônico 8b9a88e. Fecha stdin e espera término; se inconclusivo, bloqueia fila e mantém RUNNING; shutdown(timeout) honesto. Astra revisou e executou 13 testes em 17.58s, exit 0. Executor registrou 137 testes focados em 74.86s. Aceitação documental 5ba2947 substitui aprovação anterior. Relatório E015 contém detalhes.
- E016: Luna materializou `src/core/windows_job_process.py`, integração da fábrica padrão da fila e testes unitários/integração. Commit do worktree `add43dd`, cherry-pick canônico `c9bc244`; aceitação Astra registrada no STATE e relatório E016. Cancelamento é deliberadamente reservado à E017.
- E017: `SerialExecutionQueue.cancel`, marcador privado, consulta no trabalhador, escalada `TerminateJobObject` e proteção contra resultado tardio. Commit canônico `0e70a21`; relatório E017 registra 162 testes de regressão.
- E018: `MeterLimits` opt-in integrado à fila, monitor por trabalhador, `performance.json` atômico, parada por limite e estado `resources` para excedente/indisponibilidade. Relatório E018 registra 950 testes da suíte completa e 33 focados. E019 é a próxima etapa.
- E019: publicação atômica do `result.json` por temporário, `fsync` e `os.replace`, com limpeza de temporário e falha de persistência explícita. Relatório E019 registra 952 testes da suíte completa e 25 focados. E020 é a próxima etapa.
- E020: gate headless real em `tests/test_supervisor_e2e.py` para sucesso, erro científico, cancelamento cooperativo e morte/reap com tarefa seguinte. Relatório E020 registra 955 testes da suíte completa e 24 focados. E021 é a próxima etapa.
- E021: `sqlite_schema.py` registra `user_version`, `APPLICATION_ID` e `schema_meta`, migra bancos legados sem apagar linhas e rejeita versões futuras. Relatório E021 registra 959 testes da suíte completa e 48 focados. E022 é a próxima etapa.
- E022: schema v2 adiciona `ucis` e colunas de relação/ordem em `uces`; `Corpus` reconstrói documentos, metadados, segmentos e IDs ao reabrir. Relatório E022 registra 961 testes da suíte completa e 50 focados. E023 é a próxima etapa.
- E023: consultas `get_uce_form_counts`/`get_form_uce_counts` usam SQL indexado quando conectado e fallback legado em memória. Relatório E023 registra 964 testes da suíte completa e 40 focados. E024 é a próxima etapa.
- E024: `save_corpus(batch_size=...)` confirma a transação incremental pendente, grava UCI/UCE/formas/ocorrências/metadados com `executemany` limitado e desfaz todos os deletes/inserts quando uma etapa falha. Relatório E024 registra 970 testes da suíte completa e 46 focados; a próxima etapa é E025.
- E025: `PreparationRevision` fornece fingerprints estáveis e política de invalidação seletiva; mudanças apenas na preparação preservam extração, e a serialização recusa `revision_id` adulterado. Relatório E025 registra 976 testes da suíte completa e 6 focados; a próxima etapa é E026.
- E026: `Corpus` expõe acesso paginado a textos e ocorrências e pode abrir um banco sem materializar `idformesuces`; consultas por UCE/forma continuam SQL e o filtro de bancos v1 foi preservado. Relatório E026 registra 982 testes da suíte completa e 46 focados; a próxima etapa é E027.
- E027: `TextProcessor.build_dtm` constrói a matriz esparsa pelas linhas de `uce_formes`, preserva o fallback para cobertura parcial e não pede texto no banco lazy quando o índice é completo. Relatório E027 registra 983 testes da suíte completa; a próxima etapa é E028.
- E028: `TextProcessor` separa `presence_matrix` da DTM de contagens e exporta ambos sem densificar, com mapas 1-based e manifesto de dimensões/semântica. Relatório E028 registra 986 testes da suíte completa e 86 focados; a próxima etapa é E029.
- E029: `MatrixCache` fornece cache regenerável CSR por chave de fonte/extração/preparação e parâmetros, com manifesto autocontido, validação de integridade, `fsync`/`os.replace`, invalidação e poda. Relatório E029 registra 989 testes da suíte completa, 4 ignorados e 13 focados; a próxima etapa é E030.
- E030: `ProjectManager` prioriza o SQLite persistido na reabertura e a UI distingue bancos temporários de bancos de projeto; `Corpus.connect` fecha a conexão anterior. Relatório E030 registra 992 testes da suíte completa, 5 ignorados e 41 focados; a próxima etapa é E031.
- E031: `file_selection.py` unifica descoberta recursiva e seleção múltipla, remove o corte rígido de 500 arquivos, contabiliza itens ignorados e mantém falhas individuais visíveis. `FolderImporter`, `ZipImporter` e `ImportDialog` publicam o contrato de contagem; relatório E031 registra 997 testes completos, 4 ignorados, 1 aviso e 61 focados; a próxima etapa é E032.
- E032: `XLSXImporter` preserva a unidade documental por linha, mantém texto/campos e deduplica cabeçalhos homônimos com sufixos estáveis. Relatório E032 registra 998 testes completos, 5 ignorados, 1 aviso e 58 focados; a próxima etapa é E033.
- E033: `DOCXImporter` mantém a ordem de blocos, `ODTImporter` não duplica listas e `ZipImporter` preserva o caminho interno dos membros. Relatório E033 registra 1002 testes completos, 4 ignorados, 1 aviso e 63 focados; a próxima etapa é E034.
- E034: `PDFImporter` reduz retenção intermediária com arquivo temporário por página e publica a estratégia de buffer; teste de processo recebeu apenas margens mais largas contra agendamento lento. Relatório E034 registra 1002 testes completos, 5 ignorados, 1 aviso e 61 focados; a próxima etapa é E035.
- E035: `parallel_extraction.py` limita a dois os futuros de extração e preserva a ordem de entrada; `FolderImporter` e `ZipImporter` publicam o orçamento efetivo e mantêm falhas por arquivo. Relatório E035 registra 1012 testes completos, 3 ignorados, 1 aviso e 15 focados; a próxima etapa é E036.
- E036: `PreparationPipeline` explicita as etapas de limpeza, léxico e normalização, mantendo a ordem anterior e registrando escolhas habilitadas. Relatório E036 registra 1015 testes completos, 3 ignorados, 1 aviso e 59 focados; a próxima etapa foi E037.
- E037: `Corpus.segment_text` usa cursores absolutos e auxiliares privados de busca de corte, preservando os métodos públicos legados e a paridade de saída. Relatório E037 registra 1017 testes completos, 3 ignorados, 1 aviso e 47 focados; a próxima etapa é E038.

## Caminhos e preservação

- Canônica: C:\Users\cardo\Desktop\labiia_lex, branch main, HEAD == main, main.py visível, VERSION 1.10.1.
- Worktree E016: C:\Users\cardo\.codex\worktrees\labiialex-e016-jobs. main pode estar adiante por commits documentais; não presumir fast-forward.
- Worktree correção E015: C:\Users\cardo\.codex\worktrees\labiialex-e015-reaping, commit b984128; integrado por cherry-pick. Worktrees e014-events, e012-dispatch, contracts-review e 1.20.0 são anteriores; não usar como fonte atual automaticamente. e014-events tem cópia antiga não commitada da fila E015 que NÃO contém a correção.
- Pessoais preservados: config.json, exclusão history/analysis_history.json, Artigo metodológico, IAtexto e Corpus para testes. Não restaurar a exclusão nem incluir conteúdo pessoal no Git.
- config.json SHA-256: 4ff5ca392bec859b0f0a3de20def1c2ad855c555c6d1433874d837a9d864575f.
- Alteração documental anterior não commitada: reports/E005.md (104 distribuições Python e 42 pacotes R). Preservar.
- Python: C:\Users\cardo\Desktop\labiia_lex\venv\Scripts\python.exe; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1, PYTHONPATH apontado ao worktree testado.
- Corpus para testes: 59 arquivos em quatro grupos. Não versionar textos nem deduplicar silenciosamente.
- Backup inicial: C:\Users\cardo\.codex\recovery\labiialex-1.20.0\e001-20260905T181022Z.

## Plano e limites

PLAN.md aprovado, SHA-256 UTF-8/LF d863efd0d34d65e6015729ac8086a584d6b5f2f0746c1f0a48ef4b518ef0374c. Snapshot C:\Users\cardo\.codex\recovery\labiialex-1.20.0\approved-plan.md. Python + R e métodos científicos preservados. Nenhum teste estrutural substitui execução científica R/CHD com corpus, benchmark ou validação de instalação limpa Windows 11 com Defender. Este handoff substitui checkpoints antigos; detalhes históricos ficam nos relatórios e Git.
