# F8 — Gates finais: resultado

Data: 2026-09-13. Branch: `main`.

## Suíte completa

```powershell
$env:PYTHONPATH = (Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests -p no:cacheprovider
```

`1075 passed, 3 skipped, 1 warning in 151.76s (0:02:31)`

- Baseline da 1.20.0: `3 failed, 1048 passed, 3 skipped` — as 3 falhas eram o defeito P0-A.
- 27 testes novos (16 de política R/check_packages, 3 de paginação DTM, 3 de importer,
  2 de AFC esparsa, 3 de versão/instalador ajustados). Nenhuma cobertura removida.

## Compilação

`venv\Scripts\python.exe -m py_compile main.py src\ui\main_window.py` e todos os módulos
tocados → sem erro.

## Self-test

```powershell
venv\Scripts\python.exe main.py --self-test --json-out C:\Users\cardo\AppData\Local\Temp\labiialex-1.20.1-selftest.json
```

`exit_code=0`, `ok=true`, `r_ok=true`, `r_missing_core=[]`, `afc_ok=true`,
`wordcloud_ok=true`, Gephi smoke ok, rede textual ok (11 nós, 27 arestas).

## Paridade científica exata (antes × depois)

Comparação `labiialex-final-selftest.json` (1.20.0) × `labiialex-1.20.1-selftest.json`:

| Métrica | Antes | Depois | Resultado |
|---|---|---|---|
| `exit_code` / `ok` / `r_ok` | 0 / true / true | 0 / true / true | igual |
| `r_missing_core` | `[]` | `[]` | igual |
| AFC linhas × colunas | `[184, 3]` × `[4, 3]` | `[184, 3]` × `[4, 3]` | igual |
| Rede textual | 11 nós, 27 arestas | 11 nós, 27 arestas | igual |
| Hashes das 7 nuvens | — | — | **idênticos** |
| Razões de canto das nuvens | — | — | **idênticas** |

## Higiene

- `git diff --check` → limpo;
- busca de legado em `src`/`tests`/`Rscripts` → nenhuma referência ativa;
- `git lfs ls-files` → JRE 17 e `gephi-runner.jar` presentes no LFS.

## Gates pendentes

- VM limpa e corpus de aceitação do usuário: **não consegui verificar** (não disponíveis nesta sessão).
- Build do instalador Inno/PyInstaller: **não consegui verificar** (não executado; fora do escopo).
- Auditoria instalada da 1.20.1: **não consegui verificar** (depende do build).

## Pendências registradas (não bloqueiam a 1.20.1)

- Renomear o status de E008/E092/E094/E095/E096 no `STATE.json` da 1.20.0 para um rótulo
  semanticamente correto (ex.: `integrada_nao_verificada`) é decisão de governança do usuário;
  não foi feita.
- `save_corpus` incremental não implementado (risco transacional).
- PRAGMAs SQLite não adotados (sem ganho medido; WAL quebra o save do projeto).
