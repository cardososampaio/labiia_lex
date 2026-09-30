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

## Pendencias registradas em 2026-09-30

Notas deixadas pelo agente que corrigiu o artefato "n" colado, ampliou as
stopwords em portugues e adotou o `lexique_pt` oficial (commits `60cda6a`,
`67b54e7`, `ab04d62` na `main`). Nada aqui foi executado; e fila de trabalho
para o proximo agente.

### 1. Problemas conhecidos (nao corrigidos)

1.1. `n23`, `n1h`, `n06` remanescentes em corpora antigos.
`src/core/text_codec.py` corrige esses casos quando a barra invertida ainda
existe no arquivo. `Lexicon.repair_fused_token` **nao** trata numeros, entao um
corpus que ja perdeu a barra mantem `n23` e `n1h`. Impacto medido no
`skill/corpus/outputs/chd/prepared_corpus.json`: 1 ocorrencia de `n23` e 2 de
`n1h` continuam la. Sugestao: estender o reparo para `n` + digito (descartando
o `n`) ou filtrar esses tokens na importacao, sempre com teste.

1.2. `render_chd_dendrogram` sem `lexicon` em um dos call sites.
`src/analysis/chd_reinert.py:2342` (dendrograma aprimorado em Python) chama a
funcao sem `lexicon=`, enquanto `src/analysis/reinert/engine.py:890` ja passa.
Consequencia: o dendrograma aprimorado pode exibir termos n-colados em corpora
antigos mesmo com o gate corrigido nas outras saidas. Basta alinhar o call site.

1.3. `is_chd_visual_content_term` sem `lexicon` em `chd_reinert.py:2728`.
Esse ponto monta o vocabulario do AFC e ainda usa o gate sem lexico, aceitando
`nrafael`/`nfabricio` como conteudo. Verificar o contexto antes de mudar: essa
lista tambem alimenta exportacao de dados, e nao apenas o grafico.

1.4. Gates sem lexico em analises nao-CHD.
Continuam sem `lexicon=`: `src/analysis/_extras_common.py:63`,
`src/analysis/similarity.py:655`, `src/analysis/thematic_chd_analysis.py:88` e
`src/core/text_processor.py:79`. Nesses fluxos o lexico costuma estar
disponivel via corpus; passar o objeto permitiria reusar a mesma regra de
reparo. Avaliar caso a caso, porque `is_visual_content_term` e menos estrito
que o gate CHD (nao aplica a regra de onset).

1.5. `internet_cleaner` depende de `cleantext`, que pode demorar minutos.
Em maquina com memoria pressionada, a primeira chamada de `cleantext.clean()`
nao retornou em 180 s (testado com o `venv` do produto e com o Python global
3.14; o pacote compila tabelas grandes na inicializacao). O produto tem fallback
regex e funciona; o vendor do skill tambem, porque usa o mesmo modulo. Nao e
regressao, mas vale medir: se o atraso ocorrer com o usuario esperando, mover o
`import` para thread/processo com timeout, ou fixar o fallback regex.

1.6. `history/analysis_history.json` some durante a suite.
Rodar `pytest` faz o arquivo constar como deletado (`git status`); e preciso
`git checkout -- history/analysis_history.json` ao final. Investigar qual teste
apaga o arquivo e isolar em `tmp_path`.

1.7. Flake em `tests/test_resource_budgets.py`.
`test_queue_accepts_following_task_after_budget_stop` falhou uma vez na suite
completa e passou isolado e nas execucoes seguintes (timeout de fila). Se voltar
a falhar, tratar como flake de temporizacao, nao como regressao funcional.

### 2. Testes nao realizados (fila sugerida)

2.1. Paridade CHD com R nao foi exercitada. O teste existe
(`tests/test_chd_afc_parity_reference.py`) mas exige
`LABIIA_CHD_PARITY_CORPUS` apontando para o `.txt` de referencia. Rodar com o
corpus do professor e comparar com `tests/data/reference_chd_afc/`.

2.2. A suite completa roda com 3 `skipped`. Conferir quais sao e se algum
deveria ser executado com o ambiente atual (R, Java e `gephi-runner` estao
disponiveis nesta maquina).

2.3. O corpus real de entrevistas nao foi reprocessado de ponta a ponta.
A verificacao mediu o reparo texto a texto (34 artefatos -> 0), mas nao rodou
CHD/LDA/similitude completos sobre o corpus corrigido para comparar com os
artefatos antigos em `history/artifacts/`. Sugestao: rodar a CHD completa e
comparar `formes.csv`, `chistable.csv` e as classes antes/depois.

2.4. Nao ha teste do reparo com corpus em espanhol ou ingles. O gate e o reparo
so agem em portugues, mas nada impede regressao em corpora multilingues.
Adicionar casos em `tests/test_fused_n_artifacts.py`.

2.5. Nao ha teste de desempenho do reparo. `repair_fused_n_prefix` percorre o
texto com regex; em corpus grande, medir tempo antes de usar em producao.

2.6. O dicionario oficial mudou resultados de analises existentes (478 formas
passam a ativas, 30 viram stopwords). Nao foi medido o impacto numerico em um
corpus real. Sugestao: comparar frequencias de vocabulario e perfis CHD antes e
depois da troca, com o mesmo corpus, e registrar a diferenca para o usuario.

### 3. Questoes sugeridas para decisao do usuario

3.1. `pessoas` virou stopword com o dicionario oficial. Em analises de discurso
isso pode ser desejavel (palavra generica) ou ruim (sujeito da pesquisa).
Confirmar se mantem.

3.2. O reparo de prefixo `n` tem quatro guardas para nao estragar palavras
reais. Se aparecerem falsos positivos, o caminho e endurecer
`FUSED_N_MIN_REMAINDER` ou exigir a referencia de corpus sempre, em vez de
aceitar o onset impossivel sozinho.

3.3. O skill global em `~/.config/opencode/skills/labiia_lex` e
`~/.agents/skills/labiia_lex` foi sincronizado com o dicionario e as correcoes.
Decidir se isso deve ser repetido a cada release (script
`scripts/sync_skill_to_codex.py` existe no repositorio) ou se o vendor do skill
deve ser gerado automaticamente a partir do produto.
