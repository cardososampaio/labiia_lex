# LabiiaLex 1.20.0 — plano de execução com Astra e Luna Max

## 1. Objetivo e forma de trabalho

**Este plano substitui o anterior e organiza a versão 1.20.0 em 96 etapas numeradas, com entregas e critérios de aprovação.**

O Astra será o orquestrador: preparará cada tarefa, verificará as alterações, avaliará evidências e atualizará o estado do projeto. A codificação será realizada por subagentes **GPT-5.6 Luna, com esforço de raciocínio `max`**.

O padrão será **uma etapa por rodada**, encerrando em um ponto seguro de continuidade. Uma etapa não será considerada concluída apenas porque o executor declarou sucesso.

Nenhum código ou arquivo de acompanhamento foi criado nesta etapa de planejamento.

### Resultado esperado da versão

- Windows de 64 bits, com 16 GB de RAM como referência principal.
- Centenas de documentos e aproximadamente até 1 milhão de palavras.
- Importação, preparação e análises fora da execução da interface.
- CHD em até **10 minutos no cenário de aceitação definido**, como meta ainda a demonstrar.
- Menor consumo de memória e ausência de tentativas automáticas que agravem falhas.
- Cancelamento real, acompanhamento das etapas e recuperação de resultados intermediários válidos.
- Preservação dos métodos científicos, parâmetros e qualidade visual.
- R mantido na estatística e nas visualizações pertinentes.
- Preservação das funcionalidades ativas, incluindo análises complementares.
- Instalador com configuração inicial pela internet e funcionamento tradicional offline depois.
- Estrutura preparada para IA local e APIs na versão 2.0, sem implementar IA agora.

### Decisões arquiteturais mantidas

| Componente | Decisão |
|---|---|
| Interface | CustomTkinter preservado inicialmente |
| Coordenação | Supervisor local de tarefas |
| Execução pesada | Processos Python separados |
| Estatística e gráficos | R mantido |
| Layouts existentes | Java/Gephi mantidos quando utilizados |
| Persistência | SQLite e arquivos de artefatos |
| Matrizes | Esparsas; processamento por blocos quando necessário |
| Comunicação | Solicitações pequenas e eventos estruturados; arquivos para dados grandes |
| Concorrência padrão | Uma análise pesada por vez |
| Rust | Somente mediante gargalo medido e proposta focal aprovada |
| Go | Fora da implementação desta versão |
| Interface web | Possibilidade futura; desacoplamento preparado agora |
| Projetos antigos | Preservação dos arquivos; migração integral não é prioridade |
| Publicação remota | Fora da execução automática |

---

## 2. Responsabilidades, revisão e controle do consumo

### 2.1. Astra: orquestração e aprovação

O Astra deverá:

1. Conferir o estado real do repositório.
2. Selecionar a próxima etapa com dependências satisfeitas.
3. Preparar uma instrução completa e restrita para o Luna.
4. Despachar o executor com o contexto necessário.
5. Resolver dúvidas técnicas dentro das decisões aprovadas.
6. Examinar o diff e as evidências.
7. Fazer duas passagens de revisão: atendimento da especificação e qualidade técnica.
8. Solicitar correções quando necessário.
9. Integrar somente o trabalho aprovado.
10. Atualizar o registro de continuidade e indicar o próximo passo.

O Astra não assumirá a codificação pesada para compensar uma dificuldade do executor. Ele delimitará a correção e a devolverá ao Luna.

Revisões reduzem o risco de erros; não representam garantia absoluta de ausência de defeitos.

### 2.2. Luna Max: implementação

Cada executor será criado explicitamente com:

- Modelo: `gpt-5.6-luna`.
- Esforço: `max`.
- Contexto inicial enxuto, sem herdar toda a conversa.
- Uma etapa ou subetapa claramente delimitada.
- Diretório de trabalho e arquivos autorizados.
- Critérios de aceitação e comandos de validação.

O Luna deverá implementar, testar e fazer sua própria revisão antes de devolver a entrega.

Ele não poderá:

- mudar a arquitetura por iniciativa própria;
- reduzir corpus, parâmetros ou precisão para cumprir uma meta;
- apagar testes ou referências para obter aprovação;
- editar materiais pessoais;
- introduzir dependências importantes sem a revisão prevista;
- fazer push;
- marcar a própria entrega como aprovada pelo Astra;
- delegar outras tarefas sem autorização do orquestrador.

Se Luna Max estiver indisponível, registrar o impedimento. Não substituir silenciosamente por outro modelo.

