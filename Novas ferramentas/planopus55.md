# planopus55.md — Exploradores interativos do LabiiaLex

**Executado contra:** LabiiaLex 1.20.1, base 6bbd58f, Python 3.13.15.
**Destino final:** C:\\Users\\cardo\\Desktop\\labiia_lex\\Novas ferramentas\\planopus55.md
**Decisões do usuário:** experiência dentro do LabiiaLex; começar por uma janela própria; incluir CHD/LDA e tópicos por embeddings.
**Estado:** implementação concluída no código; integração local e verificações registradas em 2026-10-01. Os itens que ainda exigem smoke visual/modelo local estão separados no registro final.

## 1. Avaliação e limites

### O produto existente

Já há corpus com UCI/UCE e SQLite, CHD, LDA, redes de coocorrência, similitude, comunidades, centralidades, coordenadas ForceAtlas2/Gephi, concordância, sugestões de entidades, histórico, projetos portáteis e contratos de worker. O visualizador de resultados atual mostra sobretudo imagens. Não oferece um canvas em que nós possam ser buscados, selecionados, movidos, filtrados e vinculados aos textos que sustentam cada relação.

Não reimplementar esses motores. Acrescentar adaptadores, evidências paginadas e apresentação interativa. A nova análise semântica é a única análise científica nova nesta tarefa.

### Evidência dos vídeos e anexos

O intervalo NID 14:25–15:15 mostra rede de entidades, busca, enquadramento, pausa/retomada de movimento, fixação/liberação, reorganização, tela cheia, tamanho por frequência/grau/força/intermediação, filtros de comunidade, modo só vizinhos, rótulos, fonte e separação. A visualização permite selecionar entidades e investigar suas métricas. Exportação de HTML, PNG e posições consta nos anexos técnicos e integra o requisito de exportação.

O IATexto inteiro mostra mapa de tópicos, rede mista de tópicos/termos/metadados, zoom, seleção e realce de vizinhança, configurações de física, pesos de arestas e modais de textos característicos com N/F e escores separados. As quantidades e valores vistos são do exemplo do vídeo, nunca constantes do programa.

Nenhum vídeo confirma com precisão o algoritmo interno, a unidade de análise ou a fórmula dos escores. Os materiais de engenharia reversa misturam observações e hipóteses; os protótipos contêm dados fixos, dependências e alegações de equivalência não verificadas. Usar os vídeos como referência de comportamento e documentar as métricas próprias do LabiiaLex. Não importar Dash, Streamlit, CDN, geradores de código nem redes artificiais quadráticas.

A informação oficial do IATexto sustenta exploração de relações semânticas; não identifica o pipeline exato. Referência: https://iatexto.com.br/sobre.

### Diagnóstico reproduzido antes do código

Em src/analysis/semantic_text_base.py, SemanticTextBundle.from_corpus lê uci.paras como dicionário. O tipo real Uci.paras é lista; os metadados estão em Uci.etoiles. Reproduzi com CorpusBuilder: *sexo_F presente em etoiles resultou metadata={} e paras não vazia causou AttributeError. Corrigir este bug compartilhado antes das associações.

src/core/analysis_worker.py já tem envelope, isolamento de stdout, eventos e cancelamento, mas execute_request retorna CORPUS_INPUT_UNAVAILABLE para operações reais: não carrega corpus. src/core/serial_execution_queue.py é a fila de processos existente. Completar apenas as novas operações e carregar uma cópia isolada do SQLite.

CHD mantém mapas efetivos de classe→UCE internamente, mas o resultado não garante uma tabela de pertencimento persistida. Exportar atribuições reais; nunca inferi-las por similaridade de texto. O histórico atual pode não conter pertencimento de CHD.

A sessão da janela principal é potencialmente destrutiva ao inicializar. Testes e smoke devem usar runtime temporário. Há métodos duplicados em main_window.py e results_viewer.py; modificar a definição efetiva, sem limpeza ampla.

### Fora de escopo

Não substituir CHD, LDA, similitude ou Gephi; não reintroduzir SVO, redes de ações ou conceitos; não exigir dependências novas nas análises atuais; não declarar a heurística atual como NER de precisão; não adicionar chat/LLM/RAG, BERTopic, UMAP ou HDBSCAN nesta versão; não resolver pendências de normalização anteriores; não sincronizar skills, publicar ou enviar main ao remoto.

