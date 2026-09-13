# LabiiaLex 1.20.1 — plano de estabilidade, leveza e velocidade

- **Base:** branch `main`, commit de checkpoint `b9b2855` (árvore de produto idêntica a `73613d3`), `VERSION` 1.20.0.
- **Objetivo:** fechar os defeitos P0 confirmados (AFC esparsa, finalização anômala do R, `check_packages`, `STATE.json`), reduzir consumo de memória e tempo de preparação/testes, preservando integralmente Python + R, as visualizações atuais, os métodos científicos e a compatibilidade Windows/R 4.6.0.
- **Regra inegociável:** nenhum parâmetro, semente, filtro, ordem, critério de parada ou resultado científico muda nesta versão. R continua sendo o backend das visualizações; nada é substituído por Python.

## 1. Fases e ordem

| Fase | Conteúdo | Estado |
|---|---|---|
| 0 | Inspeção inicial e inventário | executada |
| 1 | Checkpoint 1.20.0 (`b9b2855`) | executado |
| 2 | Leitura integral (docs, fichas, relatórios, código) | executada |
| 3 | Adjudicação D1–D5 com evidência própria | executada |
| 4 | Revisão integral do código | executada |
| 5 | Este plano | executado |
| 6 | P0-A AFC esparsa; P0-B resiliência R; P0-C `check_packages`; P0-D `STATE.json` | pendente |
| 7 | Melhorias condicionadas à medição (P1) | pendente |
| 8 | Gates finais | pendente |
| 9 | Commits e merge local em `main` | pendente |
| 10 | Documentação e handoff | pendente |

## 2. Decisões de adjudicação (D1–D5) — evidência própria

Comandos, saídas e decisões completos em `reports/D1-D5-adjudicacao.md`.

- **D1 — crash do R:** `library(topicmodels)`, `library(igraph)` e `library(ape)` retornaram `rc=0` com `OK` nesta máquina (R 4.6.0, `R_LIBS=C:\Users\cardo\AppData\Local\LabiiaLex\R\library\4.6`). **Não reproduzido.** `lda_topicmodels.R` carrega `jsonlite`, `topicmodels` e `slam` — não `igraph`. A atribuição correta é a da avaliação GLM; a correção deve ser genérica sobre o código de saída. Registrado como problema sensível ao ambiente; a política P0-B existe para blindar o produto onde o crash se manifestar.
- **D2 — self-test/`check_packages`:** `--self-test` retornou `exit_code=0`, `ok=true`, `r_ok=true`, `r_missing_core=[]`, `afc_ok=true`, `wordcloud_ok=true` nesta sessão. Leitura confirma `igraph` e `topicmodels` em `REQUIRED_PACKAGES`; o parser `r_bridge.check_packages` é tudo-ou-nada quando `_run_r_code` retorna falha (`return {pkg: False for pkg in packages}`), e `_run_r_code` só considera sucesso com `returncode == 0`. A lacuna é real por leitura e será corrigida com testes por pacote.
- **D3 — `STATE.json`:** inválido — `JSONDecodeError: Extra data: line 2174 column 2 (char 72068)`; bytes finais contêm o texto literal `}\n` (backslash + “n”). Confirmado.
- **D4 — DTM/paginação:** medido em corpus sintético de 300 000 linhas fora do repositório. `EXPLAIN QUERY PLAN`: OR → `SCAN`, row-value → `SEARCH`. Tempos (melhor de 3): OR 1,692 s; row-value 0,309 s; consulta única 0,298 s; linhas e ordem **idênticas** nas três variantes. A troca do predicado é aprovada com teste de igualdade exata. A consulta única no consumidor DTM também foi idêntica e mais rápida, mas só será adotada com teste de regressão próprio.
- **D5 — higiene:** busca restrita em `src`, `tests`, `Rscripts` não encontrou referências ativas a `retired_analyses`, `RETIRED_ANALYSIS_TYPES`, `ground_truth_iramuteq`, `compare_iramuteq`, `analisador_rede_textual` ou `Desktop\analisador\lexianalyst`. As únicas ocorrências são negativas controladas em `tests/test_installer_runtime_contract.py` e em documentação histórica, aceitáveis pela regra do `AGENTS.md`.

