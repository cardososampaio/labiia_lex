# P0-B — Finalização anômala do R: resultado

- **Status:** concluída.
- **Commit:** `3497467` (`fix(r): aceitar finalizacao anomala com artefato ou sentinela; check_packages por pacote`).
- **Novo módulo:** `src/core/r_exit_policy.py` com `classify_r_exit`, lista documentada de
  códigos (`0xC0000005`, `0xC0000374`, `0xC0000409`, `0xC000013A`), marcadores de erro real
  do R e marcadores de ruído de locale.
- **Integração:** `RExecutor.execute` e `execute_with_args` aceitam `expected_artifact`,
  `success_sentinel` e `accept_anomalous_exit`; `_run_script_raw` é a primitiva compartilhada;
  `_enforce_exit_policy` decide e registra `warning` explícito em toda aceitação.
  Chamadores instrumentados: LDA (`topic_modeling`), nuvem de palavras (geral e por classe),
  sentimentos e o renderizador R direto da similitude.
- **Política verificada por 16 testes novos** (`tests/test_r_exit_policy.py`):
  - código `0` → sucesso;
  - código anômalo com artefato → aceito com aviso;
  - código anômalo com sentinela → aceito com aviso;
  - código anômalo sem artefato e sem sentinela → `RExecutionError`;
  - código desconhecido (12345) com sentinela → rejeitado;
  - `stderr` com erro real do R e artefato válido → rejeitado;
  - warning de locale → não rejeita;
  - `accept_anomalous_exit=False` → rejeitado;
  - timeout → `RTimeoutError` (inalterado);
  - `execute_with_args` aplica a mesma política.
- **Crash real:** não reproduzido nesta máquina (D1); a política cobre o cenário onde ele ocorre
  e mantém rejeição estrita em todos os demais.
