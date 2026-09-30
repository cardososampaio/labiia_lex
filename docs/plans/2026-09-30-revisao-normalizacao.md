# Revisao da normalizacao 1.20.1 — Implementation Plan

> Executar localmente na main autorizada pelo usuario, com depuracao sistematica e verificacao antes de concluir.

**Goal:** verificar a90d257, corrigir as pendencias confirmadas e registrar medidas reproduziveis.

**Architecture:** reutilizar o reparo conservador de Lexicon e os gates compartilhados. Propagar o lexico apenas onde o corpus esta disponivel; conservar as APIs genericas.

**Tech Stack:** Python 3.13 do venv, pytest existente, R 4.6.0, stdlib.

## 1. Baseline (concluido antes de editar)

- Ler AGENTS.md inteiro; confirmar main/HEAD/VERSION/status e LFS.
- Executar pytest -q tests -rs, py_compile e self-test; registrar skips e resultados.
- Reproduzir com casos independentes escapes, reparo, stopwords e dicionario.

## 2. Reparo e saidas com lexico

- Adicionar casos numericos e es/en em tests/test_fused_n_artifacts.py; rodar e confirmar a falha numerica.
- Em src/core/lexicon.py, restringir reparo a portugues e reconhecer remainder iniciado por digito antes do limite de tamanho.
- Testar o gate visual compartilhado; excluir apenas artefatos comprovados pelo lexico em portugues, preservando a regra de onset especifica da CHD.
- Passar lexicon no dendrograma aprimorado e no gate AFC em src/analysis/chd_reinert.py.
- Testar exportacoes AFC e layout do dendrograma, conferindo que dados brutos nao sao reescritos.
- Propagar corpus/lexicon nos helpers de extras, selecao de similitude e CHD tematico; conservar defaults dos helpers estaticos.
- Rodar testes focais e fazer commit fix(normalizacao) com caminhos explicitos.

## 3. Ambiente, runtime e desempenho

- Medir cleantext/emoji em subprocessos com timeout; repetir sob pressao de RAM controlada e liberar toda alocacao no finally.
- Rastrear alteracoes de history/analysis_history.json e config.json por teste, antes de propor isolamento.
- Executar teste de fila; estabilizar apenas se reproduzir flake, sem alterar o contrato.
- Verificar testes R condicionados indevidamente a R_HOME e atualizar para resolver runtime/usar fixtures e API atuais.
- Pedir caminhos dos corpora ausentes; nao fabricar referencia nem versionar corpus pessoal.
- Medir reparo em texto grande e delta dos dicionarios no mesmo corpus local disponivel, identificando preparacao e limites.

## 4. Fechamento

- Registrar evidencias, pendencias e perguntas em docs/reviews/2026-09-30-normalizacao.md e AGENTS.md.
- Executar suite completa, py_compile e self-test novamente.
- Restaurar history/analysis_history.json e config.json; verificar legado, LFS e diff.
- Fazer commits locais explicitos; confirmar main, HEAD == main, VERSION 1.20.1, main.py canonico e status limpo; sem push.
