# Retomada — E051 integrada; preparar E052

## Regra permanente

Nunca consumir, resgatar ou acionar créditos de restauração por ferramenta, API, interface, script, automação ou subagente. A gestão das reservas pertence exclusivamente ao usuário. Se a cota desta sessão terminar, preservar este checkpoint e parar sem reset.

## Estado atual

- Plano aprovado: 96 etapas para a linha 1.20.0; produto local permanece em 1.10.1 até a E096.
- E001–E007 e E009–E051 estão integradas no checkout canônico. E008 continua pendente porque exige baseline científico com watchdog e não deve ser inventada a partir de testes estruturais.
- Próxima etapa: E052. Não iniciar E052 automaticamente nesta retomada.
- E038: cache separado de extração/preparação, commit `21116d2`.
- E039: cancelamento cooperativo do preview, commit `7f96a53`, correção de compatibilidade em `df13640`.
- E040: benchmark de importação com contagens, RSS, duração e falhas, commit `47f6a1c`.
- E041: referências determinísticas simple/double/document, commit `42da37e`.
- E042: diário atômico das fases classification/profiles/afc/presentation, commit `f12e9ed`.
- E043: agregação de linhas por classe reutilizada entre perfis e AFC, commit `114e651`.
- E044: perfis locais calculados sob demanda quando o R nativo não os fornece, commit `9e5f107`.
- E045: falhas environment/resources/cancelled não entram em fallback silencioso, commit `a9cc4af`.
- E046: timeout configurável e callback de progresso para CHD, commit `3e27b3e`.
- E047: scripts R emitem `phase_timings.csv` e CHD registra divisão/realocação, commit `bc29556`.
- E048: CHD R evita `which(..., arr.ind=TRUE)` e sua matriz intermediária, commit `b20cfe6`.
- E049: laço de realocação R pré-aloca movimentos e deltas, commit `41ce0d3`.
- E050: AFC esparsa com `LinearOperator`/`svds`, limite `ca_max_dense_cells` e cortes CSR sem `.toarray()`, commit `cf75646`.
- E051: recuperação de apresentação CHD por manifesto, com callback limitado aos arquivos visuais ausentes e teste de falha simulada, commit `89f1ae8`.

## Preparação já presente no checkout

O commit `bafc034` contém helpers de blocos esparsos, bundle `.npz`, paginação KWIC, guarda de memória do LDA, cancelamento de layout e manifesto de diagnósticos. Eles são preparação técnica para E052–E070; não foram registrados como etapas concluídas neste handoff porque esta retomada encerrou somente a E051. Cada etapa futura deve revisar esses helpers e executar seu próprio gate científico antes de ser marcada como integrada.

## Validação do lote

- Focal E038–E051 passou conforme os relatórios correspondentes em `reports/`.
- A primeira suíte completa encontrou uma regressão de compatibilidade em E039: `1036 passed, 3 skipped, 1 failed`. A falha foi corrigida em `df13640`; a suíte completa final passou com `1037 passed, 3 skipped, 1 warning` em 373,80 s.
- Rscript não estava disponível nesta máquina; a instrumentação R foi validada estruturalmente, não por execução científica R.
- Nenhum benchmark científico de tempo/memória do corpus real foi declarado. Isso permanece na E008 e nas E094–E095.

## Preservação e checkout

- Pasta canônica: `C:\Users\cardo\Desktop\labiia_lex`; deve terminar em `main`, com `main.py` visível e sem push remoto.
- Preservar sem adicionar ao Git: `config.json` (SHA-256 `4ff5ca392bec859b0f0a3de20def1c2ad855c555c6d1433874d837a9d864575f`), exclusão intencional de `history/analysis_history.json`, `Artigo metodológico/`, `Corpus para testes/` e `IAtexto/`.
- Não editar `C:\Users\cardo\Desktop\lexianalyst`. Não reintroduzir análises aposentadas, SVO ou redes antigas.
- Antes da próxima entrega, confirmar `git branch --show-current`, `git rev-parse HEAD`, `git rev-parse main`, versão em `VERSION`, `main.py`, `git lfs ls-files` e `git status --short`.

## Comandos de retomada

```powershell
cd C:\Users\cardo\Desktop\labiia_lex
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
$env:PYTHONPATH=(Get-Location).Path
py -3 -m pytest -q
py -3 -m py_compile main.py src\ui\main_window.py src\analysis\reinert\correspondence.py
rg -n "retired_analyses|RETIRED_ANALYSIS_TYPES|ground_truth_iramuteq|compare_iramuteq|analisador_rede_textual|Desktop\\analisador\\lexianalyst" .
git diff --check
```
