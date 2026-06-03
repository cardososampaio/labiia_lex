# AGENTS.md - LabiiaLex

Este repositorio-fonte fica em `C:\Users\cardo\Desktop\analisador`.
A arvore ativa do produto esta na raiz do Git; nao ha subdiretorio de produto
para o codigo-fonte publicado.

Nao editar `C:\Users\cardo\Desktop\lexianalyst` para trabalho de produto.
Esse caminho e legado e nao deve receber mudancas da 1.0.9.

## Produto

LabiiaLex 1.0.9 e uma aplicacao Windows em Python + R + CustomTkinter para
analise textual computacional. O foco atual e estabilidade: importacao rapida,
preparacao opcional do corpus, CHD, similitude, LDA, YAKE, redes, mapa
tematico, sentimentos, bigramas, trigramas e fluxos de matriz.

## Regras de manutencao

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
cd C:\Users\cardo\Desktop\analisador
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
