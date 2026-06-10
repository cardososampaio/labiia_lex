# PLANEJAMENTO FABLE — Restaurar a AFC de Perfis densa (CHD) no LabiiaLex

> **Autor:** Claude (Fable 5), 2026-06-10.
> **Público-alvo:** agente de IA executor (Opus/Codex) ou desenvolvedor humano.
> **Leia este documento INTEIRO antes de editar qualquer arquivo.**

---

## 0. Objetivo

Fazer a versão de desenvolvimento (`C:\Users\cardo\Desktop\labiia_lex`) voltar a produzir, na análise CHD, o gráfico **"AFC de Perfis" denso** — idêntico (ou quase) ao `AFC2DL.png` da versão instalada — mantendo a paleta de cores atual.

**Imagem-alvo (referência canônica):**
`C:\Users\cardo\AppData\Local\LabiiaLex\history\artifacts\84795c38db284a479153064953d0399e\chd\AFC2DL.png`
(380 KB, ~460 formas ativas plotadas, coloridas por classe, eixos "fator 1 - 32.74 %%" / "fator 2 - 26.27 %%")

**Saída defeituosa atual (o que NÃO queremos):**
`C:\Users\cardo\Desktop\labiia_lex\history\artifacts\2d3c61cb46b641a187cbd6e1b6423248\chd_profiles_afc.png`
(~35 termos, eixos "fator 1 - 36.03 %" / "fator 2 - 31.1 %") — e o `chd/AFC2DL.png` desse mesmo artefato está **100% em branco**.

---

## 1. Glossário obrigatório (não confundir!)

| Termo | O que é | Onde vive |
|---|---|---|
| **AFC de perfis (alvo)** | CA sobre a matriz formas ativas × classes (`Contout.csv`), rodada APÓS o CHD, plotada pelo `PlotAfc2dCoul` do `Rgraph.R` → `AFC2DL.png` (termos ativos), `AFC2DSL.png` (suplementares), `AFC2DCL.png` (classes) | Script gerado `chd_reinert_profiles.R` (template em `src/core/r_script_generator.py`, método que gera "chd_reinert_profiles") |
| **AFC interna do CHD** | CA 1D usada DENTRO do algoritmo Reinert para ordenar/dividir clusters | `Rscripts/CHD.R` (R nativo) e `src/analysis/reinert/correspondence.py` (engine Python) |
| **AFC "legível" truncada** | CA via pacote `ca` sobre `chd_profile_matrix.csv` (só ~200 top-termos de perfil) → `chd_profiles_afc.png` esparso | `src/analysis/chd_reinert.py:2425-2491` |
| **AFC textual direta sobre UCIs** | Funcionalidade REMOVIDA por decisão metodológica. **NÃO reintroduzir.** | — |

**Regras invioláveis:**
- NÃO editar `C:\Users\cardo\Desktop\lexianalyst` (legado, somente leitura).
- NÃO editar `C:\Users\cardo\AppData\Local\Programs\LabiiaLex` nem `C:\Users\cardo\AppData\Local\LabiiaLex` (instalação de referência — é o benchmark!).
- Trabalhar SOMENTE em `C:\Users\cardo\Desktop\labiia_lex`.
- Antes de apagar qualquer coisa, confirmar com `rg` que não há referência ativa (regra do AGENTS.md).
- Há ~22 arquivos com modificações NÃO COMMITADAS no repo (trabalho em andamento de outra sessão). **Não descartar nada com `git checkout --`/`git reset --hard`.**

---

## 2. Diagnóstico (evidência verificada, com file:line)

### 2.1 Como a versão instalada (ideal) produz o gráfico denso

Pipeline reconstruído a partir dos scripts R gerados, salvos no próprio artefato
(`...\84795c38...\chd\chd_script.R` e `chd_reinert_profiles.R`):

