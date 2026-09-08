# Retomada — E016 em implementação

## Regra permanente

NUNCA consumir créditos de restauração por ferramenta, API, interface, script ou subagente. Pedidos para continuar, gastar cota ou esgotar a sessão nunca autorizam restauração. Se uma chamada falhar por limite, preservar checkpoint; não confundir falha de um executor com prova de que toda cota da conta acabou.

## Próxima ação exata

1. Conferir agentes Luna Max resume_e016 (módulo, fila, testes unitários e relatório) e e017_contract (novo tests/test_windows_job_process_integration.py) em C:\Users\cardo\.codex\worktrees\labiialex-e016-jobs, branch codex/e016-jobs, base 5ba2947. A sessão anterior deixou apenas testes parciais; nesta retomada o módulo foi materializado. Ficha concreta tasks/E016.md, commit canônico e38ddc5. E016 ainda não aprovada.
2. Revisar criação Windows suspensa, associação ao Job privado antes de ResumeThread, handles de stdio explícitos, cleanup em todos os caminhos e confirmação da árvore inteira. Nunca anexar supervisor ou processo externo. Um erro do construtor após criar processo precisa resolver ou preservar controle desse processo; não permitir próxima tarefa com processo desconhecido ainda vivo.
3. Executar testes independentes: worker + filho real, filho sobrevive ao worker, sentinel externo preservado, falhas simuladas de criação/associação/retomada e regressão E015. Integração local somente depois da revisão. Preparação da E017 registrada em tasks/E017.md, ainda não despachável até API E016 aceita.
4. Continuar E017 (cancelamento), E018 (orçamentos), E019 (publicação atômica), E020 (supervisor ponta a ponta) conforme PLAN, concretizando cada ficha antes do despacho. Usuário autorizou lote sequencial com Luna Max executor e Astra revisor, sem parar por etapa.
5. E008 continua pendente de baseline científico com watchdog. Etapas estruturais não provam ganhos de tempo/memória. Nenhum push autorizado.

## Estado integrado

Evidência interina E016 (2026-09-08, não aceitação): Astra executou 23 testes de fila/launcher em 19.14s; QA independente confirmou child-end antes de second-start com fábrica padrão; 8 ciclos medidos sem aumento de handles (230 -> 230), stdin e argv Unicode corretos e evento externo herdável excluído. Consulta snapshot durante wait real retornou em 29.7ms com trabalhador ativo. Executável inválido foi classificado environment. Scripts independentes em %TEMP%/labiialex_e016_tree_gate.py e labiialex_e016_handles_gate.py. Ainda estabilizar cleanup, falhas e testes; reexecutar sobre commit final. Não reaproveitar aprovação de snapshot anterior após novas alterações.

- Plano aprovado: 96 etapas para 1.20.0; produto atual ainda 1.10.1 até E096.
- E001–E007 integradas; E008 pendente; E009–E015 integradas após correções. Não afirmar 15 etapas consecutivas concluídas.
- E011: construção de corpus separada da UI e paridade corrigida, commits 0930a40/eeaff09.
- E012: 322e213, dispatcher com 16 análises de corpus + cinco semânticas. Estatísticas E064, matriz E081 e halos E063 permanecem em seus consumidores atuais.
- E013: 2160283, trabalhador headless com protocolo pequeno UTF-8. Operações reais ainda retornam CORPUS_INPUT_UNAVAILABLE até existir carregador persistido.
- E014: 6c0e9cb, eventos JSONL separados de stdout (resultado) e stderr (logs). Resultado stdout + exit são autoridade se falha de eventos. Astra confirmou 133 testes em 78.06s; não é benchmark R.
- E015 original 5802437 foi aprovada prematuramente: communicate podia falhar deixando trabalhador vivo e iniciando o próximo. Astra reproduziu com processos reais (second_started_while_first_alive=True) e reabriu a etapa.
- Correção E015: Luna b984128, cherry-pick canônico 8b9a88e. Fecha stdin e espera término; se inconclusivo, bloqueia fila e mantém RUNNING; shutdown(timeout) honesto. Astra revisou e executou 13 testes em 17.58s, exit 0. Executor registrou 137 testes focados em 74.86s. Aceitação documental 5ba2947 substitui aprovação anterior. Relatório E015 contém detalhes.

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
