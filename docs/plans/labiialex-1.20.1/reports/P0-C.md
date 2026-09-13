# P0-C — check_packages por pacote: resultado

- **Status:** concluída (mesmo commit de P0-B: `3497467`).
- **`_run_r_code`:** passa a preservar `stdout` quando o processo R termina com código anômalo
  após imprimir saída; `success` continua `False` nesses casos e um aviso é registrado.
- **`check_packages`:** parseia `pkg=TRUE/FALSE` sempre que houver linhas válidas; pacote sem
  linha vira `False` com aviso; `stdout` vazio com finalização anômala registra aviso explícito;
  R indisponível mantém todos `False`.
- **`RExecutor.check_packages`:** o mesmo critério por pacote, usando `_run_script_raw`.
- **Cenários verificados:** todos `true`; pacote `false`; stdout parcial com código anômalo;
  linha ausente marcada `False`; stdout vazio; warning de locale; R indisponível.
  Integração real: `tests/test_semantic_services.py` 38 passed com R 4.6.0.