```text
Corpus (280 UCEs)
→ TableUc1.csv (matriz esparsa UCE×termo, formato MatrixMarket)
→ chd_script.R "CHD_Native": CHD(data1, x=nbt=9, svd irlba)   [Rscripts/CHD.R — Reinert verdadeiro]
   → find.terminales / make.classes / Rchdtxt                  [Rscripts/chdtxt.R]
   → n1.csv (classe final por UCE: {0:70, 1:43, 2:43, 3:35, 4:45, 5:44} = 5 classes + 0)
   → clusters.csv, uce.csv, Rdendro.RData, dendrogramme.png
→ Python constrói Contout.csv (463 formas ativas × 5 classes),
  ContSupOut.csv, ContEtOut.csv a partir das atribuições       [chd_reinert.py:1848-1853]
→ chd_reinert_profiles.R: new.build.prof(Contout, n1, clnb=5)  [Rscripts/chdfunct.R]
   → chistable.csv (qui² assinado por termo×classe — TODOS finitos)
   → afctable = rbind(ativas, sup, etoiles)
   → afc <- ca(afctable, suprow=..., nd=clnb-1)                [pacote R "ca"]
   → afc_facteur.csv / afc_row.csv / afc_col.csv / eigenvalues.csv
   → PlotAfc2dCoul(afc, chistabletot, "AFC2DL.png", deb=1, fin=nº ativas,
                   width=2500, height=2500)                     [Rscripts/Rgraph.R]
     (cor = classe de maior qui²; tamanho = magnitude; anti-sobreposição "stopoverlap";
      excedentes vão para AFC2DL.png_notplotted.csv)
→ AFC2DL.png DENSO ✔
```

Valores de referência da execução ideal (mesmo corpus da execução quebrada):
- 280 UCEs; 5 classes finais {1:43, 2:43, 3:35, 4:45, 5:44}, 70 UCEs não classificadas;
- Contout: 463 formas ativas; chistable: 0 valores não-finitos;
- autovalores: 0.1954, 0.1568, 0.1382, 0.1066 → variâncias 32.74 / 26.27 / 23.15 / 17.85 %.

### 2.2 Cadeia causal da falha na versão dev (5 elos)

**Elo 1 — Gatilho: `nbcl_p1` errado.**
Histórico das duas execuções (mesmo corpus, ~3 min de diferença em 2026-06-10):
- instalada: `nb_classes: 10, nbcl_p1: 10` → `nbt = 9` divisões → poda terminal → **5 classes** ✔
- dev: `nb_classes: 5, min_classes: 5, nbcl_p1: 5` → `nbt = 4` divisões → poda → **3 classes** ✘

Origem: `_normalize_class_targets()` em `src/analysis/chd_reinert.py:530-556` (código novo, não commitado)
faz `nbcl_p1 = target` (o pedido do usuário vira o nº de classes da FASE 1) e `min_classes = max(min_classes, target)`.
Isso quebra a convenção IRaMuTeQ: a fase 1 pede ~10 classes (nbt=9) e o corte terminal entrega menos.
Com nbt=4 o CHD nativo só consegue 3 classes finais.

**Elo 2 — Gate rígido + fallback indevido.**
`run()` em `chd_reinert.py:269-277`: 3 < `min_classes_required`(5) → `CHDAnalysisError("classes insuficientes")`.
O matcher `_should_retry_legacy_from_strict()` (`chd_reinert.py:192-219`) contém o fragmento
`"classes insuficientes"` → dispara fallback strict→legacy (`chd_reinert.py:304-324`) →
`_build_legacy_retry_config` põe `use_native_chd=False` → `_run_single_pipeline` gera o
**template GENÉRICO de CHD**: `dist + hclust(ward.D2) + cutree(k=5)` (template em
`src/core/r_script_generator.py:~500-540`). Isso **não é Reinert** — é um pseudo-CHD que
"garante" 5 classes (no caso: {20, 64, 144, 33, 19} — degeneradas, uma classe com 51% das UCEs).
Evidência: `chd_script.R` do artefato dev tem header `# Analysis: CHD` com hclust/cutree,
enquanto o instalado tem `# Analysis: CHD_Native`.