## 2. Experiência e contratos

### Janela

Botão Explorar interativamente associado ao resultado da aba ativa. Janela própria do LabiiaLex via pywebview + WebView2 em processo separado. HTML, CSS e JavaScript locais com vis-network vendorizado e sua licença. Sem CDN, servidor web local ou navegador externo automático.

Regiões: barra superior de busca/ações; painel lateral de filtros/física; canvas; painel de detalhes. Interface em português e estilo próximo à aplicação existente.

- Buscar e selecionar nó por texto; centralizar/enquadrar a rede.
- Zoom com roda, pan arrastando o fundo, arrastar nó.
- Pausar/retomar física; fixar/soltar nó; reorganizar.
- Filtro de comunidade e modo só vizinhos do nó escolhido.
- Alternar métrica de tamanho, rótulos, tamanho da fonte e separação.
- Entrar/sair de tela cheia sem perder seleção ou câmera.
- Mostrar separadamente o total do grafo e o conjunto visível.
- Filtros de exibição não recalculam métricas científicas.
- Navegação por teclado, nomes em controles, Esc fecha modal e devolve foco.

Padrões: todas comunidades, rótulos ligados, pesos desligados, 500 nós/5.000 arestas no canvas, até 10 termos por tópico e 30 termos no ranking. Todo tópico continua visível. Os nós/arestas fora do limite continuam consultáveis e exportáveis. O padrão de tamanho é frequência em redes lexicais/entidades e unidades no grafo de tópicos.

Exibir os três rankings em separado. Lista de textos inicial reúne os três primeiros de cada ranking e deduplica pela unidade. Não completar a lista com duplicatas. Paginar 50 linhas, ordenar por escore/ID e limitar prévia a 8.000 caracteres; texto completo é uma chamada individual.

### Dados do pacote

Todo resultado explorável fica em diretório próprio e só aparece como concluído após manifest e artefatos validados:

- manifest.json: usar ArtifactSpec/create_manifest/validate_manifest existentes.
- graph.json: contrato versão 1.
- evidence.sqlite: texto, metadados, pertencimentos, termos, escores e associações pagináveis.
- nodes.csv, edges.csv, membership.csv, scores.csv, term_rankings.csv, associations.csv conforme análise.
- view_state.json: estado visual, independente dos resultados científicos.

Não criar um segundo sistema genérico de manifesto/cache. Caminhos internos relativos ao pacote, hashes, escrita em lote/transação e publicação atômica do manifest. Fechar/checkpoint WAL antes de copiar/exportar.

graph.json tem schema_version, analysis_id, analysis_type, graph_kind, graph_hash, unit_kind, proveniência (hash do corpus/preparação, parâmetros, backend e versão das métricas), nodes, edges e views. IDs são estáveis e tipados: uci:<id>, uce:<id>, topic:chd:<id>, topic:lda:<id>, term:<id> e metadata:<variável>:<valor>.

Nó: id, label, node_type (word/entity/topic/term/metadata_category), comunidade opcional, frequências por unidades/ocorrências, métricas com escopo, coordenadas iniciais e referência de evidência. Aresta: id, source, target, edge_type, metric_name, raw_weight, display_weight, fórmula/proveniência e consulta de evidência. Números precisam ser finitos; disponibilidade ausente é null, nunca zero.

Tipos de aresta: cooccurrence, topic_similarity, topic_term e topic_metadata. Não reutilizar rótulo de concept dos grafos antigos. Um termo é um nó lexical só, ligado a vários tópicos; não duplicar contagens para imitar visualmente o vídeo.

SQLite do pacote: units(id, kind, uci_id, ordinal, text); unit_metadata(uci_id, variable, value); memberships(unit_id, topic_id, weight, is_primary); unit_terms(unit_id, term_id, count); unit_scores(unit_id, topic_id, metric, raw, normalized); term_rankings(topic_id, term_id, metric, value, rank); associations(topic_id, variable, value, table_json, test, p, q); bundle_info(key, value). Índices por unidade, tópico, termo e categoria.

Preservar IDs nativos UCI/UCE e ordem da matriz. Nunca igualar índice da matriz, posição em lista e ID. Registros de associação não se confundem com valores de perfil nativos CHD.

### Evidência e interação por tipo

