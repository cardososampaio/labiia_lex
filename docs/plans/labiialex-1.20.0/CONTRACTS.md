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

## Interfaces ainda não implementadas

A existência destes contratos no plano não significa que a interface já exista no produto. Os detalhes devem ser definidos e revisados nas etapas correspondentes, depois de conferidos os consumidores reais.

- Solicitações, eventos, resultados e categorias de erro versionados — previstos para E009–E010; campos e serialização ainda não definidos.
- Entrada do processo trabalhador e árvore de processos no Windows — previstas para E013 e E016; nenhum entrypoint novo é declarado nesta documentação.
- Estados, cancelamento, orçamento de memória/disco e publicação atômica de artefatos — previstos para E010, E017–E019; sem API inventada nesta E002.
- Esquema SQLite, acesso por partes, índices, revisões e cache persistente — previstos para E021–E030; tabelas e migrações ainda não foram desenhadas.
- Consumidores de importação e análise, despachos e caminhos exatos — dependem do inventário E003; esta documentação não classifica arquivos por nome.
- Rastreabilidade e contratos para IA futura — prevista para E086; não implementada nesta versão documental.

Antes de qualquer despacho, o Astra deve conferir este documento, o inventário, o checkout e os arquivos reais. Uma ficha futura só se torna despachável depois dessa conferência.
