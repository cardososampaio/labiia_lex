# AGENTS.md - LabiiaLex

Este repositorio-fonte fica em `C:\Users\cardo\Desktop\labiia_lex`.
A arvore ativa do produto esta na raiz do Git; nao ha subdiretorio de produto
para o codigo-fonte publicado.

Nao editar `C:\Users\cardo\Desktop\lexianalyst` para trabalho de produto.
Esse caminho e legado e nao deve receber mudancas da 1.0.9.

## Produto

LabiiaLex 1.20.1 e uma aplicacao Windows em Python + R + CustomTkinter para
analise textual computacional. O foco atual e estabilidade: importacao rapida,
preparacao opcional do corpus, CHD, similitude, LDA, YAKE, redes, mapa
tematico, sentimentos, bigramas, trigramas e fluxos de matriz.

## Regras de manutencao

### Creditos de restauracao: proibicao absoluta

- Nunca consumir ou acionar creditos de restauracao, por ferramenta, API, interface, script, automacao ou subagente. A gestao das reservas e a operacao de reset pertencem exclusivamente ao usuario.
- "Tenho creditos", "continue", "gaste tudo" e cota esgotada NAO autorizam reset. Continuar somente com a cota ja disponivel e preservar checkpoint quando ela terminar. Transmitir esta regra aos subagentes.
- A afirmacao anterior do assistente de que havia autorizacao para reset foi incorreta. Pedido explicito do usuario em 2026-09-06.

### Regra canonica de branch e execucao

- `C:\Users\cardo\Desktop\labiia_lex` e a pasta canonica que o usuario abre.
- Essa pasta deve terminar cada trabalho na branch local `main`, materializando
  a versao mais recente em desenvolvimento. O arquivo aberto pelo usuario e
  sempre `C:\Users\cardo\Desktop\labiia_lex\main.py`.
- Branches e worktrees auxiliares podem ser usados durante a implementacao, mas
  antes da entrega devem ser mesclados localmente em `main` e a pasta canonica
  deve voltar a ter `main` como checkout.
- Nunca deixar a pasta canonica em branch auxiliar ao concluir uma tarefa. Nao
  basta mover o ponteiro de `main`; os arquivos visiveis no disco precisam ser
  os arquivos da propria `main`.
- Se houver alteracoes locais que impeçam a troca, preserva-las de modo
  recuperavel, incluindo arquivos nao versionados, antes de mudar para `main`.
  Registrar e informar ao usuario onde ficaram preservadas.
- Antes da resposta final, confirmar `git branch --show-current` = `main`,
  `git rev-parse HEAD` = `git rev-parse main`, a versao esperada em `VERSION` e
  o caminho absoluto de `main.py`.
- Nao enviar `main` ao remoto sem pedido explicito; a regra acima refere-se ao
  checkout e a branch local.

- Nao reintroduzir SVO, rede de acoes, rede de conceitos ou testes antigos
  retirados.
- Nao transformar `tall`, `udpipe`, `stm` ou dependencias novas em requisito.
- Preservar compatibilidade com R 4.6.0 e versoes anteriores compativeis quando
  os pacotes forem instalaveis.
- Alteracoes de UI devem manter o padrao visual da 1.0.9.
- Antes de apagar algo, confirmar que nao ha referencia ativa com `rg`.
- Arquivos grandes versionados, como `resources/jre17/**` e
  `resources/gephi_runner/gephi-runner.jar`, usam Git LFS.

## Fontes ativas principais

- `main.py` e `LabiiaLex.pyw`: entrada da aplicacao.
- `src/core/`: corpus, historico, configuracao, processamento textual e R.
- `src/importers/`: importacao, preparacao, expressoes compostas e entidades.
- `src/analysis/`: analises ativas e renderizadores.
- `src/ui/`: interface CustomTkinter.
- `Rscripts/`: scripts R ainda usados pelo produto.
- `resources/gephi_runner/` e `resources/jre17/`: layout Java/Gephi.
- `installer/` e `labiialex_app.spec`: build e empacotamento.
- `tests/`: testes pytest ativos.

## Itens removidos da base ativa

- Prototipos antigos de rede textual.
- Ground truths e scripts antigos de paridade visual/numerica.
- `src/core/retired_analyses.py` e purge automatico de historico aposentado.
- Corpora pessoais, logs, temporarios, caches e notas de sessao.
- Documentacao interna obsoleta que nao fazia parte do pipeline final.

## Comandos uteis

