# Contratos e interfaces — LabiiaLex 1.20.0

Este documento separa comportamentos aprovados de interfaces que ainda não foram implementadas. Não inventa nomes de APIs, campos ou módulos.

## Contratos aprovados

- A interface permanece responsável pela interação e apresentação; construção de corpus e análises pesadas devem ser executadas por trabalhadores separados.
- O supervisor local coordena tarefas; a concorrência padrão é uma análise pesada por vez, com até dois trabalhadores na extração.
- Solicitações e eventos devem ser pequenos e estruturados; dados grandes transitam por arquivos ou referências.
- Python executa a coordenação e o processamento; R permanece no caminho estatístico e de visualização pertinente.
- SQLite e arquivos de artefatos são a base de persistência aprovada; matrizes usam representação esparsa ou processamento por blocos quando necessário.
- Cancelamento deve ser cooperativo, com encerramento controlado da árvore de processos quando necessário, sem atuar sobre processos externos.
- Contagens inteiras, documentos, metadados, segmentação, parâmetros, sementes, métodos científicos, ordem e desempates devem ser preservados.
- Não trocar silenciosamente motor, filtros, modo ou tolerâncias para contornar falhas ou metas.
- Cache regenerável deve ter chaves próprias, publicação atômica e recuperação por etapas concluídas.
- Contratos devem ser independentes da interface e deixar rastreabilidade para a preparação futura de IA.
- Nesta versão não entram modelos, chamadas a APIs, embeddings, bancos vetoriais, agentes, cobrança ou telas de IA.

## Interface implementada na E009

`src/core/execution_contracts.py` define `AnalysisRequest`, `AnalysisEvent`, `AnalysisResult` e `ArtifactRef`, todos com conversão para dicionário; os três envelopes têm `to_json`, `from_dict` e `from_json`. Schema 1, IDs de correlação obrigatórios na leitura, timestamp com timezone, JSON determinístico e limite de 64 KiB UTF-8. Dados grandes devem ser referenciados por artefatos. Esses contratos ainda não estão conectados ao supervisor ou à UI. Ver `reports/E009.md` para correção e validação; categorias de erro foram corrigidas na E010; integração completa com o supervisor continua futura.

## Interfaces ainda não implementadas

A existência destes contratos no plano não significa que toda a supervisão já exista no produto. Os detalhes devem ser definidos e revisados nas etapas correspondentes, depois de conferidos os consumidores reais.

- E010 corrigida: `ExecutionError` valida e lê/escreve dicionários; transporte em `AnalysisEvent.payload.error` e `AnalysisResult.metrics.error` com limite E009. `transition` verifica as transições declaradas e impede sair dos estados terminais. Isso ainda não está conectado ao executor/supervisor da aplicação. Ver `reports/E010.md`.
- E051 implementada: `src/analysis/reinert/recovery.py` valida manifestos CHD nos formatos `files`/`artifacts` e `recover_presentation_artifacts` chama um escritor somente para arquivos visuais ausentes. `CHDAnalysis.recover_presentation` expõe o contrato sem reclassificar ou recalcular perfis. Ver `reports/E051.md`.
- E012 implementada: `src/core/analysis_dispatch.py` registra 16 operações de corpus e cinco semânticas, consumidas pela janela. O despacho permanece síncrono e sem carregador persistido no trabalhador.
- E013 implementada: `python -m src.core.analysis_worker` recebe uma solicitação UTF-8 limitada a 64 KiB por stdin e escreve um resultado E009 por stdout; operações reais falham explicitamente até existir carregamento de corpus persistido.
- E014 implementada: stderr fica separado do resultado e um arquivo JSONL opcional transporta eventos E009 pequenos, correlacionados e sequenciados. Resultado stdout e código de saída são a autoridade quando o arquivo de eventos falha.
- E015 implementada: `src/core/serial_execution_queue.py` coordena requests FIFO com no máximo um trabalhador por instância, mantendo stdout/stderr/eventos/resultados por tarefa. Pendências são interrompidas no shutdown; árvore e cancelamento ficam para E016/E017.
- E012 implementada: `analysis_dispatch.py` registra 16 operações de corpus e cinco semânticas, consumidas pela UI. Ainda síncrono; matriz/estatísticas/halos permanecem em seus fluxos para migração posterior.
- E013 implementada: `python -m src.core.analysis_worker`, request UTF-8 limitado a 64 KiB por stdin e resultado E009 por stdout; diagnóstico em stderr. Probe privado sem UI. Operações reais ainda retornam CORPUS_INPUT_UNAVAILABLE até carregar corpus persistido.
- E014 implementada no trabalhador: `--events-path CAMINHO` cria
  exclusivamente um arquivo JSONL de `AnalysisEvent`, sem sobrescrever um
  caminho existente. Cada linha é um envelope E009 independente, correlacionado
  pelo `request_id` e com `payload.sequence` monotônica dentro da execução;
  início, progresso e evento terminal usam `event_type` `started`, `progress`,
  `completed` ou `failed`. O callback `(int, str)` do dispatcher continua sendo
  o adaptador de progresso e suas falhas são latched pelo trabalhador antes do
  resultado final.
