# Inventário da versão 1.20.1

Base: `main` @ `b9b28557f0ff9ea1eeda4682bc0bc5288b6254ce` (checkpoint 1.20.0; árvore de produto idêntica a `73613d3`).

Este inventário foi produzido por leitura estática do checkout canônico e por execução dos comandos registrados em `reports/D1-D5-adjudicacao.md`. Não substitui o inventário da 1.20.0 (`docs/plans/labiialex-1.20.0/INVENTORY.md`), que permanece válido para a arquitetura geral.

## Matriz de revisão (arquivo × decisão)

| Arquivo / área | Responsabilidade | Consumidores principais | Contrato preservado | Cobertura de testes | Risco | Decisão |
|---|---|---|---|---|---|---|
| `main.py` | Entrada CLI/GUI, self-test | usuário, empacotador | sim | self-test, e2e | baixo | manter |
| `LabiiaLex.pyw` | Entrada Windows GUI | usuário | sim | — | baixo | manter |
| `src/core/corpus.py` | Corpus, SQLite, ocorrências | `text_processor`, análises, UI | sim (row-value mantém linhas/ordem) | `test_dtm_occurrences`, suíte | médio | corrigir (P1-A, P1-C) |
| `src/core/text_processor.py` | DTM | análises, LDA, CHD | sim | `test_dtm_occurrences`, suíte | médio | corrigir (P1-B) |
| `src/core/r_executor.py` | Execução R | 12 módulos de análise, pipeline | ampliado sem quebra (parâmetros opcionais) | novo `test_r_executor_exit_policy` | médio | corrigir (P0-B) |
| `src/visualization/r_integration/r_bridge.py` | Bridge R, pacotes | self-test, UI, análises | sim | novo `test_r_bridge_packages` | médio | corrigir (P0-B/P0-C) |
| `src/analysis/reinert/correspondence.py` | AFC densa/esparsa | `reinert/engine.py` (fallback CHD) | sim (matemática idêntica) | `test_reinert_sparse_ca` | baixo | corrigir (P0-A) |
| `src/analysis/reinert/engine.py` | Motor Reinert portado | `chd_reinert` (fallback) | sim | suíte | baixo | manter |
| `src/analysis/__init__.py` | Fachada de análises | UI, dispatcher | sim (API pública inalterada) | suíte, medição de import | baixo-médio | corrigir (P1-D) |
| `src/core/analysis_dispatch.py` | Dispatch lazy | UI, testes | sim | `test_semantic_*` | baixo | manter |
| `src/importers/pdf_importer.py` | Importação PDF | UI, folder importer | sim | suíte de importadores | baixo | corrigir (P1-E) |
| `src/importers/base_importer.py` | Base de importadores | todos importadores | sim | suíte | baixo | corrigir (P1-E) |
| `src/analysis/chd_reinert.py` | CHD nativa + fallback | UI, matriz | sim | suíte, LDA/CHD | alto | não tocar |
| `src/analysis/similitude/*` | Similitude R/igraph | UI | sim | suíte | alto | não tocar |
| `src/analysis/topic_modeling.py` | LDA R | UI, self-test | sim | `test_semantic_services` | médio | não tocar (coberto por P0-B) |
| `Rscripts/*` | Pipelines R | executor | sim | testes R quando disponíveis | alto | não tocar |
| `src/ui/*` | Interface | usuário | sim | `test_ui`, smoke | médio | não tocar (exceto imports via P1-D) |
| `installer/*`, `labiialex_app.spec` | Build | release | sim | `test_installer_runtime_contract` | médio | atualizar versão (F9) |
| `resources/gephi_runner`, `resources/jre17` | Java/Gephi | layout | não tocar (LFS) | self-test | baixo | manter |
| `tests/*` | Suíte | CI local | sim | — | baixo | estender onde indicado |
| `docs/plans/labiialex-1.20.0/STATE.json` | Estado 1.20.0 | retomada | sim | parse JSON | nulo | corrigir (P0-D) |

## Caches, histórico, supervisão, cancelamento e recuperação

Revisados e mantidos: `src/core/matrix_cache.py`, `src/core/history.py`, `src/core/resource_lifecycle.py`,
`src/core/serial_execution_queue.py`, `src/core/artifact_manifest.py`, `src/core/windows_job_process.py`,
`src/core/supervisor*.py`. Nenhum apresentou defeito que justifique alteração agora; nenhum entrou no escopo da 1.20.1.

## Itens fora de escopo (com motivo)

- Motor CHD nativo e scripts R de visualização: contrato científico; qualquer mudança exigiria harness E008.
- R persistente, Rust/Go, reescrita de UI: sem medição de ponta a ponta que justifique.
- `pytest-xdist`: dependência nova não autorizada.