### 2.3. Concorrência

**Um executor de código por vez.**

Isso reduz disputas por arquivos, sobreposição de trabalho e custo de coordenação. Agentes adicionais só serão usados para uma verificação independente e delimitada quando o risco justificar, especialmente em mudanças estatísticas.

O executor atual poderá receber uma correção da mesma etapa. Para outra etapa, usar um agente novo, com contexto limpo.

### 2.4. Economia de contexto

- O executor recebe a tarefa atual, contratos pertinentes e arquivos relevantes.
- Não recebe novamente todo o plano e histórico.
- Logs completos ficam no disco.
- A devolutiva contém resumo, arquivos, commit, testes e pendências.
- O Astra não repete a leitura integral de componentes inalterados.
- Testes completos ficam nos marcos apropriados; etapas pequenas usam testes direcionados.
- Não iniciar outra etapa automaticamente ao terminar a atual, salvo pedido para executar um lote.

Não há garantia de um custo fixo por etapa. O modelo Max e as revisões também consomem recursos.

Quando houver informação de quota disponível, verificá-la antes de iniciar outra etapa. Por padrão, não despachar trabalho novo se alguma janela aplicável estiver com 15% ou menos restantes. Essa regra é preventiva, não uma reserva garantida para terminar uma tarefa.

### 2.5. Etapas grandes e tentativas de correção

Se uma etapa exigir alterações em subsistemas independentes, o Astra deverá dividi-la **antes da codificação**:

- `E038.1`
- `E038.2`
- `E038.3`

O identificador original permanece. A etapa principal só termina quando todas as subetapas forem aprovadas.

Após duas rodadas de correção sem resolver o mesmo problema, interromper o ciclo e registrar um diagnóstico. O Astra deverá reformular a tarefa ou identificar uma decisão realmente necessária, evitando tentativas indefinidas.

---

## 3. Continuidade em disco e retomada

### 3.1. Arquivos de acompanhamento

Durante a execução, criar a pasta:

`C:\Users\cardo\Desktop\labiia_lex\docs\plans\labiialex-1.20.0`

Ela conterá:

| Arquivo | Função |
|---|---|
| `PLAN.md` | Plano completo e vigente |
| `STATE.json` | Estado estruturado das etapas |
| `HANDOFF.md` | Resumo curto para retomada |
| `DECISIONS.md` | Decisões arquiteturais e mudanças aprovadas |
| `CONTRACTS.md` | Interfaces entre componentes |
| `INVENTORY.md` | Funcionalidades, caminhos ativos e classificação dos arquivos |
| `tasks/E001.md` etc. | Instrução executável de cada etapa |
| `reports/E001.md` etc. | Resultado, revisão e evidências da etapa |

Logs grandes, corpus privados e resultados extensos de benchmark ficarão fora do versionamento. Os relatórios apontarão para sua localização.

Esses arquivos pertencem ao projeto. Não dependem de memória global do Codex.

### 3.2. Conteúdo mínimo de cada tarefa

Toda ficha deverá conter:

1. Identificador e título.
2. Objetivo concreto.
3. Dependências.
4. Commit de partida.
5. Diretório de execução.
6. Arquivos a consultar.
7. Arquivos que podem ser modificados.
8. Contratos e comportamentos que devem permanecer.
9. Alteração esperada.
10. Testes e critérios de aprovação.
11. Riscos específicos.
12. Condição de interrupção.
13. Formato da devolutiva.

Os caminhos exatos serão derivados do inventário e conferidos no checkout antes do despacho. A ficha não poderá mandar editar arquivos presumidos ou inexistentes sem declarar sua criação.

### 3.3. Estados das etapas

Usar:

`pendente → pronta → em execução → em revisão → aprovada → integrada`

Estados adicionais:

- `bloqueada`
- `interrompida`
- `substituída`, somente com justificativa e referência à substituta.

**Concluída significa integrada e verificada.**

O registro deverá guardar:

- dependências;
- executor;
- commit de partida;
- commit de código;
- testes executados e respectivos resultados;
- localização das evidências;
- parecer do Astra;
- pendências;
- próxima etapa;
- alterações locais não relacionadas;
- localização de eventuais cópias de recuperação.

Somente o Astra altera a aprovação final. O executor fornece o relatório factual.

### 3.4. Handoff obrigatório

O `HANDOFF.md` deverá responder, em poucas páginas:

