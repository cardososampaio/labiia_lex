# AGENTS.md - LabiiaLex

Este repositorio-fonte fica em `C:\Users\cardo\Desktop\labiia_lex`.
A arvore ativa do produto esta na raiz do Git; nao ha subdiretorio de produto
para o codigo-fonte publicado.

Nao editar `C:\Users\cardo\Desktop\lexianalyst` para trabalho de produto.
Esse caminho e legado e nao deve receber mudancas da 1.0.9.

## Produto

LabiiaLex 1.10.x e uma aplicacao Windows em Python + R + CustomTkinter para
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

py -3 -m pytest -q tests
py -3 -m py_compile main.py src\ui\main_window.py
py -3 main.py --self-test --json-out tmp_self_test_agents.json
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