**Elo 3 — Mistura de classificações (corrupção de dados).**
`_run_reinert_post_processing()` (`chd_reinert.py:1797-1918`):
- `clnb` e `Contout.csv` são derivados da classificação CORRENTE (hclust, 5 classes);
- mas o `n1.csv` é REAPROVEITADO se já existir no diretório (linha 1818-1820:
  `if not n1_path.exists(): self._write_n1_from_class_map(...)`).
  No diretório havia o `n1.csv` **órfão da tentativa nativa** (3 classes: {0:56, 1:87, 2:63, 3:74}).
Resultado: `new.build.prof(Contout 5 colunas, n1 com 3 classes, clnb=5)` → classes 4 e 5 com
0 UCEs → esperado=0 → **qui² = Inf** (501 ocorrências de `Inf` no `chistable.csv` dev; 0 no instalado).

**Elo 4 — Falha silenciosa no plot.**
No template `chd_reinert_profiles` (`r_script_generator.py:909-962`), cada `PlotAfc2dCoul` está
dentro de `tryCatch(..., error = function(e) cat("AFC2DL skipped:", ...))`. Com `Inf` no
`chistabletot`, o desenho dos TERMOS aborta após abrir o device → PNG 2500×2500 **em branco**
(AFC2DL.png e AFC2DSL.png do dev têm exatamente 23.385 bytes — branco puro; AFC2DCL.png, que
plota só as 5 classes, funcionou). Nenhum erro chega ao usuário.

**Elo 5 — UI exibe o substituto pobre.**
Em `chd_reinert.py:1498-1556` o `profile_afc_path` prioriza `AFC2DL.png`, e `_is_valid_graph_file`
não detecta PNG em branco (o arquivo é um PNG válido). O fluxo legado também gera a
**AFC truncada** (`chd_profile_matrix.csv` com ~203 top-termos → `ca` → `chd_profiles_afc.png`,
código em `chd_reinert.py:2425-2491`), que acaba sendo a imagem vista pelo usuário.
Os perfis exibidos (listas por classe) também saem degenerados — consequência da classificação
hclust desbalanceada, não de bug de renderização.

### 2.3 Por que a versão instalada não sofre disso
O instalador congelou o código ANTES das mudanças não commitadas: lá não existe
`_normalize_class_targets` forçando `nbcl_p1=5`, o default de fase 1 é 10, e o fluxo nativo
completa com 5 classes — nenhum fallback é acionado.

---

## 3. Estratégia de correção — visão geral

Quatro correções independentes e complementares (defesa em profundidade), na ordem:

| Fix | O quê | Resolve |
|---|---|---|
| **A** | Restaurar convenção de fase 1: `nbcl_p1` default 10, desacoplado do nº de classes desejado; suavizar o gate `min_classes` | Elo 1 e 2 (gatilho) |
| **B** | Coerência de artefatos: regenerar SEMPRE `n1.csv` da classificação corrente + validar consistência n1×Contout×clnb + limpar artefatos órfãos entre tentativas | Elo 3 |
| **C** | Robustez R: sanitizar não-finitos no `chistabletot` antes do plot; detectar "skipped"/PNG em branco no Python e falhar audivelmente | Elo 4 e 5 |
| **D** | Política de fallback: hclust/cutree NUNCA mais se apresentar como CHD; fallback verdadeiro = engine Reinert portado (Python), roteado pelo MESMO pós-processamento R | Elo 2 (estrutural) |

Com A, o cenário do bug não ocorre mais; com B+C, se ocorrer qualquer variação, o erro será
visível em vez de produzir gráfico em branco; com D, o produto nunca mais entrega pseudo-CHD.

---

## 4. Fases de execução (passo a passo)

### Fase 0 — Preparação e salvaguardas

0.1. Criar branch a partir do estado atual SEM perder o trabalho não commitado:
```powershell
cd C:\Users\cardo\Desktop\labiia_lex
git checkout -b fix/chd-afc-perfis
git add -A
git commit -m "WIP: snapshot pre-correcao AFC perfis (trabalho em andamento herdado)"
```
(Commitar o WIP é proposital: cria ponto de restauração auditável.)