- A fronteira de canais é deliberada: stdin carrega apenas o request; stdout
  carrega exatamente um `AnalysisResult` (ou fica vazio em erro de protocolo);
  stderr carrega diagnóstico, logging e ruído de Python/bibliotecas; o arquivo
  JSONL opcional carrega somente `AnalysisEvent`. Durante a execução, stdout
  também é isolado no nível de file descriptor para que `print` e writes
  nativos não corrompam o resultado. Um erro de abrir, escrever ou fechar o
  arquivo produz resultado `failed` e exit 1. O resultado stdout/exit é a
  autoridade quando uma falha de I/O ocorre depois de um evento terminal já
  escrito; E014 não implementa transação de eventos.
- Estados e cancelamento foram implementados nas E010/E017. A E018 conecta
  `MeterLimits` à `SerialExecutionQueue`: limites opt-in são amostrados por
  trabalhador, `performance.json` é publicado atomicamente e excedentes ou
  medição indisponível produzem erro `resources` bounded. Publicação geral de
  artefatos de controle também é atômica na E019: `result.json` só aparece
  depois de temporário, `fsync` e `os.replace`; falha de publicação não deixa
  resultado parcial. A transação de conjuntos científicos continua futura.
- E021 implementou o esquema SQLite versionado em `src/core/sqlite_schema.py`:
  `PRAGMA user_version`, `APPLICATION_ID` e `schema_meta` identificam o banco;
  bancos legados são migrados sem apagar linhas e versões futuras são
  recusadas. E022 adicionou `ucis` e a relação ordenada UCI/UCE, preservando
  textos e metadados ao reabrir. E023 adicionou consultas SQL exatas por UCE e
  por forma e índices apropriados. Lotes, acesso por partes, revisões e cache
  continuam nas E024–E030.
- Consumidores de importação e análise, despachos e caminhos exatos — dependem do inventário E003; esta documentação não classifica arquivos por nome.
- Rastreabilidade e contratos para IA futura — prevista para E086; não implementada nesta versão documental.

E020 adicionou um gate de execução ponta a ponta do supervisor. Sucesso, erro
tipado, cancelamento cooperativo e morte real do trabalhador são cobertos por
`tests/test_supervisor_e2e.py`; isso valida a coordenação headless, sem
constituir benchmark científico ou integração da UI.

Antes de qualquer despacho, o Astra deve conferir este documento, o inventário, o checkout e os arquivos reais. Uma ficha futura só se torna despachável depois dessa conferência.


## E052–E090 — contratos consolidados

- `validate_reinert_parity()` compara manifestos CHD e retorna `ok`, gates e limiares sem reclassificar UCEs.
- `build_similitude_matrix(..., materialize=False)` retorna `BoundedSimilitudeMatrix`; `iter_association_blocks()` e `write_association_csv()` mantêm apenas blocos.
- `create_manifest()`, `validate_manifest()` e `recover_missing_artifacts()` publicam e reparam artefatos por caminho relativo.
- `Page`, `page()` e `iter_pages()` limitam resultados; `managed_resource()` fecha recursos em qualquer saída.
- `capability_manifest()` fixa `ia_enabled: false` na versão 1.2.0.
- `transfer_resource()` só publica arquivo após hash opcional; `.part` pode ser retomado e o mesmo caminho funciona offline.