- Qual é a versão e arquitetura aprovadas?
- Até onde o trabalho foi integrado?
- Qual etapa está aberta?
- O que já foi feito nela?
- O que ainda não foi testado?
- Quais commits e arquivos comprovam o estado?
- Existem processos ou testes em execução?
- Qual é a próxima ação exata?
- Quais problemas conhecidos não devem ser investigados novamente do zero?
- Quais decisões o executor não pode modificar?

O handoff será atualizado antes de uma operação longa e ao terminar cada entrega. Não dependerá apenas da resposta final do agente.

### 3.5. Retomada após interrupção

O novo orquestrador deverá:

1. Ler `HANDOFF.md` e `STATE.json`.
2. Conferir branch, commit e alterações locais.
3. Verificar se os commits registrados existem.
4. Conferir a presença dos artefatos e relatórios citados.
5. Identificar mudanças posteriores à última revisão.
6. Verificar se algum processo registrado ainda está ativo.
7. Retomar a primeira etapa não integrada.

Se os arquivos de acompanhamento discordarem do Git, registrar a divergência e reconciliar o estado antes de prosseguir.

Não repetir uma etapa aprovada sem motivo. Também não confiar em uma marca de conclusão sem evidência correspondente.

### 3.6. Checkpoints e Git

- Implementar em worktree auxiliar criado a partir da `main` verificada.
- Manter a pasta canônica em `main`.
- Preservar alterações locais anteriores à tarefa.
- Integrar localmente cada etapa aprovada.
- Funcionalidades ainda incompletas permanecerão desativadas por configuração interna de desenvolvimento.
- Não expor ao usuário uma transição pela metade.
- Preservar trabalho interrompido em commit de checkpoint claramente identificado, sem tratá-lo como aprovado.
- Não usar `git add .` indiscriminadamente.
- Não publicar, criar release remota ou fazer push automaticamente.

---

## 4. Requisitos técnicos que todas as etapas devem respeitar

### Execução e recursos

- Interface responsável apenas por interação e apresentação.
- Trabalhadores separados para construção do corpus e análises.
- Solicitações identificam projeto, revisão, operação, parâmetros e recursos.
- Dados grandes transitam por arquivos e referências.
- Estados e eventos estruturados, separados dos logs.
- Uma análise pesada por vez; extração com até dois trabalhadores.
- Começar com até duas threads numéricas por processo.
- Agrupar trabalhador, R e Java em árvore controlável no Windows.
- Cancelamento cooperativo, seguido de encerramento forçado quando necessário.
- Nenhum processo pertencente à tarefa poderá ficar órfão.

Orçamento inicial de memória:

> Menor valor entre 8 GiB, metade da RAM física e memória disponível menos reserva de 3 GiB.

Reservar a parcela da interface antes de atribuir o restante ao trabalho. Se o saldo for insuficiente, aguardar ou informar a limitação.

Medir memória comprometida e residente separadamente. Verificar também o espaço em disco.

### Corpus e matrizes

- SQLite como fonte persistente do projeto.
- Textos e ocorrências consultados por partes.
- Contagens indexadas por segmento e forma.
- Revisões explícitas após mudanças de preparação.
- Construção de matrizes pelas ocorrências existentes.
- Matrizes esparsas como padrão.
- Contagens inteiras sem estouro; precisão estatística preservada.
- Matriz densa somente quando pequena ou processada de maneira controlada.
- Nada de materializar todas as contingências quadradas simultaneamente.
- Não truncar documentos ou vocabulário silenciosamente.

### CHD e gráficos

- R/Reinert como caminho padrão.
- Modos simples, duplo e por documento preservados.
- Classificação, perfis, AFC, gráficos e exportações como etapas distintas.
- Falha de gráfico não invalida classificação já concluída.
- Evitar perfis densos calculados antecipadamente no Python.
- Não trocar automaticamente para um motor mais pesado após timeout ou falta de memória.
- Não relaxar filtros científicos silenciosamente.
- Preservar ordem, desempates e critérios de parada nas otimizações.
- Meta de desempenho separada do limite operacional de execução.

### Cache e recuperação

- Chaves próprias para extração, preparação, matrizes, classificação e apresentação.
- Atualização de acesso sem regravar todo o conteúdo.
- Limite inicial de 2 GiB para cache regenerável.
- Fontes e resultados permanentes não entram na limpeza automática.
- Publicação atômica de artefatos.
- Recuperação por etapas concluídas; não prometer retomada no meio de uma iteração da CHD.

### Futuro

