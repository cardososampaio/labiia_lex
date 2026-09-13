# P0-C — check_packages por pacote

- **Objetivo:** parsear stdout mesmo com finalização anômala e retornar status individual por pacote.
- **Arquivos:** `src/visualization/r_integration/r_bridge.py`, `tests/test_r_bridge_packages.py` (novo).
- **Aceitação:** sete cenários (todos true; pacote false; stdout parcial; stdout vazio; warning de
  locale; código zero; código anômalo com erro real no stderr rejeita); R indisponível inalterado.
- **Status:** pendente.
