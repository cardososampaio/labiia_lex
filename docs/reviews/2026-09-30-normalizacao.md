# Revisão da normalização — LabiiaLex 1.20.1

Revisão de 30/09/2026, iniciada no checkout limpo da `main`, em
`a90d25710b7a8235b2c7a53d0393383527fc74d7`. `VERSION` foi conferido como
1.20.1. O interpretador executado foi `venv\Scripts\python.exe`, Python
3.13.15; R 4.6.0, JRE 17.0.18 embutido e gephi-runner estavam disponíveis.
`AGENTS.md` foi lido integralmente antes das alterações. Nenhum push, reset de
cotas, edição do checkout legado ou sincronização de skills globais foi feito.

## Correções locais

| Commit | Resultado |
| --- | --- |
| `1796c97` | Reparo de prefixos numéricos; restrição do reparo a português; léxico propagado aos gates contextuais e ao dendrograma. |
| `b44502a` | Ambiente filho R corrigido para locale Windows; integrações R e teste de referência atualizados para as APIs atuais. |
| `24b4d14` | Mantido o skip condicional das integrações quando o resolvedor não encontra R. |

O reparo agora transforma `n23`, `n1h` e `n06` em `23`, `1h` e `06`, mesmo
quando a barra invertida já foi perdida. A guarda de formas conhecidas continua
protegendo entradas do dicionário. Uma cópia do JSON antigo passou de 1 `n23`
e 2 `n1h` a zero desses artefatos; o original foi preservado.

O gate visual geral passou a rejeitar artefatos cujo reparo é comprovado pelo
léxico. A regra mais ampla de onset/`nao` continua específica da CHD. O léxico
do corpus foi encaminhado nos fluxos de bigramas, trigramas, Wordfish, XRay,
similitude, CHD temático e matrizes. Defaults das APIs estáticas foram mantidos.
Não foram adicionadas dependências ou regras gerais de exclusão de nomes.

O dendrograma aprimorado realmente omitia o léxico; foi corrigido. No AFC,
o gate citado também o omitia, mas a seleção anterior dos perfis já usava o
léxico: **não foi confirmado vazamento naquele fluxo**. O argumento foi
explicitado e um teste confere o CSV exportado, frequências, chi2 e preservação
dos perfis brutos. O teste do dendrograma confere o conteúdo enviado ao layout.

Casos novos demonstraram que o reparo antigo também alterava palavras
artificiais em inglês/espanhol (`nparticipation`, `ncultura`). A guarda de idioma
foi corrigida; `nature`, `native`, `name`, `naciones` e stopwords desses idiomas
estão cobertos. A heurística portuguesa não recebeu endurecimento adicional.

As integrações R estavam condicionadas a `R_HOME`, embora o resolvedor
encontrasse R nesta máquina. Ao executá-las, apareceram construtores e chamadas
de `run` obsoletos. Agora usam as APIs atuais, `output_dir`, banco/corpus em
`tmp_path` e parâmetros válidos. A CHD de integração exige o backend R nativo,
com fallback portado desativado; sua fixture é suficientemente grande para os
limiares nativos. O teste de paridade histórica também foi atualizado para
CorpusBuilder/léxico/fechamento do banco e parâmetros do README, sem substituir
o corpus de referência ausente.

Foi confirmada uma causa ambiental adicional: R Windows rejeita o locale
Unix `C.UTF-8` herdado e falha ao carregar scripts UTF-8 válidos. O helper
compartilhado em `src/core/r_runtime.py` remove somente `C.UTF-8`/`C.utf8`
de `LANG` e `LC_*` no ambiente filho Windows; mantém outros locales e não
altera `os.environ`. RExecutor e RBridge reutilizam esse helper. Os scripts R
não estavam corrompidos e não foram modificados.

## Verificação

Comandos executados antes e depois das correções:

```powershell
$env:PYTHONPATH=(Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests -rs
venv\Scripts\python.exe -m py_compile main.py src\ui\main_window.py
venv\Scripts\python.exe main.py --self-test --json-out tmp_self_test_agents.json
```