- Contratos independentes da interface.
- Identificação estável de documentos, revisões e artefatos.
- Preparar rastreabilidade para transcrição e análise por IA.
- Não implementar modelos, APIs, embeddings, agentes ou telas de IA nesta versão.
- Não construir servidor web ou infraestrutura de nuvem agora.

---

## 5. Etapas numeradas de implementação

A sequência padrão é numérica. Uma etapa só começa quando as anteriores necessárias estiverem integradas. Mudanças de ordem precisam ser registradas pelo Astra, com suas dependências explícitas.

### Bloco A — Preparação, inventário e referência

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E001** | Registrar estado inicial e preparar worktree de implementação | Branch, versão, commit e alterações locais documentados; materiais anteriores preservados |
| **E002** | Gravar plano, estado, handoff e modelos das fichas | Todos os identificadores E001–E096 cadastrados; retomada possível pelos arquivos |
| **E003** | Mapear funcionalidades e caminhos realmente acionados | Cada comando da interface ligado a seus módulos, scripts e dependências |
| **E004** | Relacionar funcionalidades aos testes existentes | Identificados testes reais, simulados, ignorados e lacunas de cobertura |
| **E005** | Registrar ambiente de referência | Python, R, pacotes, Java, hardware e configuração numérica identificados |
| **E006** | Registrar o corpus real indicado pelo usuário e os corpus auxiliares | Manifesto com hashes, dimensões, parâmetros e localização; fontes preservadas |
| **E007** | Criar medidor de tempo, memória e processos | Relatórios por etapa e árvore de processos, com limites protetivos |
| **E008** | Executar baseline da versão atual | Tempos, picos, falhas e resultados registrados; nenhum desempenho inventado |

**Marco A:** saber o que o produto faz e onde o tempo e a memória são gastos.

A indicação do corpus real é pré-requisito de E006. Não iniciar alterações do processamento científico antes de fechar a referência.

### Bloco B — Serviços, processos e controle das tarefas

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E009** | Definir solicitações, eventos e resultados versionados | Contratos pequenos, testados e independentes da interface |
| **E010** | Implementar estados e categorias de erro | Diferenciar erro científico, ambiente, recursos, cancelamento e interrupção |
| **E011** | Extrair construção do corpus da janela principal | Serviço reproduz o comportamento atual em testes de caracterização |
| **E012** | Extrair despacho de análises da interface | Operações identificadas por registro único, mantendo parâmetros atuais |
| **E013** | Criar entrada do processo trabalhador | Executa operação de teste sem inicializar componentes gráficos |
| **E014** | Implementar eventos e logs separados | Progresso estruturado não se mistura à saída de R ou bibliotecas |
| **E015** | Implementar fila serial de tarefas | Apenas uma análise pesada começa por vez; ordem e estados corretos |
| **E016** | Controlar a árvore de processos no Windows | Trabalhador e descendentes rastreados; nenhuma atuação sobre processos externos |
| **E017** | Implementar cancelamento | Pedido reconhecido e árvore encerrada; arquivos incompletos identificados |
| **E018** | Implementar orçamento de memória e disco | Alocações previstas respeitam o orçamento; restrições geram estado compreensível |
| **E019** | Publicar artefatos de tarefas atomicamente | Interrupção não produz resultado final aparentemente válido |
| **E020** | Validar o supervisor de ponta a ponta | Sucesso, erro, cancelamento e morte do trabalhador cobertos por execução real |

**Marco B:** trabalhos pesados podem executar isoladamente e ser interrompidos com segurança.

### Bloco C — Persistência, índices e matrizes

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E021** | Evoluir o esquema SQLite com versão explícita | Banco criado e identificado sem sobrescrever projetos anteriores |
| **E022** | Persistir documentos, metadados e segmentos | Ordem, origem e identificadores preservados ao reabrir |
| **E023** | Persistir contagens e criar índices apropriados | Consultas por segmento e por forma retornam contagens exatas |
| **E024** | Implementar transações e escrita em lotes | Rollback preserva a última situação consistente |
| **E025** | Implementar revisões de preparação | Mudanças invalidam apenas os derivados correspondentes |
| **E026** | Adaptar a interface de acesso ao corpus | Consumidores existentes acessam dados sem carregar todas as ocorrências |
| **E027** | Reconstruir DTM pelas ocorrências | Matriz idêntica à referência; desaparece a varredura integral por segmento |
| **E028** | Separar presença, contagens e exportação esparsa ao R | Dimensões, valores e mapas de identificadores conferidos |
| **E029** | Criar cache persistente de matrizes | Reutilização correta; alteração relevante invalida o cache |
| **E030** | Implementar fechamento e reabertura completos | Projeto reabre sem reconstruir corpus e preserva os dados científicos |

