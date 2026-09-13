# P0-B — Finalização anômala do R: política genérica

- **Objetivo:** aceitar resultado válido quando o R termina com código de finalização anômala do
  Windows **e** existe artefato validado ou sentinela forte, registrando aviso; rejeitar todo o resto.
- **Arquivos:** `src/core/r_executor.py`, `src/visualization/r_integration/r_bridge.py`,
  `tests/test_r_executor_exit_policy.py` (novo).
- **Aceitação:** teste LDA verde mesmo com `rc=3221225477` e `OK`/artefatos presentes; matriz de
  cenários cobrindo código zero, anômalo com artefato, anômalo com sentinela, anômalo sem nada,
  desconhecido, `stderr` com erro real, warning de locale e timeout.
- **Status:** pendente.