| Execução | Resultado |
| --- | --- |
| Baseline `a90d257` | 1173 passed, 4 skipped, 1 warning; 191,47 s |
| Suíte com auditoria de runtime, antes do último teste de ausência de R | 1184 passed, 3 skipped, 1 warning; 198,50 s |
| Suíte final após todos os commits de código | **1186 passed, 2 skipped, 1 warning; 190,86 s** |
| `py_compile`, inicial e final | Exit code 0 |
| Self-test completo, inicial e final | **`ok: true`, `errors: []`, `exit_code: 0`** |

O self-test final também confirmou R/pacotes obrigatórios, Java/Gephi, pipeline
textual R, importadores, dependências semânticas, AFC e nuvem de palavras.
Não houve timeout R no self-test final.

Os skips não são uma contagem constante; estes são os motivos observados:

| Execução | Teste/local | Motivo informado |
| --- | --- | --- |
| Todas | `tests/test_chd_afc_parity_reference.py:64` | `LABIIA_CHD_PARITY_CORPUS` não definido; TXT original ausente. |
| Baseline | `tests/test_integration.py:138` e `:158` na árvore inicial | Guarda por ausência de `R_HOME`; corrigida. Ambas as integrações R passaram depois. |
| Baseline | `tests/test_guided_tour_first_frame.py:58` | Tcl: `invalid command name "tcl_findLibrary"`. |
| Auditoria | Mesmo arquivo, `:58` e `:108` | Tcl/Tk: `Can't find a usable tk.tcl`. |
| Final | Mesmo arquivo, `:108` | Tcl/Tk reportou `Can't find a usable tk.tcl` e falha ao ler `ttk/fonts.tcl`. |

Os dois testes do guided tour passaram isoladamente. A variação do Tk dentro
da suíte permanece registrada, sem alegar causa raiz confirmada ou instalação
permanentemente indisponível. O único warning da suíte é o já existente
`RuntimeWarning: invalid value encountered in multiply`, em
`src/analysis/gephi/noverlap.py:110`.

Casos independentes confirmaram que escapes literais viram separadores sem
produzir `npalavra`; `npalestrante`, `nrafael`, `nfabricio`, `ncristiano` e
`nnão` são reparados. Foram preservados `novo`, `nada`, `noite`, `nome`,
`nosso`, `normal`, `nunca`, `niterói`, `número`, `níveis`, `negócio`,
`narrativas`, `nacional`, `nativamente`, `native` e `name`.

Os correlatos solicitados de outro/desse/nesse/todo/muito/vários,
nisso/nisto/disso/disto, algum/nenhum, possessivos e demonstrativos foram
conferidos no gate. O dicionário oficial carregou **142.622 entradas**;
`deve`, `devem`, `deverá` (`ver_sup`), `horas`, `milhões`, `pessoas`,
`vários` e `várias` foram confirmados como suplementares.

## Runtime e cleantext

Uma auditoria da suíte inteira, por teste, registrou hashes e tentativas de
remoção de `history/analysis_history.json` e `config.json`. Resultado:
**zero alterações, zero tentativas de remoção dos alvos reais e hashes finais
iguais aos iniciais**. Não se identificou teste culpado nesta reprodução.
Não foi feito um suposto isolamento corretivo sem reproduzir a causa.
A janela real limpa a sessão anterior em `src/ui/main_window.py:407`, a partir
do construtor em `:214`; os testes inspecionados usam objetos simulados ou
`__new__`. O teste da fila em `tests/test_resource_budgets.py:195` passou nas
suítes; seus limites de tempo e contrato não foram afrouxados.

clean-text 0.7.1 e emoji 2.15.0 foram medidos em processos novos, com timeout
de 15 s e pressão de RAM controlada. Memória total: 16.847.937.536 bytes
(15,7 GiB). Foram alocados aproximadamente 2,69 GiB para alcançar 86–87% de
ocupação, mantendo aproximadamente 2 GB livres; a alocação foi liberada ao
encerrar a medição. Tempos incluem a inicialização do subprocesso:

| Caso no venv 3.13 | Normal, ~69% RAM | Pressão, 86–87% RAM |
| --- | ---: | ---: |
| Importar emoji | 0,349 s | 0,339 s |
| Importar cleantext | 0,653 s | 0,622 s |
| Chamar cleantext.clean | 0,644 s | 0,542 s |
| Chamar o cleaner do produto | 0,830 s | 0,608 s |

No Python global 3.14, importar emoji levou 0,346/0,253 s e chamar cleantext
0,616/0,532 s, respectivamente em condição normal e com 87% de RAM ocupada.
Nenhum timeout ocorreu. O incremento do pico de memória após importar emoji
foi cerca de 5 MB: venv 24,91 → 29,81 MB; global 26,14 → 31,31 MB. Após
cleantext/clean, os picos foram 36,30 e 39,31 MB.

Essas medições **não reproduziram o travamento de 180 s nem confirmaram
alocação excessiva por emoji**. Também não invalidam a reprodução anterior do
usuário, pois estado do sistema e disputa de memória variam. O cleaner
permaneceu inalterado. Se reaparecer, capturar stack e usar processo com
timeout mais o fallback regex existente é a proposta; uma thread não oferece
cancelamento confiável de uma chamada presa.

## Corpus, desempenho e dicionários

O corpus bruto apontado pelo histórico, `skill/corpus/corpus_entrevistas.csv`,
não existe. Foi usado o arquivo preparado real disponível,
`skill/corpus/outputs/prepared_corpus.txt`: 8 entrevistas, 225.984 caracteres,
SHA-256 `be50585e94f7ec55daa22e288a27e56c7d85ee79307a61d6b28ef859bfbb57a2`.
Uma cópia corrigida recebeu 416 substituições: 411 alfabéticas e 5 numéricas,
em 37 tipos (34 alfabéticos e 3 numéricos). SHA-256 da cópia:
`a8e01ffbddee3ff56046ff617d3c0ad9350aa5cd77f692a2d8691ee07099b65e`.
Nenhum corpus pessoal ou saída de análise foi adicionado ao Git.

`repair_fused_n_prefix` foi medido sobre repetições desse texto:

| Tamanho | Tempo | Vazão |
| --- | ---: | ---: |
| 1.000.000 caracteres | 0,164 s | 6,11 milhões de caracteres/s |
| 10.000.000 caracteres | 1,241 s | 8,06 milhões de caracteres/s |

É uma medição do reparo, não de todo o pipeline de importação.

O backup `%TEMP%\opencode\lexique_pt_bundled_backup.txt` corresponde ao
dicionário de `60cda6a^` após normalizar terminadores de linha: 142.615 entradas,
SHA-256 normalizado `2203e0440d67e0d4c225f0ad79bdb0f2028e2fea087e835d7a513168c5a2295d`.
O oficial tem SHA-256 normalizado
`3819f90f12cac0e1685bd29175c0faee57cac9878bc961609b9f659ff32b6923`.
A comparação de categorias no dicionário inteiro confirmou **478 formas que
passam a ativas e 30 a suplementares**. No lookup do texto preparado
(5.563 tipos/26.102 tokens), o recorte foi 54 tipos/301 ocorrências que passam
a ativos e 6 tipos/44 ocorrências a suplementares. São recortes diferentes;
esses números não devem ser confundidos com linhas dos CSVs da CHD.

A CHD nativa pareada usou exatamente a mesma cópia corrigida e parâmetros:
`ucesize=40`, `expressions=0`, modo strict, `nb_classes=5`, `nbcl_p1=10`,
`min_freq=4`, `max_actives=20000`, backend nativo, fallback portado desativado,
timeout 600 s. Os dois corpora produziram 8 UCIs, 649 UCEs, 26.639 tokens,
5.641 formas e 6 classes. Tempos: 29,09 s com o antigo e 28,20 s com o oficial.