**Marco C:** o projeto passa a usar o disco como armazenamento efetivo, com matrizes reutilizáveis.

### Bloco D — Importação e preparação

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E031** | Unificar descoberta e seleção dos arquivos | Total solicitado e importado explícitos; nenhum corte silencioso em 500 arquivos |
| **E032** | Adaptar texto e importadores tabulares ativos | Fronteiras documentais, campos e texto preservados |
| **E033** | Adaptar DOCX, ODT e coleções compactadas | Extração equivalente e publicação progressiva dos documentos |
| **E034** | Reduzir retenção de objetos na extração de PDF | Texto de referência preservado; memória medida por documento |
| **E035** | Implementar extração com concorrência limitada | Até dois extratores; ordem final determinística e orçamento respeitado |
| **E036** | Separar limpeza, léxico e normalizações | Ordem das transformações e escolhas do usuário preservadas |
| **E037** | Substituir cópias repetidas na segmentação por cursores | Mesmos segmentos, inclusive pontuação e limites especiais |
| **E038** | Integrar preparação opcional e cache por etapa | Mudar preparação não obriga repetir extração válida |
| **E039** | Conectar a importação ao supervisor e à interface | Janela responsiva, progresso real e cancelamento |
| **E040** | Validar importação completa e escalabilidade | Igualdade de documentos, segmentos e contagens; ganho e memória registrados |

**Marco D:** importar e preparar corpus não bloqueia a interface e evita reconstruções desnecessárias.

### Bloco E — CHD e preservação científica

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E041** | Fixar referências dos modos simples, duplo e por documento | Matrizes, parâmetros e resultados de comparação registrados |
| **E042** | Separar a execução da CHD em etapas persistidas | Classificação, perfis, AFC e apresentação têm estados próprios |
| **E043** | Implementar perfis locais por agregação esparsa | Frequências e qui-quadrado equivalentes, sem matriz completa de presença |
| **E044** | Eliminar o cálculo antecipado redundante de perfis | Fluxo principal usa perfis válidos do R; teste prova ausência de trabalho duplicado |
| **E045** | Corrigir a política de falhas e alternativas | Sem mudança automática de motor, filtros ou modo após falha de recurso |
| **E046** | Separar timeout, progresso e meta de desempenho | Ultrapassar dez minutos não dispara outra análise; parâmetros operacionais explícitos |
| **E047** | Instrumentar as fases internas do R | Tempo de AFC, busca, realocação e pós-processamento separado |
| **E048** | Otimizar a busca de divisões no R | Mesmas decisões; menos recomputação e cópias |
| **E049** | Otimizar realocação e estruturas auxiliares no R | Ordem, desempates e critérios de parada preservados |
| **E050** | Proteger o caminho esparso e a decomposição | Sem densificação inesperada; método e sementes registrados |
| **E051** | Recuperar gráficos e exportações sem repetir classificação | Falha visual simulada e recuperação demonstradas |
| **E052** | Executar paridade científica da CHD | Classes, não classificados, perfis e AFC aprovados |
| **E053** | Medir CHD otimizada no corpus-alvo | Relatório comparável à baseline e decisão explícita sobre gargalos restantes |

**Marco E:** CHD fiel, recuperável e com custo medido. A etapa não será aprovada com substituição silenciosa do método.

Se E053 demonstrar necessidade de aceleração compilada, abrir subetapas identificadas, preservando o escopo focal. Rust não entra automaticamente.

### Bloco F — Similitude, grafos e layouts

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E054** | Fixar referências dos coeficientes e grafos | Valores, diagonal, sinais, limiares e desempates registrados |
| **E055** | Calcular contingências por blocos | Resultados exatos sem manter todas as matrizes quadradas em RAM |
| **E056** | Adaptar todos os coeficientes ativos | Pares sem coocorrência tratados corretamente para cada coeficiente |
| **E057** | Persistir matrizes extensas e exportações | Leitura e exportação por partes sem reconstrução integral desnecessária |
| **E058** | Adaptar geração de arestas e árvores | Mesmos grafos e pesos; nenhuma aproximação introduzida |
| **E059** | Adaptar consumidores em R | Ponte não recria as alocações densas eliminadas no Python |
| **E060** | Separar e supervisionar layouts Gephi/Java | Layout cancelável e repetível sem recalcular associações |
| **E061** | Migrar a rede textual ativa | Parâmetros e resultados preservados no novo executor |
| **E062** | Migrar o fluxo CCA ativo identificado no inventário | Funcionalidade existente preservada, sem reintroduzir protótipos retirados |
| **E063** | Validar similitude e redes de ponta a ponta | Equivalência numérica, visual e memória dentro do orçamento |