0.2. Copiar a referência numérica para o repo (NÃO os PNGs gigantes; só CSVs pequenos):
```powershell
mkdir tests\data\reference_chd_afc
copy "C:\Users\cardo\AppData\Local\LabiiaLex\history\artifacts\84795c38db284a479153064953d0399e\chd\eigenvalues.csv" tests\data\reference_chd_afc\
copy "C:\Users\cardo\AppData\Local\LabiiaLex\history\artifacts\84795c38db284a479153064953d0399e\chd\afc_facteur.csv" tests\data\reference_chd_afc\
copy "C:\Users\cardo\AppData\Local\LabiiaLex\history\artifacts\84795c38db284a479153064953d0399e\chd\n1.csv" tests\data\reference_chd_afc\
```
Anotar num README.md dessa pasta: corpus de origem, data, parâmetros (seção 2.1 deste plano).

0.3. Identificar o corpus usado nas duas execuções: abrir
`C:\Users\cardo\Desktop\labiia_lex\history\analysis_history.json`, entrada `analysis_type: "chd"`
de 2026-06-10T12:01 — campos `result_path`/`metadata` apontam o corpus. Esse corpus será usado
em TODOS os testes de verificação. Se o caminho não existir mais, pedir ao usuário.

### Fase 1 — Fix A: convenção de fase 1 (`nbcl_p1`)

Arquivo: `src/analysis/chd_reinert.py`, método `_normalize_class_targets` (linhas ~530-556).

1.1. Mudar a regra de `nbcl_p1`:
```python
# ANTES (bug):
if "nbcl_p1" not in merged or merged.get("nbcl_p1") in (None, ""):
    merged["nbcl_p1"] = target
# DEPOIS (convenção IRaMuTeQ: fase 1 explora mais classes do que o alvo final):
if "nbcl_p1" not in merged or merged.get("nbcl_p1") in (None, ""):
    merged["nbcl_p1"] = max(10, 2 * target)
```
Racional: IRaMuTeQ usa 10 como default de fase 1; com alvo final ≥6 o dobro garante folga.

1.2. Suavizar o gate `min_classes` para o caminho nativo: em `run()` (linha ~249),
`min_classes_required` deve vir de `min_classes` MAS com default que não derrube execuções
legítimas. Recomendação: default 2 quando o usuário não fixar explicitamente um mínimo, e
logar warning (não exception) quando `2 <= n_classes < target`. Manter exception apenas para
`n_classes < 2`. ATENÇÃO: revisar os pontos onde `min_classes_required` é usado
(linhas 269, 314, 337, 366) e aplicar a mesma política nos quatro.

1.3. Conferir se o diálogo da UI (`src/ui/dialogs/analysis_dialog.py`) expõe "número de classes":
o valor do usuário deve ser tratado como ALVO/teto, não como nbcl_p1. Verificar também
`src/ui/main_window.py:7474-7483` (montagem de request_params) e `src/core/iramuteq_defaults.py`.

1.4. Teste (novo, `tests/test_chd_class_targets.py`):
- `_normalize_class_targets({"nb_classes": 5})` → `nbcl_p1 == 10`;
- `_normalize_class_targets({"nb_classes": 8})` → `nbcl_p1 == 16`;
- `nbcl_p1` explícito do chamador é respeitado (não sobrescrever).

### Fase 2 — Fix B: coerência n1/Contout/clnb

Arquivo: `src/analysis/chd_reinert.py`, `_run_reinert_post_processing` (linhas ~1797-1918)
e `_write_n1_from_class_map` (linhas ~1920-1937).