## 3. Defeitos confirmados e correções aprovadas

### P0-A — AFC esparsa nunca executa (3 testes vermelhos)

- **Arquivo:** `src/analysis/reinert/correspondence.py`, `_sparse_ca`, linhas 104 e 108.
- **Reprodução:** `venv\Scripts\python.exe -m pytest -q tests/test_reinert_sparse_ca.py` → `3 failed`; causa raiz exposta no traceback: `svds` chama as closures via `LinearOperator._matmat` com vetores coluna 2-D `(n, 1)`; `col_scale * vector` faz broadcast para `(n, n)` e a diferença das massas vira `ValueError: operands could not be broadcast together with shapes (600,) (108000,)`. O `except` converte em `RuntimeError("AFC esparsa não convergiu sem materializar a matriz")`.
- **Correção:** achatar o vetor de entrada nas duas closures preservando as demais dimensões e o contrato numérico:
  - `matvec`: `vector = np.asarray(vector, dtype=float).ravel()` e retorno com `reshape` compatível com a entrada 2-D quando necessário;
  - `rmatvec`: idem do lado das colunas.
  - O retorno deve manter a forma esperada pelo `LinearOperator` (`(m,)` para matvec 1-D e `(m, ncols)` para matvec 2-D). A solução correta é operar com o vetor achatado e devolver `resultado.reshape(vector_original.shape)` quando a entrada era 2-D, o que preserva o contrato do scipy e a matemática existente.
- **Critérios de aceite:** os 3 testes existentes ficam verdes sem alteração de expectativa; equivalência numérica contra o caminho denso dentro de tolerância mínima (mesma ordem, mesmos sinais canônicos, mesmos valores singulares); sem `toarray()` em tabelas acima do limite; tabelas vazias/degeneradas continuam no caminho atual.
- **Testes:** estender `tests/test_reinert_sparse_ca.py` com chamada direta das closures 2-D via `LinearOperator` (contrato `matmat`) e equivalência numérica `_sparse_ca` × `_dense_ca`. Falham antes, passam depois.
- **Risco:** baixo. Não muda seeds, ordem, `keep`, `_canonicalize_signs` nem sinalizações; a matemática é idêntica para entrada 1-D.

### P0-B — finalização anômala do R tratada como falha total

- **Arquivos:** `src/core/r_executor.py` (`execute` linha 322, `execute_with_args` linha 388, `check_packages`, `_format_process_output`), `src/visualization/r_integration/r_bridge.py` (`_run_r_code` linha ~295 e demais consumidores de `returncode`).
- **Estado atual:** `returncode != 0` → `RExecutionError` sempre; não existe tratamento para códigos de finalização anômala do Windows (`0xC0000005` = 3221225477, `0xC0000409`, `0xC0000374` e família de terminação de processo).
- **Política genérica (nunca por pacote):**
  1. código `0` → sucesso normal, inalterado;
  2. código em lista **conhecida e justificada** de finalização anômala do Windows → aceito **somente** quando o artefato esperado é validado por um predicado fornecido pelo chamador **ou** existe sentinela forte de sucesso observável em `stdout` (ex.: última linha não vazia igual a `OK`); a aceitação gera `warning` explícito no log com script, código e motivo;
  3. `stderr` com erro real do R (`Error`, `Execution halted`, `could not find function`, `unable to load shared object`) → rejeita, mesmo com artefato;
  4. `stderr` contendo apenas warnings de locale/encoding não rejeita;
  5. código desconhecido → rejeita;
  6. ausência de artefato e ausência de sentinela → rejeita;
  7. timeout, cancelamento e script incompleto continuam falha.
