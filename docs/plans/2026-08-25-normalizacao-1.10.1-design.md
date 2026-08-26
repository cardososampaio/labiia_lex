# LabiiaLex 1.10.1: correcoes da normalizacao

## Objetivo

Iniciar a versao 1.10.1 corrigindo a navegacao do menu Normalizar, tornando a selecao Sim/Nao confiavel e legivel e permitindo retirar variantes individuais antes de aplicar a normalizacao ortografica.

## Base de trabalho

- Branch: `codex/1.10.1-normalizacao`.
- Base: `main` no commit `a3e9c42` (tag `v1.10.0`).
- Worktree isolado: `C:\Users\cardo\.config\superpowers\worktrees\labiia_lex\1.10.1-normalizacao`.
- O checkout original e suas alteracoes pessoais permanecem intocados.

## Desenho aprovado

### Faixa Normalizar

Ao acionar `Normalizar formas` ou `Preparar corpus`, a faixa secundaria com as duas opcoes permanecera montada. O dialogo modal cobre a interacao enquanto estiver aberto; ao fecha-lo, o usuario retorna naturalmente para as mesmas duas opcoes. Nao serao criados callbacks de ciclo de vida entre a faixa e cada dialogo.

### Selecao Sim/Nao e contraste

O toggle ocorrera no pressionamento unico sobre a primeira coluna. O manipulador consumira o evento quando efetuar a mudanca, evitando que o comportamento nativo de selecao do `ttk.Treeview` concorra com o toggle. Tanto o estado selecionado do Treeview quanto as tags de linha definirao explicitamente fundo e texto com as cores semanticas do tema.

### Edicao das variantes

O duplo clique na coluna `Variantes encontradas` abrira um popup modal. A forma canonica sera exibida como fixa; cada outra variante aparecera marcada individualmente. Ao salvar:

- apenas as variantes mantidas permanecem em `FuzzyCluster.variants`;
- a forma canonica continua no cluster mesmo que nao apareca como opcao removivel;
- a celula da tabela e atualizada imediatamente;
- se nenhuma variante alem da canonica permanecer, a linha passa automaticamente para `Nao`.

Cancelar ou fechar o popup nao modifica o cluster.

### Inicio da versao

`VERSION`, o fallback interno, o badge e a secao de novidades do README passarao a indicar 1.10.1. A descricao historica da 1.10.0 sera preservada. Build e publicacao do instalador ficam fora deste primeiro conjunto de correcoes.

## Testes e validacao

Cada comportamento sera implementado em TDD: primeiro um teste de regressao falhando, depois a mudanca minima. A validacao final inclui testes direcionados, suite pytest completa, compilacao dos pontos de entrada, autoteste da aplicacao, buscas de legado exigidas por `AGENTS.md`, `git diff --check` e inspecao visual do dialogo renderizado.