2.1. **Regenerar sempre** o `n1.csv` a partir do mapa de classes corrente quando o chamador
fornece `ucecl`/`class_sizes` de um pipeline que NÃO seja o nativo R (que é quem escreve o
n1.csv correto). Implementação segura:
- Adicionar parâmetro `trust_existing_n1: bool` a `_run_reinert_post_processing`;
- caminho nativo (que acabou de rodar o R e gerou n1.csv) chama com `True`;
- qualquer outro caminho (ported engine, retry, legacy) chama com `False` → apagar
  `n1.csv` pré-existente e gravar via `_write_n1_from_class_map`.

2.2. **Validação dura de consistência** antes de gerar o script R (falhar com
`CHDAnalysisError` claro, nunca prosseguir):
```python
n1_classes = ler última coluna do n1.csv (sep=';')
distintas_pos = {c for c in n1_classes if c > 0}
if distintas_pos != set(range(1, clnb + 1)):
    raise CHDAnalysisError(
        what="Artefatos CHD inconsistentes para o pós-processamento.",
        why=f"n1.csv contém classes {sorted(distintas_pos)} mas clnb={clnb}.",
        how="Os artefatos de classificação foram regenerados de execuções diferentes. Reexecute a CHD.")
```
Além disso: nº de linhas de `n1.csv` deve == nº de UCEs em `ucecl`.

2.3. **Limpeza de artefatos órfãos**: no início de cada tentativa de pipeline (nativo, retry,
ported), remover do `output_dir` os artefatos da família IRaMuTeQ que serão regenerados:
`n1.csv, n1-1.csv, uce.csv, clusters.csv, Contout.csv, ContSupOut.csv, ContEtOut.csv,
chistable.csv, ptable.csv, Profiles.csv, Antiprofile.csv, AFC2D*.png, AFC2D*notplotted.csv,
afc_*.csv, row_coords.csv, col_coords.csv, eigenvalues.csv, RData.RData`.
Criar helper `_clear_stale_iramuteq_artifacts(self)` e chamar em `_run_single_pipeline` (início)
e antes de `_run_reinert_post_processing` em caminhos não nativos.

2.4. Testes (novo, `tests/test_chd_postprocessing_coherence.py`):
- n1 com 3 classes + clnb=5 → levanta `CHDAnalysisError` (mensagem contém "inconsistentes");
- n1 órfão no diretório + `trust_existing_n1=False` → arquivo é sobrescrito pelo mapa corrente;
- `_clear_stale_iramuteq_artifacts` remove os arquivos listados e não toca em outros.

### Fase 3 — Fix C: robustez do plot R + detecção de branco

3.1. No template `chd_reinert_profiles` em `src/core/r_script_generator.py` (próximo à linha
~880, antes do bloco `PlotAfc2dCoul`), sanitizar o `chistabletot`:
```r
# Sanitiza qui-quadrado: classes sem UCEs geram Inf/NaN que abortam o plot
chistabletot[!is.finite(as.matrix(chistabletot))] <- 0
```
E ainda assim manter os `tryCatch` — mas acrescentar gravação de marcador:
```r
error = function(e) { cat("AFC2DL skipped:", e$message, "\n"); writeLines(e$message, "afc2dl_error.txt"); NULL }
```
(mesmo padrão para AFC2DSL/AFC2DEL/AFC2DCL com seus respectivos `afc2dXl_error.txt`).

3.2. No Python, após `self._execute_script(script_path)` em `_run_reinert_post_processing`
(linha ~1891): se existir `afc2dl_error.txt` OU o stdout do R contiver "AFC2DL skipped",
levantar `CHDAnalysisError` com a mensagem do R (what/why/how preenchidos). Não engolir.

3.3. Endurecer `_is_valid_graph_file` (em `chd_reinert.py`; localizar com
`rg -n "_is_valid_graph_file" src/`): além de existência/tamanho, detectar imagem em branco:
```python
from PIL import Image
with Image.open(path) as img:
    extrema = img.convert("L").getextrema()
return extrema[0] != extrema[1]  # constante == branco/preto puro == inválida
```
(Pillow já é dependência: `pillow>=10` em requirements.txt.)

