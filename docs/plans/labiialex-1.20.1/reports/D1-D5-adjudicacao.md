# Adjudicação D1–D5 — evidência própria

Data: 2026-09-13. Base: `main` @ `b9b28557f0ff9ea1eeda4682bc0bc5288b6254ce` (checkpoint 1.20.0).
Todos os comandos abaixo foram executados nesta sessão; saídas transcritas literalmente.

## D1 — crash do R por biblioteca

Comando (repetido para topicmodels, igraph, ape):

```powershell
$env:R_LIBS = 'C:\Users\cardo\AppData\Local\LabiiaLex\R\library\4.6'
& 'C:\Program Files\R\R-4.6.0\bin\Rscript.exe' --vanilla --slave -e "library(<pkg>); cat('OK')"
```

| Biblioteca | stdout | rc |
|---|---|---|
| `topicmodels` | `OK` | 0 |
| `igraph` | `Anexando pacote: 'igraph'` ... `OK` | 0 |
| `ape` | `OK` | 0 |

**Decisão:** crash **não reproduzido** nesta máquina. `Rscripts/lda_topicmodels.R` carrega
`jsonlite`, `topicmodels` e `slam` (linhas 22–24) — não `igraph`. A atribuição do teste LDA a
`igraph` é incorreta; a política P0-B é genérica por código de saída. O defeito permanece possível
em outros ambientes (relatado pelas duas avaliações) e é coberto pela blindagem, não pela negação.

## D2 — self-test

Comando:

```powershell
venv\Scripts\python.exe main.py --self-test --json-out C:\Users\cardo\AppData\Local\Temp\labiialex-final-selftest.json
```

Resultado (extrato): `exit_code=0`, `ok=true`, `r_ok=true`, `r_missing_core=[]`,
`afc_ok=true`, `wordcloud_ok=true`, `errors=[]`, `warnings=[]`, R 4.6.0 resolvido,
Gephi smoke ok, rede textual ok.

Leitura de `r_bridge.py`: `REQUIRED_PACKAGES` inclui `igraph` e `topicmodels`; `check_packages`
chama `_run_r_code` e, se `success` for falso, devolve `{pkg: False}` para todos (linha 347);
`_run_r_code` define sucesso como `returncode == 0` (linha 295). A lacuna estrutura é real por
leitura, mesmo com o self-test verde neste ambiente.

## D3 — STATE.json

```powershell
venv\Scripts\python.exe -c "import json; json.load(open('docs/plans/labiialex-1.20.0/STATE.json', encoding='utf-8')); print('JSON_OK')"
```

Saída: `json.decoder.JSONDecodeError: Extra data: line 2174 column 2 (char 72068)`.

Bytes finais: `}\n` literal (backslash + `n`) após o fechamento. **Confirmado.**

## D4 — paginação e DTM (medição própria)

Corpus sintético de 300 000 linhas em `uce_formes`, banco em
`C:\Users\cardo\AppData\Local\Temp\kilo\d4_bench.db`, script em `%TEMP%\kilo\d4_bench.py`
(fora do repositório).

`EXPLAIN QUERY PLAN`:

```
predicado atual  (uce_id > ? OR (uce_id = ? AND forme_id > ?))
  -> SCAN   uce_formes USING INDEX sqlite_autoindex_uce_formes_1
row-value        (uce_id, forme_id) > (?, ?)
  -> SEARCH uce_formes USING INDEX sqlite_autoindex_uce_formes_1 ((uce_id,forme_id)>(?,?))
```

Drenagem completa, melhor de 3 repetições:

| Variante | Tempo | Linhas |
|---|---|---|
| OR paginado (page=2000) | 1,692 s | 300 000 |
| Row-value paginado | 0,309 s | 300 000 |
| Consulta única `fetchall` | 0,298 s | 300 000 |

`identical or==rv: True`; `identical or==single: True`. **Padrão estrutural (SCAN×SEARCH),
igualdade exata e ganho confirmados.**

## D5 — higiene

Busca restrita (Grep) em `src`, `tests`, `Rscripts` pelos padrões
`retired_analyses|RETIRED_ANALYSIS_TYPES|ground_truth_iramuteq|compare_iramuteq|analisador_rede_textual|Desktop\analisador\lexianalyst`:

- `src`: nenhuma ocorrência;
- `Rscripts`: nenhuma ocorrência;
- `tests`: uma ocorrência negativa controlada em `tests/test_installer_runtime_contract.py`
  (assert de ausência no spec), aceitável.

**Decisão:** nenhuma ação; legado não retornou.

## Suíte baseline (antes das correções)

```powershell
$env:PYTHONPATH = (Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests
```

Resultado: `3 failed, 1048 passed, 3 skipped, 1 warning in 156.95s (0:02:36)`.

Falhas: `tests/test_reinert_sparse_ca.py::test_large_sparse_ca_does_not_call_toarray`,
`::test_sparse_ca_preserves_empty_rows_and_columns`, `::test_engine_split_uses_sparse_ca_path`.

O quarto defeito citado pelas avaliações (LDA/topicmodels) **não ocorreu** nesta sessão
(`tests/test_semantic_services.py::TestTrainLDA::test_topicmodels_r_script_writes_semicolon_outputs_and_summary`
→ `1 passed in 8.91s`), consistente com D1.

## Divergências em relação às avaliações anteriores

| Alegação | Situação nesta sessão |
|---|---|
| `4 failed` incluindo LDA | **3 failed**; LDA passou — crash de R sensível ao ambiente (D1) |
| `import src.ui.main_window` ≈ 8–12 s | 2,81–2,93 s (cache quente); `src.analysis` ≈ 3,37 s do perfil instrumentado |
| Suíte 8–14 min | 2 min 37 s nesta sessão |
| Pico RSS 220 MiB na importação | não medido nesta sessão |
| `rg` na raiz estoura timeout | `rg` não está no PATH deste shell; buscas restritas usaram a ferramenta Grep |

As divergências de contagem de falhas e de tempo são registradas sem atribuição inventada de causa:
variância de máquina e sensibilidade do crash do R ao ambiente são as explicações observáveis.