**Marco F:** redes calculadas com memória controlada e apresentação independente.

### Bloco G — Demais funcionalidades ativas

Este bloco cobre também funcionalidades encontradas no catálogo atual. O inventário E003 determinará os consumidores reais; nomes de arquivos isolados não bastam para classificar algo como ativo ou legado.

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E064** | Migrar estatísticas e frequências | Totais, hapax e distribuições idênticos |
| **E065** | Migrar nuvem de palavras | Dados e qualidade visual preservados; execução supervisionada |
| **E066** | Migrar concordância/KWIC | Contextos corretos e resultados paginados |
| **E067** | Migrar Word Tree e X-Ray | Posições e contextos preservados, sem carregar tudo na interface |
| **E068** | Migrar YAKE | Ranking e preparação equivalentes com parâmetros fixos |
| **E069** | Corrigir transporte e matrizes do LDA | Preservar o motor atual e evitar densificações desnecessárias |
| **E070** | Migrar diagnósticos e gráficos de LDA | Mesmas medidas e possibilidade de refazer apresentação |
| **E071** | Migrar heatmap associativo | Valores corretos e seleção visual separada da base estatística |
| **E072** | Migrar mapa temático | Comunidades, métricas e gráficos preservados |
| **E073** | Migrar CHD temática | Dependências coordenadas sem repetir cálculos válidos |
| **E074** | Migrar sentimentos | Léxico, polaridade e agregações preservados |
| **E075** | Migrar emoções | Categorias e resultados do léxico preservados |
| **E076** | Migrar bigramas | Contagens, fronteiras e rede equivalentes |
| **E077** | Migrar trigramas | Contagens e regras de formação equivalentes |
| **E078** | Migrar Wordfish | Resultados e convenções do modelo preservados |
| **E079** | Migrar Voyant Suite ativa | Painéis usam o novo acesso a dados sem regressão funcional |
| **E080** | Migrar Keyness e especificidades | Comparações entre subconjuntos e estatísticas equivalentes |
| **E081** | Migrar os fluxos de matriz | AFC, CHD e similitude de matrizes continuam disponíveis e supervisionadas |
| **E082** | Migrar prototípica e distância de Labbé quando ativas | Resultados de referência preservados; alocações extensas controladas |

**Marco G:** todas as funcionalidades ativas estão cobertas. Se E003 identificar outra função ativa, ela deverá ganhar subetapa numerada antes da aprovação deste marco.

As etapas que agrupam funções com consumidores diferentes serão desdobradas pelo Astra antes do despacho, conforme a regra de tamanho.

### Bloco H — Experiência, continuidade e preparação para IA

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E083** | Integrar histórico, relatórios e exportações | Resultados reabrem sem recomputar; arquivos anteriores preservados |
| **E084** | Paginar textos, tabelas e navegação | Interface acessa grandes projetos com carregamento limitado |
| **E085** | Finalizar cache e ciclo de vida dos objetos | Limpeza segura; fechamento libera imagens, conexões e trabalhadores |
| **E086** | Implementar rastreabilidade e contratos necessários à IA futura | Origem, revisão e artefatos identificados; nenhum modelo ou chamada externa implementado |

**Marco H:** uso cotidiano não causa crescimento contínuo de memória e a estrutura não depende da interface atual.

A recuperação após interrupção deverá ser exercitada nesse marco, usando os mecanismos construídos em E019, E025, E030 e E051.

### Bloco I — Distribuição e instalação

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E087** | Fixar manifestos de dependências e versões de distribuição | Componentes necessários identificados; sem dependências flutuantes na instalação |
| **E088** | Empacotar Python e o modo trabalhador | Executável inicia UI ou trabalhador corretamente, sem exigir Python externo |
| **E089** | Automatizar preparação do R compatível | Ambiente próprio do aplicativo e detecção de instalação compatível |
| **E090** | Implementar download inicial, reparo e retomada | Falha de rede recuperável; pacotes disponíveis offline após configuração |
| **E091** | Integrar JRE/Gephi e demais recursos necessários | Layouts funcionam no aplicativo instalado; recursos LFS conferidos |
| **E092** | Validar instalação limpa, atualização e desinstalação | Sem compiladores para o usuário; projetos preservados; funcionamento offline demonstrado |