3.4. Testes (novo, `tests/test_chd_afc_blank_guard.py`):
- PNG branco gerado em runtime com PIL → `_is_valid_graph_file` retorna False;
- PNG com conteúdo (desenhar 2 pixels) → True;
- presença de `afc2dl_error.txt` → `_run_reinert_post_processing` levanta erro (mock do executor R).
- Teste R-level (se houver R no ambiente de teste; usar marcador pytest existente para testes
  que exigem R — ver como `tests/test_similitude_r_probe.py` faz): Contout sintético com uma
  coluna zerada → script termina sem "skipped" e AFC2DL.png não-branco.

### Fase 4 — Fix D: política de fallback (decisão metodológica)

4.1. Remover o template genérico hclust do CAMINHO CHD (ele pode continuar existindo para a
análise de matriz, se usado lá — verificar com `rg -n "hclust" src/` quem mais o usa;
`matrix_dialog.py`/`matrix_adapter.py` usam ward.D2 legitimamente para outra análise).
No `chd_reinert.py`, o `_build_legacy_retry_config` NÃO deve mais levar a
`_run_single_pipeline` com `use_native_chd=False` (que gera o hclust). Nova ordem de fallback:
```text
1) CHD nativo R (Reinert IRaMuTeQ)            — caminho primário
2) Engine Reinert portado (Python)            — fallback verdadeiro (é Reinert!)
3) CHDAnalysisError clara                     — sem terceiro fallback
```

4.2. Quando o fallback 2 rodar: alimentar `_run_reinert_post_processing` com as atribuições do
engine portado (`ucecl` + `class_sizes` derivados de `class_assignments` do
`ReinertAnalysisResult`) e `trust_existing_n1=False`. Assim o **mesmo `PlotAfc2dCoul`** gera o
AFC2DL denso também no caminho Python — visual idêntico ao alvo. O conversor já existe
parcialmente em `_run_legacy_reinert_pipeline`/`_convert_reinert_result` (código não commitado);
a mudança é rotear o resultado pelo pós-processamento IRaMuTeQ em vez da AFC truncada.

4.3. A AFC truncada (`chd_profile_matrix.csv` → `chd_profiles_afc.png`,
`chd_reinert.py:2425-2491`) fica APENAS como alternativa "legível" ativada por
`prefer_readable_afc_profiles=True` (default já é False em DEFAULT_PARAMS). Garantir que ela
nunca substitua o AFC2DL válido (a lógica de prioridade em `chd_reinert.py:1498-1556` já
caminha nessa direção; com o detector de branco da Fase 3 ela fica correta).

4.4. Mensageria: quando o fallback 2 for usado, registrar no manifest/HTML do relatório
"Classificação: engine Reinert portado (fallback)" — transparência metodológica.

4.5. Testes: ajustar `tests/test_analysis.py` e `tests/test_chd_visualization_regression.py`
(ambos já têm mudanças WIP não commitadas — LER antes de mexer) para refletir a nova ordem de
fallback; remover/ajustar asserts que esperem o hclust como CHD.

### Fase 5 — Prioridade do AFC2DL na UI e no relatório

5.1. Verificar `src/ui/main_window.py:6492, 8168, 9606` e
`src/ui/widgets/results_viewer.py`: a imagem "AFC de Perfis" exibida deve ser
`profile_afc_path` (que com as fases 3-4 sempre será um AFC2DL válido ou erro claro).

5.2. Verificar o gerador do relatório HTML (`rg -n "chd_report" src/`) — o relatório deve
embutir AFC2DL.png como AFC de perfis principal.

5.3. **Cores:** nada a alterar. A paleta nasce em `PlotAfc2dCoul`/`rainbow + del.yellow` no
`Rscripts/Rgraph.R`, idêntico byte a byte entre dev e instalado (verificado por diff).
As cores do alvo serão reproduzidas automaticamente. Apenas confirmar visualmente no final.

### Fase 6 — Verificação end-to-end

6.1. Rodar a suíte: `py -3 -m pytest -q tests` (a partir da raiz, com
`$env:PYTHONPATH=(Get-Location).Path`). Todos os testes novos e antigos verdes.

