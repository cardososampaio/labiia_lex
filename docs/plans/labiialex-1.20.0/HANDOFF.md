# Retomada — E012 em execução

## Regra permanente

NUNCA consumir créditos de restauração, por ferramenta, API, interface, script ou subagente. Reservas e resets são decisão exclusiva do usuário. Pedidos para continuar ou gastar a cota não autorizam restauração. Ao atingir limite real, preservar o estado e parar.

## Estado confirmado

- Plano aprovado: 96 etapas para 1.20.0; VERSION permanece 1.10.1.
- E001–E007 integradas. E008 pendente: pré-voo realizado, benchmark científico com watchdog ainda não executado. Não afirmar metas de memória/tempo atingidas.
- E009 corrigida: contratos JSON validados. E010 corrigida: estados e categorias de erro. Ver relatórios respectivos.
- E011 corrigida pelo Luna Max, integrada em main no commit 0930a40. Parser sem UI, strict/legacy preservados; comparação independente com original em quatro cenários. Suíte ampliada canônica: 137 passed in 8.23s. Revisão Astra; não há parecer secundário Luna da E011.
- E012: Luna Max recebeu extração do despacho para registro único sem dependência gráfica. Revisar paridade de parâmetros e integração real com UI antes de aceitar.
- Autorização atual: prosseguir sequencialmente com Luna Max executor e Astra revisor, sem parar após cada etapa, usando apenas cota disponível. Sem push.

## Próxima ação

1. Conferir STATE.json, git status e worktrees; localizar trabalho parcial E012 antes de iniciar outro executor.
2. E012 parte de main eeaff09; executor solicitado na branch codex/e012-dispatch em nova worktree. Não assumir commit pronto. Consultar agente implement_e012 ou arquivos/diff reais.
3. Comparar despacho anterior em src/ui/main_window.py com novo núcleo: todos os tipos, parâmetros/defaults, executor R configurado, paths e metadados. UI conserva apresentação/histórico/agendamento.
4. Executar testes focados e integrar somente arquivos revisados em main. Atualizar STATE/relatório/handoff.
5. Concretizar E013 (entrada do trabalhador sem UI) a partir da API entregue pela E012; depois E014 eventos/logs, conforme PLAN. Fichas futuras são rascunhos.

## Preservação e caminhos

- Canônica: C:\Users\cardo\Desktop\labiia_lex. Terminar em main, HEAD == main, main.py visível e VERSION correta.
- Alterações pessoais: config.json; exclusão de history/analysis_history.json; pastas Artigo metodológico, IAtexto e Corpus para testes. Não incluir em commits nem restaurar a exclusão.
- config.json SHA-256 observado: 4ff5ca392bec859b0f0a3de20def1c2ad855c555c6d1433874d837a9d864575f.
- Correção documental anterior não commitada: reports/E005.md (104 distribuições Python, 42 pacotes R). Preservar.
- Backup: C:\Users\cardo\.codex\recovery\labiialex-1.20.0\e001-20260905T181022Z.
- Worktrees antigas labiialex-1.20.0 e labiialex-contracts-review não são fontes atuais automaticamente; branches divergiram por cherry-picks.
- Python: C:\Users\cardo\Desktop\labiia_lex\venv\Scripts\python.exe; PYTEST_DISABLE_PLUGIN_AUTOLOAD=1.
- Corpus para testes: 59 arquivos em quatro grupos. Não versionar conteúdo nem deduplicar silenciosamente.

## Plano e evidências

PLAN.md conserva o plano aprovado. SHA-256 UTF-8/LF: d863efd0d34d65e6015729ac8086a584d6b5f2f0746c1f0a48ef4b518ef0374c. Snapshot: C:\Users\cardo\.codex\recovery\labiialex-1.20.0\approved-plan.md.

Consultar relatórios individuais para evidência histórica; este arquivo substitui instruções antigas de retomada. Python + R, métodos científicos e UI permanecem preservados; desempenho exige medição posterior.