| Seleção | Mostrar |
|---|---|
| Palavra/entidade | UCEs com ocorrência real, contexto, IDs e métricas. |
| Aresta de coocorrência | UCEs que contêm ambos segundo a unidade definida. |
| Tópico/classe | Unidades atribuídas, com rankings e identificação do método. |
| Tópico–termo | Unidades pertencentes ao tópico que contêm o termo. |
| Categoria de metadados | Documentos da categoria e distribuição nos tópicos. |
| Tópico–categoria | Contingência, denominadores, p/q e documentos de apoio. |
| Tópico–tópico | Similaridade dos perfis e termos compartilhados; não inventar uma citação textual probatória. |

Corpus.iter_occurrences() dá contagens, não offsets. Use-o para candidatos, leia o texto exibido e calcule spans sobre esse texto. Preservar expressões e aliases aprovados. Converter índices Unicode ao aplicar spans no navegador. Inserir destaques por nós de texto/mark; jamais interpretar texto do corpus por innerHTML.

Usar Texto do corpus analisado como representação padrão. Apresentar Texto original apenas com proveniência e alinhamento exatos verificáveis. Snapshot preparado não é corpus bruto.

### Redes atuais

- Rede textual: usar os nós, arestas, pesos, comunidades, métricas e posições do resultado atual. Não recalcular no navegador.
- Similitude: usar graph_data.graph e positions. Preservar quando o resultado é árvore máxima, sem trocá-lo pela matriz completa.
- Entidades: usar somente decisões/aprovações da preparação e aliases explícitos. Coocorrência por presença de entidade em UCE, diagonal zero, contagem conjunta, frequência mínima 3, coocorrência mínima 2, até 100 entidades. Reusar comunidades/métricas/layout atuais. Sem entidades aprovadas, orientar para a tela de preparação.
- CHD: materializar mapa efetivo classe→UCE no momento da análise, manter não classificados fora das contagens e identificá-los. História antiga sem mapa exige reexecução.
- LDA: usar as linhas gamma existentes identificadas por UCI. Manter probabilidades. argmax(gamma) serve somente para a contagem de unidades principais do explorador, com desempate determinístico. Não atribuir inferencialmente esse tópico a cada UCE do documento.

### Métricas

Fórmulas propostas para o LabiiaLex, não alegação de réplica dos escores originais.

1. Relevância lexical: w(t,k)=(c(t,k)/L(k))*log(1+A/c(t)), onde c(t,k) são ocorrências nas unidades principais do tópico, L(k) seus tokens ativos, c(t) total de ocorrências e A média de tokens dos tópicos não vazios. Para uma unidade u: soma[c(t,u)*w(t,k)]/tokens ativos de u. Exibir Relevância lexical — N-TF-IDF. LDA beta permanece medida nativa separada.
2. Representatividade: cosseno entre TF-IDF(u) e centroide TF-IDF(k) para CHD/LDA; cosseno entre embedding e centroide neural para embeddings. Exibir Representatividade — N-Simi, identificando base lexical/neural.
3. Especificidade: tabela 2×2 de presença/ausência de termo em unidades do tópico e fora do tópico; chi-quadrado de Pearson sem correção e sinal de associação. Por unidade: média ponderada por contagem dos chi-quadrados positivos dos termos do tópico. Exibir Especificidade lexical, sem tratá-la como p-valor do texto.
4. Normalização por tópico: max(0,x)/max(x positivo) sobre todas as unidades principais do tópico. Se não houver valor positivo, zero; medida indisponível, null. Filtro nunca renormaliza. Não juntar as três medidas em um escore único.

Metadados: reparar o reader lendo Uci.etoiles por parse_etoile_token; manter valores multivalorados e excluir tokens de ID de variáveis analíticas. Associação inferencial conta UCI/documentos, não UCEs repetidas. Presença de tópico por documento: CHD pelo menos uma UCE; LDA tópico principal da UCI; embeddings conforme unidade treinada, com regra declarada.

Excluir IDs, datas livres, variáveis com mais de 30 categorias ou cardinalidade maior que metade dos documentos da seleção padrão. Ignorar ausentes apenas no denominador daquela variável. O usuário pode escolher variáveis categóricas válidas. Variáveis multivaloradas ficam descritivas, sem inferência. Testar todos os pares tópico×categoria: Pearson se frequências esperadas ≥5, caso contrário Fisher bilateral; BH por variável. Mostrar arestas positivas com q≤0,05. Dados insuficientes geram descrição sem teste. Declarar a hipótese de independência entre UCIs.