- **Interface:** parâmetros opcionais e retrocompatíveis, ex. `execute(..., expected_artifact: Optional[Callable[[], bool]] = None, accept_partial_success: bool = True)`, sem quebrar chamadas posicionais existentes. A decisão fica em um único ponto (`RExecutor._classify_exit`) para ser testada isoladamente.
- **Critérios de aceite:** teste existente `TestTrainLDA::test_topicmodels_r_script_writes_semicolon_outputs_and_summary` verde mesmo com `rc=3221225477`, desde que `OK` esteja em stdout e os artefatos existam; mocks cobrem cada ramo da política; nenhum código desconhecido é aceito; nenhum erro real de `stderr` é aceito; timeout/cancelamento intactos.
- **Risco:** médio-controlado. A condição é estreita; a lista de códigos e o predicado de artefato ficam em constantes documentadas e testadas.

### P0-C — `check_packages` tudo-ou-nada

- **Arquivo:** `src/visualization/r_integration/r_bridge.py` (`check_packages`, linhas ~306–347).
- **Correção:** `_run_r_code` preserva `stdout` mesmo com código anômalo (mudança mínima: devolver `stdout` do processo morto em vez de `""`); `check_packages` parseia `pkg=TRUE/FALSE` sempre que houver linhas válidas, marca `False` somente pacotes sem linha, e registra aviso quando stdout vazio com finalização anômala. Sem R disponível, o comportamento atual (`todos False`) permanece.
- **Critérios de aceite:** sete cenários de teste: todos `true`; pacote `false`; stdout parcial com código anômalo; stdout vazio com código anômalo; warning de locale; código zero; código anômalo com erro real no `stderr` (rejeita).
- **Risco:** baixo. O formato de saída é interno e estável (`pkg1=TRUE,pkg2=FALSE,...`).

### P0-D — `STATE.json` não parseia

- **Arquivo:** `docs/plans/labiialex-1.20.0/STATE.json`.
- **Correção:** remover apenas o texto literal `}\n` que segue o fechamento do objeto JSON; nenhuma chave, valor ou status é alterado. Antes/depois: parse com `json.load`, comparação do JSON normalizado (mesmos 96 registros, mesmas chaves, mesmos valores), `git diff` mostrando apenas a linha final.
- **Critérios de aceite:** `json.load` retorna `JSON_OK`; comparação de igualdade estrutural com o objeto lido de `STATE.json` corrigido; E008, E092, E094, E095 e E096 mantêm status e conteúdo textual.
- **Risco:** nulo.

## 4. Melhorias condicionadas à medição (P1)

| Item | Condição de adoção | Medição própria | Decisão |
|---|---|---|---|
| Predicado row-value em `corpus.py` (`iter_occurrences`) | igualdade exata de linhas/ordem + ganho | 1,692 s → 0,309 s; `identical=True` | **adotar** com teste de regressão (`tests/test_dtm_occurrences.py` estendido) |
| Consulta única no consumidor DTM (`text_processor.build_dtm`) | igualdade exata do resultado + ganho | 0,298 s contra 0,309 s do row-value paginado; igual | **adotar por padrão apenas após teste de igualdade**; expor `iter_occurrences` row-value como API geral |
| PRAGMAs SQLite (`connect()` em `corpus.py`) | medição isolada + testes de persistência | a medir na implementação (microbench fora do repositório) | adotar `journal_mode=WAL`, `synchronous=NORMAL`, `temp_store=MEMORY`, `cache_size=-65536`, `mmap_size=268435456` se benchmark confirmar; preservar atomicidade de `save_corpus` |
| Imports preguiçosos em `src/analysis/__init__.py` (PEP 562) | suite verde + medição `import src.ui.main_window` antes/depois | baseline ~2,8–2,9 s (cache quente), `src.analysis` ≈ 3,37 s do total instrumentado | adotar se ganho ≥ 30 % e API pública preservada |
| Orientação para arquivo bloqueado (`pdf_importer`, `base_importer`) | mensagem correta para `PermissionError` | Errata E.5 confirmada por leitura | adotar: `how` orienta fechar o programa que usa o arquivo, não “corrompido” |
| Marcadores de teste + `sleep` → deadline | nenhum impacto de produto | 25 `sleep` em 6 arquivos; sem marcadores; sem `conftest.py` | adotar apenas marcadores e substituição conservadora; **não** instalar `pytest-xdist` sem autorização (dependência nova) |
| `save_corpus` incremental | medição + preservação transacional | a medir | condicionado; se risco alto, não implementar |