```powershell
cd C:\Users\cardo\Desktop\labiia_lex
git lfs install
git lfs pull

$env:PYTHONPATH=(Get-Location).Path

venv\Scripts\python.exe -m pytest -q tests
venv\Scripts\python.exe -m py_compile main.py src\ui\main_window.py
venv\Scripts\python.exe main.py --self-test --json-out tmp_self_test_agents.json
```

## Verificacao antes de finalizar

Rodar buscas para garantir que legado nao voltou:

```powershell
rg -n "retired_analyses|RETIRED_ANALYSIS_TYPES|ground_truth_iramuteq|compare_iramuteq|analisador_rede_textual|Desktop\\analisador\\lexianalyst" .
git lfs ls-files
git status --short
```

Ocorrencias em testes negativos controlados podem ser aceitaveis; referencias em
codigo ativo, spec, README ou ajuda publica nao sao aceitaveis.

## Pendencias registradas em 2026-09-30

Revisao iniciada em `a90d257`, main, VERSION 1.20.1, com Python 3.13.15 do
`venv`. Evidencias e limitacoes em `docs/reviews/2026-09-30-normalizacao.md`.
Resultados privados e scripts de reproducao em `tmp_review_normalizacao/`
(ignorada pelo Git). Nao versionar corpus pessoal ou estes artefatos.

### Resolvido / verificado nesta revisao

- **1.1 — prefixos numericos:** `src/core/lexicon.py:805` repara `n23`, `n1h`,
  `n06`, inclusive sem barra invertida. Testes em
  `tests/test_fused_n_artifacts.py:296`. No JSON antigo, 1 `n23` e 2 `n1h`
  passaram a zero em uma copia; o artefato original foi preservado.
- **1.2 — dendrograma:** `src/analysis/chd_reinert.py:2349` passa o lexico ao
  renderizador. Teste de layout verifica ausencia de `nrafael`/`nfabricio`.
- **1.3 — AFC:** o vocabulario em `src/analysis/chd_reinert.py:2729` agora
  explicita o lexico. Nao havia vazamento nesse fluxo: a selecao previa em
  `src/analysis/chd_reinert.py:2930` ja filtrava os perfis com lexico. O teste
  de exportacao confirma termos/frequencias/chi2 e preservacao dos perfis brutos.
- **1.4 — gates contextuais:** lexico propagado por
  `src/analysis/_extras_common.py:56` (bigramas, trigramas, Wordfish e XRay),
  `src/analysis/similarity.py:475`, `src/analysis/thematic_chd_analysis.py:75`,
  `src/core/text_processor.py:77` e seus callers em
  `src/analysis/similitude/matrix.py:292`. Defaults das APIs estaticas preservados.
  O gate geral em `src/core/stopword_policy.py:353` rejeita apenas reparos
  comprovados pelo lexico; a regra ampla de onset/nao permanece especifica da CHD.
- **2.2 — skips:** baseline real `1173 passed, 4 skipped`, nao 3. Dois skips de
  `tests/test_integration.py` dependiam de R_HOME e ocultavam chamadas de API
  obsoletas. Agora usam RRuntimeResolver, corpus/SQLite em tmp_path, output_dir
  e parametros atuais; CHD nativa exige fallback Python desativado. O teste Tk
  passou isolado (2 passed). Suite final: 1186 passed, 2 skipped (referencia
  ausente e teste Tk em :108); motivos e variacao entre execucoes no relatorio.
- **2.4 — idiomas:** testes novos provaram que o reparo antigo tambem agia em
  ingles/espanhol. Corrigida a guarda em `src/core/lexicon.py:797`; `nature`,
  `native`, `name`, `naciones` e stopwords es/en cobertos em
  `tests/test_fused_n_artifacts.py:304`.
- **2.5 — desempenho:** 1 milhao de caracteres em 0,164 s; 10 milhoes em
  1,241 s (corpus preparado repetido; nao e medicao de importacao completa).
- **2.6 — dicionario:** confirmadas 478 formas novas ativas / 30 novas
  suplementares no dicionario inteiro. No corpus preparado real: 54 tipos /
  301 ocorrencias passam a ativos; 6 tipos / 44 ocorrencias a suplementares
  por lookup. CHD nativa pareada, mesma entrada corrigida e parametros: 649
  UCEs, 6 classes, ARI=1; zero atribuicoes distintas apos alinhar rotulos.
  formes.csv: 1083 linhas nos dois, 1 gramatica alterada, frequencias identicas.
  chistable.csv: 1051 -> 1047 linhas (3 novas, 7 removidas); chi2 dos termos
  comuns identicos apos alinhamento. Nao confundir esses recortes de vocabulario.
