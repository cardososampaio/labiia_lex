# Contratos — LabiiaLex 1.20.1

## Contratos preservados (não podem mudar)

1. **Entrada do produto:** `main.py` e `LabiiaLex.pyw` continuam sendo as entradas; `main.py --self-test` mantém o JSON com `exit_code`, `ok`, `r_ok`, `r_missing_core`, `afc_ok`, `wordcloud_ok`.
2. **Backends científicos:** Python + R inalterados. Nenhuma visualização ou método migra de R para Python.
3. **Paridade numérica:** qualquer mudança em corpus, DTM, AFC ou execução R deve produzir resultados idênticos aos atuais nos testes de igualdade (linhas, ordem, contagens, matrizes, coordenadas).
4. **Compatibilidade:** Windows 10/11, R 4.6.0 (e anteriores compatíveis quando instaláveis), JRE 17 bundled, Gephi runner LFS.
5. **API pública de `src.analysis` e `src.core`:** nomes históricos permanecem importáveis (`from src.analysis import CHDAnalysis`, etc.), mesmo com carregamento preguiçoso.

## Contratos estendidos (1.20.1)

### `RExecutor.execute` / `execute_with_args`

Assinatura ampliada **somente** com parâmetros keyword-only opcionais, retrocompatível:

```python
def execute(
    self,
    script_path: str,
    working_dir: Optional[str] = None,
    timeout: Optional[int] = None,
    on_progress: Optional[ProgressCallback] = None,
    *,
    expected_artifact: Optional[Callable[[], bool]] = None,
    success_sentinel: Optional[str] = None,
    accept_anomalous_exit: bool = True,
) -> ExecutionResult
```

Regras de decisão (uma única função `_classify_exit`):

| Condição | Resultado |
|---|---|
| `return_code == 0` | sucesso |
| código anômalo conhecido e `expected_artifact()` verdadeiro | sucesso com aviso |
| código anômalo conhecido e sentinela presente na última linha não vazia de stdout | sucesso com aviso |
| código anômalo conhecido sem artefato e sem sentinela | `RExecutionError` |
| `stderr` com marcador de erro real do R | `RExecutionError` |
| código desconhecido | `RExecutionError` |
| timeout | `RTimeoutError` (inalterado) |

Códigos inicialmente reconhecidos como finalização anômala do Windows, documentados em constante:
`3221225477` (0xC0000005 access violation), `3221226356` (0xC0000374 heap corruption),
`3221226505` (0xC0000409 stack buffer overrun), `1073741510`/`3221225786` (Ctrl-C/terminação).
Cada um exige artefato ou sentinela — a lista sozinha nunca aceita.

### `RBridge._run_r_code`

Passa a devolver `(success, stdout, stderr)` com `stdout` preservado quando o processo termina
anomalamente após imprimir saída. `success` continua `False` nesses casos; quem decide aceitar é o
consumidor, com a mesma política (sentinela `OK`).

### `RBridge.check_packages`

- parseia `nome=TRUE/FALSE` sempre que houver linhas válidas;
- pacote sem linha → `False` com aviso;
- stdout vazio + finalização anômala → todos `False` + aviso explícito;
- R indisponível → todos `False` (inalterado);
- nunca lança para o self-test.

### `src.analysis` (PEP 562)

`__getattr__` resolve nomes de `_EXPORTS` por `importlib.import_module` no primeiro acesso; `__all__`
e todos os nomes públicos permanecem iguais. `TYPE_CHECKING` mantém o surface para type checkers.

## Proibições contratuais

- Nenhuma alteração de parâmetro científico, semente, filtro, ordem ou critério de parada.
- Nenhum `git add .`, `git reset --hard`, push ou release.
- Nenhum corpus pessoal, histórico, cache, log ou temporário em commit.