### Tópicos por embeddings

Nova análise opcional Tópicos semânticos, operation embedding_topics. Parâmetros:

| Parâmetro | Padrão |
|---|---:|
| Unidade | UCE |
| K | 6 |
| Faixa K | 2–50, limitada às unidades válidas |
| random_state | 42 |
| n_init | 10 |
| MiniBatchKMeans batch_size | 1.024 |
| max_iter | 100 |
| lote de encoding | 16 |
| vocabulário explicativo | 2.000 |
| frequência lexical mínima | 2 |

Modelo sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, revisão e8f8c211226b894fcb81acc59f3b34ba3efd5f42, execução CPU, 384 dimensões. Não afirmar que este era o modelo do IATexto. Referências: https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 e https://huggingface.co/api/models/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2.

Não remover stopwords/lematizar o texto enviado à rede neural. Registrar qual representação disponível foi codificada. Dividir texto longo pelo tokenizer, respeitando capacidade e tokens especiais, em blocos sem sobreposição; média dos embeddings ponderada pelos tokens de conteúdo; normalizar em L2. Nenhum truncamento silencioso. Agrupar MiniBatchKMeans; gerar explicação lexical em matriz separada e rótulos provisórios humanos editáveis.

Modelo só de snapshot local aprovado; local_files_only, trust_remote_code=False, pesos safetensors, sem baixar automaticamente. Cache NumPy sem pickle, chave por texto/IDs, modelo/revisão e política de divisão; reusar entre K; invalidar texto/modelo; publicação atômica. O resultado completo não depende do cache.

Componente neural opcional instalado à parte, armazenado em %LOCALAPPDATA%\\LabiiaLex\\models. Ausência informa que o componente/modelo não está instalado; nenhum fallback lexical silencioso. Worker neural separado de Torch. Limites iniciais: 4 GiB, 60 minutos, no máximo 4 threads de cálculo; cancelar entre lotes e usar o Job Object existente. Sem matriz N×N.

### Ponte, janela e exports

pywebview: criar janela nativa do LabiiaLex, forçar edgechromium e usar loop principal do processo do visualizador. Incluir HTML/assets localmente, sem CDN, servidor HTTP nem abertura automática no browser. Provar no início o comportamento no bundle congelado.

Ponte com métodos fechados get_node, get_evidence, get_text, save_view, export_png, export_html e import/export_layout. Paginação máxima 50, ordenação por allowlist, consultas parametrizadas, erros estruturados, texto prévio até 8.000 caracteres e texto individual até 1 MiB. Nenhum caminho de arquivo livre, comando, conexão SQL ou objeto MainWindow vindo do JS. Escolher caminho via diálogo nativo.

Um visualizador ativo. Reabrir mesmo resultado foca a janela; outro resultado salva o estado e substitui. Comando local de sessão aceita apenas focus/close, polling a cada 250ms; salvar estado com debounce de 500ms. Janela e worker têm processos separados; visualizador não ocupa fila científica. Ao fechar LabiiaLex, solicitar fechamento e encerrar a árvore em prazo limitado.

view_state: versão, graph_hash, posições, nós fixados, câmera, seleção, filtros, tamanho/rótulos/física. Importação requer hash igual.

Exportar PNG do canvas, JSON de layout, CSVs brutos, projeto portátil completo e HTML independente. HTML incorpora assets, estado e evidências representativas (máx. 10 unidades por tópico e 100 contextos adicionais), limite de evidências 20MiB; rotular claramente o recorte e orientar a exportação de projeto para todas as evidências. Explicar quando textos forem incluídos.

Parâmetros iniciais da física: gravitationalConstant -270, centralGravity 0,05, springLength 38, springConstant 0,4, avoidOverlap 0, damping 0,4, minVelocity 0,1. A escala das coordenadas deve ser validada. O vis-network tem aproximações próprias; chamar o controle ForceAtlas2 — movimento interativo e não declarar equivalência numérica ao Gephi. Não converter “Estabilidade 4,95” em damping.

## 3. Etapas de implementação

Seguir por gates. TDD: escrever teste, executá-lo e verificar falha esperada, implementar mínimo, executar para confirmar. Não abrir MainWindow usando runtime pessoal em teste.