| Artefato/medida | Delta antigo → oficial |
| --- | --- |
| `formes.csv` | 1.083 linhas nos dois; 1 categoria gramatical mudou; frequências idênticas. |
| `chistable.csv` | 1.051 → 1.047 linhas: 3 adicionadas e 7 removidas. |
| Chi2 dos termos comuns | Delta máximo 0 após alinhar rótulos das classes. |
| Classes dos segmentos | 649/649 iguais após alinhar rótulos; ARI=1,0; zero mudanças de atribuição. |

No corpus com o oficial, LDA concluiu em 8,17 s e similitude com renderer R
em 9,13 s. Parâmetros e script estão nas evidências privadas. O histórico
antigo contém 307 UCEs, `formes.csv` com 501 linhas e `chistable.csv` com
495 linhas. Essa segmentação difere da atual; faltam origem e preparação
equivalentes para atribuir diferenças históricas ao reparo/dicionário.
**Foi reprocessado o corpus preparado, não o corpus bruto ausente.**

## Pendências e decisões

- Paridade histórica: falta o TXT original de Ricardo Poppi para
  `LABIIA_CHD_PARITY_CORPUS`. As fixtures canônicas foram validadas, mas isso
  não executa a paridade. O caminho foi solicitado ao usuário.
- Reprocessamento desde a importação: falta o CSV bruto das entrevistas e a
  configuração correspondente aos artefatos antigos; caminhos solicitados.
- Tk: comportamento variável na suíte, embora os dois testes passem isolados.
  Nenhuma causa definitiva foi declarada.
- Novo limite observado: AFC nativa strict com duas classes pode pedir um
  eixo inexistente em `src/core/r_script_generator.py:1052`, chamada
  `PlotAfc2dCoul`, reportada por `src/analysis/chd_reinert.py:1576`. Reproduzido
  em fixture pequena; não se inventou uma segunda dimensão nem se alterou
  o clone Rgraph.R. CHD real de seis classes e self-test AFC passaram.
- Perguntado: manter `pessoas` como stopword? Mantido o estado existente,
  aguardando decisão.
- Perguntado: se surgir falso positivo português, exigir referência do corpus
  ou aumentar `FUSED_N_MIN_REMAINDER`? Nenhuma política adicional foi adotada.
- Perguntado: sincronizar skills manualmente por release ou automatizar a
  geração do vendor? Não houve sincronização global nesta revisão.

O contexto dizia existir `scripts/sync_skill_to_codex.py` no repositório.
A busca confirmou que **a fonte não está na árvore atual**; resta somente
cache compilado sob o skill local. A fonte existe nas duas skills globais,
em `.agents` e `.config/opencode`, fora do Git. Esse script global precisa
impedir remoção do próprio diretório fonte quando destino e `SKILL_ROOT`
coincidem, antes de reutilizá-lo. As novas correções ainda precisam ser
sincronizadas conforme a decisão do usuário; os arquivos globais foram apenas
inspecionados.

## Evidências e encerramento

Evidências locais permanecem em `tmp_review_normalizacao/`, ignorada pelo Git:
`initial_self_test.json`, `final_self_test.json`, `audited_pytest.log`,
`final_pytest.log`, `runtime_audit.json`, `runtime_audit.py`, medições de
cleantext/RSS/dicionários, `chd_comparison.json`, `compare_corpus.py` e saídas
pareadas em `old/` e `official/`. Logs adicionais estão em
`tmp_review_initial_pytest.log` e `tmp_review_final_selftest.log`.

`git lfs install` e `git lfs pull` concluíram; `git lfs ls-files` listou
494 entradas. A busca obrigatória de legado encontrou apenas documentação
histórica/AGENTS e teste negativo controlado, sem referência ativa em código,
spec, README ou ajuda pública. `git diff --check` foi executado.

Após as verificações, `history/analysis_history.json` e `config.json` foram
restaurados conforme solicitado. Os commits são locais na `main`; a checagem
final deve confirmar `HEAD == main`, `VERSION=1.20.1`, status limpo e
`C:\Users\cardo\Desktop\labiia_lex\main.py`. O hash do commit de documentação
e a confirmação final são entregues no chat e na evidência local de encerramento.
