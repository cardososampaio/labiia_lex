# Handoff — LabiiaLex 1.20.1

- **Produto:** 1.20.1
- **Pasta canônica:** `C:\Users\cardo\Desktop\labiia_lex`
- **Entrada visível:** `C:\Users\cardo\Desktop\labiia_lex\main.py`
- **Branch final:** `main` (sem push, sem release)

## Commits

| Hash | Descrição |
|---|---|
| `73613d3` | base da 1.20.0 (antes do checkpoint) |
| `b9b2855` | **checkpoint 1.20.0** (`chore: checkpoint LabiiaLex 1.20.0`, commit vazio) |
| `7c23242` | plano e inventário da 1.20.1 |
| `b43c0d8` | P0-A: AFC esparsa (vetores 2-D) |
| `3497467` | P0-B/P0-C: política de finalização anômala do R + `check_packages` por pacote |
| `8168749` | P0-D: `STATE.json` 1.20.0 parseável |
| `58d12f1` | P1-A/P1-D: keyset row-value + imports preguiçosos |
| `1bf6b3a` | P1-E/P1-F: arquivo bloqueado + marcadores/deadline |
| `29be093` | versão 1.20.1 (VERSION, metadados, ajuda, README, licença, testes) |
| `330e741` | newline final do `VERSION` preservado |

## Decisões D1–D5

- **D1:** crash do R não reproduzido (topicmodels/igraph/ape `rc=0`); correção genérica por código
  de saída; `lda_topicmodels.R` não usa igraph.
- **D2:** self-test verde nesta sessão; `check_packages` era tudo-ou-nada por leitura → corrigido.
- **D3:** `STATE.json` 1.20.0 inválido → somente o literal final removido; 96 etapas preservadas.
- **D4:** row-value 5,5× mais rápido, linhas idênticas; paginação mantida por memória (23 MB × 553 MB).
- **D5:** nenhuma referência ativa a análises aposentadas.

## Arquivos alterados

- **Correções:** `src/core/r_exit_policy.py` (novo), `src/core/r_executor.py`,
  `src/visualization/r_integration/r_bridge.py`, `src/analysis/reinert/correspondence.py`,
  `src/analysis/topic_modeling.py`, `src/analysis/wordcloud.py`, `src/analysis/emotions.py`,
  `src/analysis/similitude/visualization.py`, `src/core/corpus.py`, `src/analysis/__init__.py`,
  `src/importers/pdf_importer.py`, `src/importers/base_importer.py`.
- **Versão/documentação:** `VERSION`, `src/core/version.py`, `README.md`, `license.txt`,
  `docs/help/*.html`, `installer/*`, `docs/plans/labiialex-1.20.0/STATE.json`.
- **Testes:** novos `tests/test_r_exit_policy.py`, `tests/test_importer_locked_file.py`,
  `tests/conftest.py`; ampliados `tests/test_reinert_sparse_ca.py`, `tests/test_dtm_occurrences.py`,
  `tests/test_semantic_services.py`, `tests/test_analysis.py`, `tests/test_specificities.py`,
  `tests/test_versioning.py`, `tests/test_installer_runtime_contract.py`; `pytest.ini`.
- **Plano:** `docs/plans/labiialex-1.20.1/**`.

## Testes executados

- Suíte completa: `1075 passed, 3 skipped` (baseline: `3 failed, 1048 passed, 3 skipped`).
- Novos testes: 24 (16 R/pacotes, 3 DTM, 3 importer, 2 AFC).
- `py_compile`: ok. Self-test: `exit_code=0`, `ok=true`, `r_ok=true`.
- Paridade: AFC shapes, rede (11/27), hashes das 7 nuvens e razões de canto **idênticos**.

## Métricas antes/depois

- Importação da UI (processo frio): **3,31–3,69 s → 1,19–1,20 s**.
- Paginação 300k linhas: **1,692 s → 0,309 s**; plano SCAN → SEARCH.
- Pico de memória 4M linhas: paginação **23 MB** × consulta única 553 MB.

## Gates aprovados / pendentes

Aprovados: suíte, compilação, self-test, paridade científica, higiene, LFS.
Pendentes (não verificados): VM limpa, corpus de aceitação do usuário, build do instalador e
auditoria instalada da 1.20.1.

## Método preservado

Python + R inalterados como motores; nenhuma visualização migrou de R para Python; nenhum
parâmetro, semente, filtro, ordem ou critério de parada mudou; nenhuma dependência runtime nova.

## Alterações do usuário preservadas (não commitadas, intactas no disco)

`config.json`, `history/analysis_history.json`, `docs/plans/labiialex-1.20.0/reports/E005.md`,
`Artigo metodológico/`, `Corpus para testes/`, `IAtexto/`, `.workbuddy-ai/`, `.kilo/`,
`docs/reviews/`, `lunaavaliaçãofinal.md`, `prompt-agente-final-1.20.1.md`, `tmp_*`.

## Retomada

```powershell
cd C:\Users\cardo\Desktop\labiia_lex
git branch --show-current          # main
git log --oneline -12              # commits acima
Get-Content VERSION                # 1.20.1
$env:PYTHONPATH=(Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests
venv\Scripts\python.exe -m pytest -q tests -m "not slow"   # iteração rápida
venv\Scripts\python.exe main.py --self-test
```