1. **Preservar baseline.** Registrar branch/HEAD/VERSION/status, validar alterações locais e runtime. Manter anexos privados. Baseline já executada nesta tarefa: 50 testes dirigidos passaram antes da implementação; executar novamente no worktree.
2. **Provar WebView2/pywebview.** Novo host mínimo e HTML local com 20 nós sintéticos, bridge JS→Python, foco/fechamento, processo sem console e smoke congelado. Aplicativo abre sem pywebview neural presente. Se essa prova falhar, corrigir antes de construir toda a UI.
3. **Corrigir metadados por TDD.** Acrescentar teste com Uci real, etoiles e paras lista; provar bug, reparar SemanticTextBundle.from_corpus usando parse_etoile_token, atualizar fixtures, verificar matrices sem alteração.
4. **Snapshot e worker.** Adicionar Corpus.export_snapshot(path) sem escrever no corpus original; usar SQLite backup e reconciliar linhas por helper atual apenas se estado em memória íntegro. Preservar ocorrências persistidas quando índice em memória ausente. Worker carrega cópia de trabalho porque Corpus.connect/load pode preparar schema. Habilitar só interactive_explorer e embedding_topics. Não enviar texto/matriz no envelope de 64 KiB.
5. **Contrato/pacote.** Implementar graph.json versão 1 e SQLite independente; validação de caminhos, hashes, IDs, números finitos e transação. Adaptar NetworkTextAnalysisResult sem refazer métricas.
6. **Controles de rede.** Implementar busca, zoom, pan, arraste, pausa, fixa, libera, reorganiza, vizinhos, comunidade, métricas de tamanho, rótulos, fonte, separação e tela cheia. Estado visual preservado; filtros não mudam valores do grafo.
7. **Evidências e redes.** Consultas paginadas e destaques por spans; adaptação de similitude; rede de entidades aprovadas e coocorrência sparse; exportar nodes/edges.
8. **CHD e LDA.** Persistir classe→UCE efetiva e não classificados; adaptar CSV gamma por ID de UCI; conectar classes/tópicos a memberships/evidence; histórico antigo incompleto permanece estático com explicação.
9. **Métricas e associações.** Testes em fixtures com cálculo manual para rankings, cosseno, tabelas 2×2, Fisher/BH e contagens por documento. Adaptar visões só de tópicos/mista, categoria e três rankings, com fórmula no detalhe.
10. **Embeddings.** Implementar runner, tokenizer/chunking, encoder batch, cache, MiniBatchKMeans, medição/limites/cancelamento, explicação lexical e UI de parâmetros. Testes unitários com encoder stub; um smoke separado usa modelo baixado explicitamente antes do teste e corpus pequeno.
11. **Histórico/projetos/exports.** Vincular explorador ao resultado e estado de cada aba; copiar pacote inteiro em .lexproj; validar reabertura em diretório movido. HTML e CSVs offline, imagem, layout e avisos de recorte.
12. **Bundle e instalador opcional.** pywebview/assets no bundle principal; Torch em LabiiaLexSemantic.exe sob extensions\\semantic-topics, componente do Inno opcional e desmarcado; modelo fora do bundle principal. Resolver hooks/exclusões conforme PyInstaller. Nenhum download automático. Confirmar startup normal sem Torch.
13. **Qualificar e integrar.** Visual smoke seguindo os 10 controles NID e 12 ações IATexto abaixo; testes, self-test, instalador e logs. Revisar diff, commitar só caminhos explícitos, não fazer push. Trazer commits à main local e concluir na pasta canônica.

## 4. Testes e aceitação

Cobertura implementada em tests/test_interactive_explorer.py (contratos, adaptadores, evidências, métricas e exportação), tests/test_embedding_topics.py (encoder stub, cache e agrupamento) e tests/test_semantic_text_base.py (metadados reais do CorpusBuilder). O smoke do modelo real e a inspeção manual da janela permanecem pendentes; não foram simulados por mocks.

Cobrir: Uci real, IDs não sequenciais, classe CHD não classificada e após agrupamento, gamma, sem tópico ativo, metadado ausente/multivalorado, múltiplas UCEs por UCI, termo multi tópico, N≠F, texto longo, emoji antes do span, substring falsa, entidade composta/alias, conteúdo HTML, categoria degenerada, K inválido, vetor zero, tópico vazio, cache inválido, dependência/modelo ausente, cancelamento, projeto movido e histórico anterior.