6.2. Self-test: `py -3 main.py --self-test --json-out tmp_self_test_fix_afc.json` → `ok: true`.

6.3. **Teste de paridade com a referência** (novo,
`tests/test_chd_afc_parity_reference.py`, marcado para rodar só quando R disponível):
rodar a CHD completa no corpus identificado na Fase 0.3 com params
`{nb_classes: 5 (alvo), classif_mode: 1, min_freq: 2, max_actives: 20000, svd irlba, strict}`
e validar:
- `n_classes == 5` e distribuição de classes ≈ {43, 43, 35, 45, 44} (tolerância: ±3 por classe
  ou ARI ≥ 0.95 vs `tests/data/reference_chd_afc/n1.csv`);
- `chistable.csv` sem nenhum valor não-finito;
- `AFC2DL.png` existe, `_is_valid_graph_file` True, tamanho > 150 KB;
- variâncias dos 2 primeiros fatores ≈ 32.74 / 26.27 (tolerância ±1.5 ponto percentual);
- `profile_afc_path` do `CHDResult` termina em `AFC2DL.png`.

6.4. Verificação visual manual: abrir o novo `AFC2DL.png` lado a lado com a imagem-alvo.
Critério: mesma estrutura de quadrantes, densidade comparável (~400+ termos), cores por classe.

6.5. Commits temáticos ao final (um por fase, mensagens claras). NÃO fazer push sem o usuário pedir.

---

## 5. Critérios de aceitação globais

1. Execução CHD pela GUI no corpus de referência produz AFC de perfis densa ≈ imagem-alvo.
2. Nenhum PNG em branco pode ser apresentado como resultado (guarda automática).
3. Pseudo-CHD hclust não existe mais no fluxo CHD.
4. Toda falha de plot/classificação chega ao usuário como erro claro (what/why/how).
5. `pytest` completo verde + self-test ok.
6. Sem regressão nos demais módulos (similitude, LDA, wordcloud — cobertos pela suíte).

## 6. Armadilhas conhecidas

- **R obrigatório**: o pipeline alvo depende de Rscript + pacotes `ca`, `wordcloud`, `irlba`,
  `Matrix`, `ape`. O resolver está em `src/core/r_runtime.py`; lib de usuário em
  `%LOCALAPPDATA%\LabiiaLex\R\library\4.6`. Não instalar pacotes globalmente.
- **Warnings CRLF do git** no Windows: inofensivos, ignorar.
- **`history/` do projeto dev** contém o artefato da execução QUEBRADA (2d3c61cb...). Não usar
  como referência; a referência é a do AppData (84795c38...).
- **Arquivos `tmp_self_test_*.json`** na raiz são saídas efêmeras de self-test; ignorar.
- **Testes WIP**: `tests/test_analysis.py`, `tests/test_chd_visualization_regression.py` etc.
  têm mudanças não commitadas relacionadas ao trabalho em andamento — ler o diff
  (`git diff tests/`) antes de editar para não desfazer intenções recentes.
- O parâmetro `taillecar=0.9` (PARCEX) controla o tamanho base das fontes do plot — não mexer.
- `width/height = 2500` no AFC é o padrão IRaMuTeQ usado na imagem-alvo — não reduzir.

## 7. O que explicitamente NÃO fazer

- Não reintroduzir AFC textual direta sobre UCIs.
- Não "consertar" o gráfico esparso `chd_profiles_afc.png` aumentando o nº de termos dele —
  o caminho correto é o AFC2DL do pipeline IRaMuTeQ; o esparso é alternativa opcional.
- Não substituir o `PlotAfc2dCoul` por matplotlib nesta tarefa (mudaria o visual-alvo).
- Não alterar `Rscripts/Rgraph.R`, `CHD.R`, `chdtxt.R`, `chdfunct.R`, `anacor.R` (são o clone
  IRaMuTeQ validado; idênticos à instalação que produz o resultado ideal).
- Não tocar nos diretórios legados/instalados (seção 1).
