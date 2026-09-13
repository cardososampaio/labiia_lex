# Handoff — LabiiaLex 1.20.1

- **Produto:** 1.20.1
- **Pasta canônica:** `C:\Users\cardo\Desktop\labiia_lex`
- **Entrada visível:** `C:\Users\cardo\Desktop\labiia_lex\main.py`
- **Branch final:** `main`
- **Base 1.20.0:** `73613d355dfc159b01300c4ca9dd0aeadd0c2ee1`
- **Checkpoint 1.20.0:** `b9b28557f0ff9ea1eeda4682bc0bc5288b6254ce`

## Escopo

Fechar os quatro defeitos P0 adjudicados (AFC esparsa, finalização anômala do R, `check_packages`,
`STATE.json` da 1.20.0) e aplicar somente as melhorias P1 com medição própria e teste de igualdade.
Sem push, sem release, sem alteração científica.

## Como retomar

```powershell
cd C:\Users\cardo\Desktop\labiia_lex
git branch --show-current          # main
git log --oneline -10              # procurar os commits labiialex 1.20.1
Get-Content VERSION                # 1.20.1
$env:PYTHONPATH=(Get-Location).Path
venv\Scripts\python.exe -m pytest -q tests
venv\Scripts\python.exe main.py --self-test
```

## Estado

Preenchido ao final da Fase 10 com os fatos obtidos (commits, testes, gates, pendências).