Validar os valores de um fixture pequeno manualmente. Exigir igualdade entre CSV e UI. Confirmar associação usando UCI como unidade e p/q apenas para o teste da associação; escore de texto não recebe p-valor.

Smoke NID: localizar; centralizar; conferir métricas; arrastar/fixar; pausar/retomar; filtrar comunidade; só vizinhos; ajustar rótulos/fonte/separação; enquadrar/tela cheia; salvar/reabrir layout.

Smoke IATexto: visão de tópicos; visão mista; selecionar tópico; ver vizinhança; abrir textos; alternar rankings; selecionar termo e conferir N/F/destaques; selecionar categoria/associação; pesos; física; PNG; reabrir estado.

Metas a medir em Windows 16GB (não presumir como já alcançadas): até 10s abrir pacote materializado, até 500ms p95 evidência paginada, até 300ms filtro em até 500 nós/5.000 arestas, cancelamento completo em até 5s após escalonamento, sem cálculo denso N×N. Registrar duração e memória; se a meta falhar, diagnosticar antes de alterar escopo.

Rodar corpus somente em tmp_path. Smoke real em diretório de runtime temporário e backup recuperável. Comparar hashes dos dados pessoais antes/depois. Nunca usar os anexos pessoais como fixtures versionadas.

Comandos finais, da raiz:
- $env:PYTHONPATH=(Get-Location).Path
- venv\\Scripts\\python.exe -m pytest -q tests
- venv\\Scripts\\python.exe -m py_compile main.py src\\ui\\main_window.py src\\ui\\widgets\\results_viewer.py src\\analysis\\semantic_text_base.py src\\analysis\\interactive_explorer.py src\\analysis\\embedding_topics.py src\\interactive_explorer.py src\\core\\json_io.py src\\core\\artifact_manifest.py
- venv\\Scripts\\python.exe main.py --self-test --json-out tmp_self_test_agents.json

Executar buscas de legado do AGENTS.md, git lfs ls-files e git status. Separar testes negativos das referências em código ativo.

## 5. Empacotamento, conclusão e entrega

Mudanças previstas incluem novo código UI/científico/testes/assets e integração em main.py, dispatcher/worker, Corpus, CHD/LDA, ResultsViewer/MainWindow, project.py, spec do PyInstaller, scripts de build, manifests de dependências opcionais e installer/inno/LabiiaLex. Verificar a definição efetiva de métodos duplicados antes da integração.

Plano de dependências: pywebview 6.2.1, vis-network 10.1.1 vendorizado com licença/hash, WebView2 no Windows. Para embeddings: sentence-transformers 6.1.0 e lock CPU resolvido em ambiente separado, snapshot do modelo acima, torch somente no worker opcional. Esta combinação ainda precisa do smoke de empacotamento no worktree antes de afirmar compatibilidade.

Definition of Done:
- [ ] explorador próprio integrado ao resultado ativo;
- [x] controles de rede e tópicos acima implementados; smoke visual manual ainda pendente;
- [x] redes atuais preservam dados e métodos;
- [x] CHD possui pertencimento real; LDA mantém gamma;
- [x] evidências, spans, metadados e N/F são verificáveis por testes;
- [x] fórmulas, denominadores, unidade e proveniência documentados;
- [x] implementação do tópico neural local, opcional, cancelável e reprodutível; teste com modelo real pendente de snapshot local aprovado;
- [x] histórico/projeto carregam pacote independente da sessão;
- [x] HTML e exportações funcionam offline e informam recortes;
- [x] testes dirigidos, suíte, self-test e inicialização CLI do executável congelado registrados; smoke visual da janela pendente;
- [x] nenhum runtime pessoal, vídeo, corpus ou cache adicionado ao Git;
- [ ] buscas do AGENTS.md sem legado ativo e LFS preservado;
- [x] branch canônica main, HEAD igual main, VERSION conferida e main.py no caminho canônico (confirmar novamente após merge);
- [x] nenhum push, publicação automática ou consumo de créditos.

Durante desenvolvimento manter VERSION=1.20.1. Definir release posterior em trabalho próprio.