**Marco I:** o usuário consegue instalar e usar o programa sem preparar manualmente o ambiente científico.

### Bloco J — Qualificação e entrega

| Etapa | Entrega concreta | Critério de aprovação |
|---|---|---|
| **E093** | Executar regressão funcional, falhas e recuperação | Todas as funções ativas cobertas; cancelamento, disco cheio e processos órfãos verificados |
| **E094** | Executar benchmarks finais | CHD, importação, memória, interface e ciclos repetidos medidos no cenário definido |
| **E095** | Auditar equivalência científica e visuais do aplicativo instalado | Resultados e gráficos aprovados; testes obrigatórios realmente executados |
| **E096** | Consolidar documentação, build e versão local | `1.20.0`, hashes, relatório final, `main` materializada e handoff de manutenção |

**Marco final:** a versão só será considerada concluída se os critérios abaixo estiverem demonstrados. Build bem-sucedido sozinho não encerra o projeto.

---

## 6. Critérios objetivos de aprovação

### 6.1. Paridade científica

| Elemento | Critério |
|---|---|
| Documentos e metadados | Preservação integral |
| Preparação e segmentação | Mesma saída para a mesma configuração |
| Contagens e matrizes inteiras | Igualdade exata |
| CHD | Mesmas atribuições após correspondência de rótulos; não classificados preservados |
| Valores contínuos | Tolerância inicial `rtol=1e-7`, `atol=1e-9` |
| AFC | Tratar inversão de sinal; comparar subespaços quando houver autovalores repetidos |
| Similitude | Coeficientes, sinais, diagonal e tratamento de casos especiais preservados |
| Redes | Arestas, pesos e desempates equivalentes |
| Visualizações | Mesmos dados e legibilidade preservada; inspeção real dos gráficos |

O Luna não poderá ampliar tolerâncias ou atualizar referências automaticamente para acomodar diferenças. Mudanças precisam de análise do Astra e registro.

Não forçar a quantidade desejada de classes para aparentar equivalência.

### 6.2. Meta de CHD

Cenário principal:

- Até aproximadamente 1 milhão de palavras.
- Centenas de documentos.
- Máquina de 16 GB equivalente à referência.
- Armazenamento local.
- Corpus preparado.
- Modo simples, `classif_mode=1`.
- Segmentação de referência de 40 palavras.
- Parâmetros, sementes, dicionários e versões congelados no manifesto.
- Sem alterar limites de vocabulário entre comparações.

Medir:

> Construção ou obtenção da matriz → classificação → perfis → AFC → gráficos padrão → gravação dos resultados.

Importação será medida separadamente.

Registrar a primeira execução e, após uma execução de estabilização, realizar três repetições de aceitação. **As três deverão terminar em até 600 segundos.**

Não satisfazer o benchmark reaproveitando uma classificação pronta. O estado permitido dos caches será registrado e idêntico entre as versões comparadas.

Modos duplo e por documento terão medições próprias. A meta do modo simples não será apresentada como garantia universal.

### 6.3. Outras metas

| Dimensão | Critério |
|---|---|
| Interface | Resposta a comandos simples em até 250 ms no percentil 95, no ensaio controlado |
| Cancelamento | Reconhecimento em até 250 ms; encerramento da árvore em até 5 s |
| Memória | Dentro do orçamento, medindo Python, R e Java pertencentes à tarefa |
| Reabertura | Resumo e primeira página de projeto preparado em até 5 s |
| Repetição | Vinte ciclos sem tendência crescente; memória estabilizada dentro de 15% da referência após aquecimento |
| Importação | Meta de pelo menos 2× no corpus problemático quando a baseline concluir; extração e preparação medidas separadamente |
| Histórico | Reabrir resultado sem repetir estatística |
| Corpus maior | Concluir com recursos controlados ou informar limitação preservando o projeto |
| Máquina de 8 GB | Ensaio secundário com corpus menor, sem prometer o mesmo tempo |

Se a baseline não concluir, informar ganho de capacidade, etapas alcançadas e consumo. Não calcular aceleração com um tempo inexistente.

### 6.4. Falhas obrigatórias nos testes