- **Novo achado — locale R:** `C.UTF-8` herdado causa falha na leitura de
  scripts UTF-8 pelo R Windows; scripts nao estavam corrompidos. Helper em
  `src/core/r_runtime.py:22`, usado por `src/core/r_executor.py:89` e
  `src/visualization/r_integration/r_bridge.py:138`, remove apenas esse locale
  Unix incompatível do ambiente filho Windows. Variaveis globais e outros
  locales preservados; teste em `tests/test_r_runtime.py:4`.
- **Teste de referencia preparado:** `tests/test_chd_afc_parity_reference.py:80`
  agora usa CorpusBuilder/lexico/fechamento de SQLite e parametros do README;
  impede fallback portado. Execucao de paridade continua pendente do TXT original.

### Ainda pendente / nao reproduzido

- **1.5 — cleantext sob pressao:** clean-text 0.7.1 / emoji 2.15.0 medidos em
  subprocessos com timeout, no venv 3.13 e Python global 3.14, com RAM 86-87%
  ocupada e cerca de 2 GB livres. Nenhuma chamada travou; todas < 1 s. Emoji
  acrescentou cerca de 5 MB ao pico RSS; nao confirmada alocacao excessiva.
  `src/importers/internet_cleaner.py:116` segue sincrono. Se o travamento real
  reaparecer, capturar stack e usar processo com timeout + fallback regex;
  thread nao permite interromper de forma confiavel um processamento preso.
  Nenhuma troca de backend foi feita sem reproducao.
- **1.6 — historico:** a suite inicial no venv nao apagou nem modificou os
  arquivos de runtime. Auditoria da suite inteira por teste: hashes iniciais
  e finais identicos, zero alteracoes e zero tentativas de remocao dos dois
  arquivos reais; evidencias no relatorio.
  Nao identificado teste culpado; nao afirmar que houve isolamento em tmp_path
  sem reproduzir. A UI real apaga a sessao anterior em
  `src/ui/main_window.py:407`, chamada pelo construtor em :214; os testes
  inspecionados usam __new__/objetos simulados. Preservar backup antes de
  qualquer futura reproducao com a janela real.
- **1.7 — fila:** nao reproduzida a falha de temporizacao no teste
  `tests/test_resource_budgets.py:195`; nenhum timeout/contrato afrouxado.
- **2.1 — paridade historica:** TXT original de Ricardo Poppi ausente e
  LABIIA_CHD_PARITY_CORPUS nao definido. Caminho solicitado ao usuario.
  Fixtures canonicas foram validadas; nao equivalem a executar a paridade.
- **2.3 — corpus bruto:** `skill/corpus/corpus_entrevistas.csv`, apontado pelo
  run_summary antigo, nao existe. Caminho atual solicitado. A versao preparada
  de 8 entrevistas foi reprocessada: CHD nativa, LDA e similitude concluidas.
  Historico antigo tem 307 segmentos, contra 649 neste ensaio; nao atribuir
  diferencas a correcao/dicionario sem igualar corpus e preparacao.
- **Novo limite observado:** AFC nativa strict com apenas duas classes pode
  falhar por eixo inexistente em `src/core/r_script_generator.py:1052`
  (chamada PlotAfc2dCoul), reportado por `src/analysis/chd_reinert.py:1576`.
  Reproduzido numa fixture pequena; nao foi alterado o clone Rgraph.R nem
  inventada uma segunda dimensao. CHD real de 6 classes e smoke R maior passaram.

### Decisoes solicitadas ao usuario (nenhuma alteracao sem resposta)

- **3.1:** manter `pessoas` como stopword do dicionario oficial ou torna-la ativa?
  Foi mantido o estado existente enquanto a resposta nao chega.
- **3.2:** se aparecer falso positivo em portugues, exigir evidencia do corpus
  no caso afetado ou aumentar FUSED_N_MIN_REMAINDER? Os falsos positivos em
  es/en encontrados nesta revisao foram corrigidos pela guarda de idioma;
  nao houve endurecimento adicional da heuristica portuguesa.
- **3.3:** sincronizar skills globais manualmente por release ou gerar vendor
  automaticamente no pipeline? A fonte `scripts/sync_skill_to_codex.py` nao existe no repositorio atual
  (so resta cache compilado); existe nas duas skills globais. Nenhuma copia
  foi executada nesta revisao. O script global deve evitar apagar o proprio
  diretorio fonte quando destino == SKILL_ROOT. Copias globais ainda requerem
  sincronizacao das novas correcoes, conforme a decisao do usuario.