Se uma evidência não existir, mostre a limitação e mantenha o resultado estático disponível. Nunca transforme inferência em fato.



## 6. Registro de execução — 2026-10-01

A implementação foi feita sobre a base local 6bbd58f, mantendo VERSION=1.20.1. O visualizador reutiliza os resultados existentes e acrescenta adaptadores de rede/similitude/CHD/LDA, pacote portátil com manifest e SQLite paginado, ponte de evidências e UI local em vis-network. A integração em `ResultsViewer` e `MainWindow` abre o pacote do resultado ativo em processo próprio. A entrada congelável ficou em `src/interactive_explorer.py`, isolada dos módulos pesados da aplicação. Os controles interativos e exportações estão em `resources/interactive_explorer/`.

A opção Tópicos semânticos foi ligada ao menu e a um diálogo de parâmetros; o worker CPU opcional opera em processo separado, usa modelo local aprovado, chunking explícito, cache sem pickle, MiniBatchKMeans, progresso e cancelamento. Nenhum peso de modelo foi baixado nem incluído. A leitura de metadados do corpus também foi corrigida para usar `Uci.etoiles` e `parse_etoile_token`, em vez de tratar `Uci.paras` como mapa.

Arquivos centrais: `src/analysis/interactive_explorer.py`, `src/interactive_explorer.py`, `src/analysis/embedding_topics.py`, `src/ui/dialogs/embedding_topics_dialog.py`, `src/ui/main_window.py`, `src/ui/widgets/results_viewer.py` e `resources/interactive_explorer/`. Os testes adicionais estão em `tests/test_interactive_explorer.py`, `tests/test_embedding_topics.py` e `tests/test_semantic_text_base.py`. O helper leve `src/core/json_io.py` evita acoplar validação de manifest à camada de análise.

Verificações executadas no worktree:

- `venv\\Scripts\\python.exe -m pytest -q tests`: **1196 passed, 2 skipped**, em 303,01 s. Um aviso conhecido de runtime ocorreu em `tests/test_gephi_engine.py::test_noverlap_run_basic` (`invalid value encountered in multiply` em `src/analysis/gephi/noverlap.py:110`); não afetou o resultado.
- `main.py --self-test --json-out <arquivo temporário>`: `ok=true`, código 0; importação, recursos, Java 17/Gephi, R 4.6.0/pacotes, CHD/AFC, rede textual e importadores passaram.
- `py_compile` dos módulos alterados e parser PowerShell do build: passaram.
- PyInstaller 6.16.0 congelou `LabiiaLexInteractive.exe` com WebView local; artefato temporário de 18.769.883 bytes. A chamada congelada `--help` encerrou com código 0. Isso prova empacotamento e entrada CLI, não substitui um smoke visual dos controles.
- `node --check resources\\interactive_explorer\\explorer.js` passou.
- Uma primeira execução da suíte usou `.venv-planopus55`, ambiente deliberadamente leve sem `yake`; oito testes preexistentes dessa análise falharam exclusivamente por dependência ausente. A suíte foi repetida com o `venv` completo do projeto, apontado para o código do worktree, e passou integralmente; nenhuma dependência foi adicionada ao ambiente de produção por causa daquele primeiro resultado.

Pendências que precisam permanecer explícitas:

1. Abrir o executável WebView com um pacote de demonstração e percorrer manualmente os controles NID/IATexto da seção 4. A inicialização congelada foi verificada por CLI; ainda não foi feita captura/interação visual da janela.
2. Executar um smoke de embeddings com snapshot local explicitamente aprovado. Os testes automatizados usam encoder stub; o modelo e PyTorch continuam opcionais e nenhum modelo foi baixado automaticamente.
3. Não foi gerado instalador Inno nesta tarefa. O executável principal e o worker neural opcional não foram montados como release; o worker requer ambiente isolado com PyTorch/Sentence Transformers conforme `requirements_embeddings.txt`.
4. As metas de desempenho indicadas na seção 4 ainda não foram medidas em corpus de 16 GB; são metas, não resultados alegados.

Para fechar essas pendências, use corpus sintético ou corpus de demonstração em diretório temporário, nunca os anexos/vídeos como fixtures. Instale o componente embeddings em ambiente próprio, forneça um snapshot local aprovado e execute a seção de smoke antes de distribuir. Só então gere e valide o instalador. Não enviar ao remoto.