Nada de Rust, Go, reescrita da UI, R persistente ou novas dependências runtime entra nesta versão.

## 5. Arquivos que poderão ser modificados

- `src/analysis/reinert/correspondence.py`
- `src/core/r_executor.py`
- `src/visualization/r_integration/r_bridge.py`
- `src/core/corpus.py`
- `src/core/text_processor.py`
- `src/analysis/__init__.py`
- `src/importers/pdf_importer.py`, `src/importers/base_importer.py`
- `tests/test_reinert_sparse_ca.py`, `tests/test_r_executor*.py` (novo), `tests/test_r_bridge_packages*.py` (novo), `tests/test_dtm_occurrences.py`, `tests/conftest.py` (novo, se aprovado), marcadores em `pytest.ini`
- `docs/plans/labiialex-1.20.0/STATE.json` (somente a linha final)
- `docs/plans/labiialex-1.20.1/**` (novo)
- `VERSION`, `src/core/version.py`, `installer/windows_version_info.txt`, `license.txt`, ajuda HTML e testes que citam a versão — somente na etapa de versão
- **Nunca:** corpus pessoal, `history/`, `config.json` do usuário, `.workbuddy-ai`, `tmp_*`, `Artigo metodológico`, `IAtexto`, caches.

## 6. Testes e gates

Antes de cada mudança: teste focal que reproduz o defeito (quando aplicável). Depois: teste focal verde + suíte sem regressão. Gates finais:

```powershell
$env:PYTHONPATH = (Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests
venv\Scripts\python.exe -m py_compile main.py src\ui\main_window.py
venv\Scripts\python.exe main.py --self-test --json-out C:\Users\cardo\AppData\Local\Temp\labiialex-1.20.1-selftest.json
git diff --check
git status --short
```

- zero testes falhando;
- self-test com `exit_code=0`, `ok=true`, `r_ok=true` (R e Gephi disponíveis nesta máquina);
- paridade científica exata nos caminhos tocados (testes de igualdade);
- nenhuma aceitação indevida de processo R;
- nenhuma dependência runtime nova.

## 7. Riscos e rollback

- **Riscos científicos:** nenhum previsto; toda otimização exige teste de igualdade exata (linhas, ordem, contagens, matriz). Se qualquer divergência aparecer, a mudança é revertida.
- **Riscos técnicos:** contrato do `LinearOperator` (coberto por teste de contrato), parser do R (coberto por matriz de cenários), PRAGMAs (cobertos por testes de persistência/recarga).
- **Rollback:** commits pequenos e independentes; `git revert <hash>` restaura qualquer etapa isoladamente. A pasta canônica termina em `main`, com `main.py` visível.

## 8. Plano de commits

1. `b9b2855` — checkpoint 1.20.0 (já criado).
2. `docs: plano e inventário da 1.20.1`.
3. `fix(reinert): flatten 2-D vectors in sparse CA operator`.
4. `fix(r): aceitar finalização anômala com artefato ou sentinela`.
5. `fix(r): check_packages por pacote com stdout parcial`.
6. `fix(docs): STATE.json 1.20.0 parseável`.
7. `perf(core): row-value keyset em iter_occurrences` (+ DTM conforme medição; PRAGMAs; imports preguiçosos; UX).
8. `chore: versão 1.20.1` (VERSION, metadados, ajuda, testes de versão).
9. `docs: relatórios e handoff 1.20.1`.

## 9. Itens deliberadamente não implementados

- Rust/Go e qualquer reescrita.
- R persistente por tarefa (necessita harness E008 e medição de ponta a ponta).
- `pytest-xdist` ou qualquer dependência nova.
- Renomear o status de E008/E092/E094/E095 no `STATE.json` da 1.20.0 (decisão separada; registrado em `DECISIONS.md`).
- Vetorização integral da montagem da DTM (refutada isoladamente; adotada apenas onde medida).

## 10. Estado final esperado

`C:\Users\cardo\Desktop\labiia_lex` em `main`, `VERSION` 1.20.1, `main.py` como entrada, suíte verde, self-test verde, sem push.
