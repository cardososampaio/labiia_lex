# Decisões — LabiiaLex 1.20.1

## D1 — Atribuição do crash do R

O crash de finalização (`0xC0000005`) **não foi reproduzido** nesta máquina em 2026-09-13:
`library(topicmodels)`, `library(igraph)` e `library(ape)` retornaram `rc=0` com `OK`. O script
`Rscripts/lda_topicmodels.R` carrega `jsonlite`, `topicmodels` e `slam` — não `igraph`.

**Decisão:** a correção é genérica sobre o código de saída (P0-B), nunca específica de `igraph` ou
`topicmodels`. O problema fica registrado como sensível ao ambiente; a política estreita mantém o
produto correto nos dois cenários (com e sem crash), sem relaxar a detecção de erro real.

## D2 — `check_packages`

Lacuna confirmada por leitura: parser tudo-ou-nada quando `_run_r_code` falha. Corrigir para
resultado por pacote preservando stdout parcial (P0-C), com sete cenários de teste.

## D3 — `STATE.json` da 1.20.0

Remover somente o texto literal final (`}\n`) que impede o parse. Nenhum valor de estado muda;
E008, E092, E094, E095 e E096 permanecem como estão. A renomeação semântica para
`integrada_nao_verificada` foi considerada e **deliberadamente adiada** por ser decisão de
governança do usuário, não correção técnica; fica registrada como pendência.

## D4 — Paginação e DTM

Adotar row-value `(uce_id, forme_id) > (?, ?)` em `iter_occurrences`: medição própria 1,692 s →
0,309 s, `EXPLAIN QUERY PLAN` SCAN → SEARCH, linhas e ordem idênticas. No consumidor DTM, a consulta
única também foi idêntica e 0,298 s; será adotada com teste de igualdade explícito, mantendo
`iter_occurrences` paginado para usos que precisam de streaming.

## D5 — Higiene de legado

Nenhuma referência ativa a análises aposentadas em `src`, `tests` ou `Rscripts`. Ocorrências em
testes negativos controlados e documentação histórica são aceitáveis pela regra do `AGENTS.md`.

## D6 — PRAGMAs SQLite

Adotar somente após microbenchmark próprio e com testes de persistência/recarga provando que a
transação atômica de `save_corpus` permanece intacta. Efeito esperado: mais velocidade e menos I/O;
nenhum efeito científico.

## D7 — Imports preguiçosos

Adotar se a medição `import src.ui.main_window` mostrar ganho ≥ 30 % e a suíte permanecer verde.
A API pública não muda. O teto medido é grande (~3,4 s de `src.analysis` no perfil de import);
o ganho real será registrado antes/depois.

## D8 — O que não entra

Rust/Go, R persistente, reescrita de UI, `pytest-xdist`, vetorização integral da DTM e renomeação de
status no `STATE.json` da 1.20.0. Motivos no `PLAN.md` §9.

## D9 — Preservação do trabalho do usuário

`config.json`, `history/analysis_history.json`, `docs/plans/labiialex-1.20.0/reports/E005.md`, os
diretórios não rastreados (`Artigo metodológico/`, `Corpus para testes/`, `IAtexto/`,
`.workbuddy-ai/`, `.kilo/`, `docs/reviews/`) e os `tmp_*` **não entram em nenhum commit** e não são
alterados. Permanecem no disco exatamente como estavam.