- Corpus vazio, pequeno ou degenerado.
- Vocabulário vazio após filtros.
- Documento excepcionalmente longo.
- Mais de 500 arquivos.
- Preparação opcional e normalizações aprovadas.
- Idiomas atualmente suportados.
- Fronteiras de documentos, expressões e segmentação.
- Arquivos corrompidos, protegidos ou sem texto.
- Caminhos com espaços e acentos.
- Falta de disco.
- Cache inválido ou incompleto.
- R ausente ou pacote incompatível.
- Cancelamento durante importação, classificação e apresentação.
- Fechamento inesperado.
- Falha visual após classificação válida.
- Falta de memória sem troca de método.
- Ausência de processos órfãos.
- Reabertura após interrupção.
- Execução a partir do aplicativo instalado.

Teste científico obrigatório ignorado por ausência de R ou corpus é **pendência**, não aprovação.

### 6.5. Regra para resultados abaixo da meta

Se E094 falhar:

1. Registrar o critério e a medição.
2. Identificar o estágio dominante.
3. Abrir subetapa corretiva numerada.
4. Preservar o corpus e os parâmetros de aceitação.
5. Repetir apenas as verificações afetadas e a medição final pertinente.

A versão não será declarada aprovada reduzindo silenciosamente o objetivo.

Para considerar um kernel compilado, exigir:

- gargalo responsável por pelo menos 25% do tempo restante;
- interface focal e estável;
- paridade demonstrada;
- ganho mínimo proposto de 20% no tempo total;
- comparação do consumo de memória;
- empacotamento sem compilador no computador do usuário.

Se isso exigir uma mudança arquitetural maior, a etapa fica bloqueada para decisão explícita. Não iniciar uma reescrita integral automaticamente.

---

## 7. Instalação, compatibilidade e versão 2.0

### Instalação

- Empacotar Python com o aplicativo.
- Preparar R e pacotes necessários na configuração inicial.
- Manter ambientes do aplicativo separados dos pessoais.
- Preservar uso avançado de R externo compatível.
- Validar R 4.6.0 e versões anteriores pertinentes quando seus pacotes forem instaláveis.
- Verificar versões e hashes dos componentes distribuídos.
- Não instalar pacotes durante uma análise.
- Não exigir Rtools, Rust, Go ou compiladores do usuário.
- Permitir reparo e retomada após falha de conexão.
- Não transformar `udpipe`, `stm`, `tall` ou funcionalidades opcionais em requisitos gerais.
- Preservar dados na atualização e na desinstalação.
- Validar em Windows limpo e com internet desativada após a configuração inicial.

### Compatibilidade e organização

O inventário, e não apenas o `AGENTS.md`, determinará quais caminhos estão ativos. Conflitos entre documentação e código deverão ser registrados.

Não apagar funções ativas por parecerem antigas. Não reintroduzir funcionalidades retiradas. Não usar a reorganização para mexer em materiais pessoais.

Projetos antigos e exportações serão preservados. A nova versão poderá oferecer uma importação controlada quando necessária, mas não haverá migração destrutiva automática nem obrigação de compatibilidade reversa com o novo esquema.

### Preparação para IA

A E086 deverá preparar:

- origem dos documentos e segmentos;
- revisões e transformações;
- identificadores de artefatos;
- tarefas extensíveis;
- distinção entre fonte, derivado e futura sugestão de modelo;
- contratos documentados para modelos locais e serviços externos.

A futura transcrição poderá relacionar texto a mídia e intervalos temporais. A análise por IA poderá registrar modelo, versão, prompt, parâmetros, material utilizado e revisão humana.

**Não implementar nesta versão:** transcrição, modelos locais, chamadas a APIs, embeddings, bancos vetoriais, agentes, cobrança ou telas de IA.

---

## 8. Encerramento de cada rodada

Ao finalizar uma rodada, o Astra deverá devolver um resumo curto:

> **Etapa:** E027 — construção da matriz pelas ocorrências  
> **Estado:** integrada  
> **Entrega:** descrição concreta da mudança  
> **Validação:** testes e evidências pertinentes  
> **Commit:** identificador verificável  
> **Pendências:** somente as existentes  
> **Próxima:** E028  
> **Retomada:** caminho do handoff atualizado

Esse é um modelo de relatório, não uma etapa já realizada.

A rodada encerra com:

- trabalho aprovado integrado localmente;
- ou trabalho incompleto preservado e identificado;
- arquivos de continuidade atualizados;
- nenhum agente continuando a modificar arquivos após o encerramento;
- pasta canônica em `main`;
- próxima ação inequívoca.

Ao fim de E096, confirmar `HEAD == main`, versão **1.20.0**, build final correspondente e entrada visível em:

`C:\Users\cardo\Desktop\labiia_lex\main.py`

O trabalho permanecerá local até uma solicitação explícita de publicação.
