# P0-A — AFC esparsa: achatar vetores 2-D nas closures

- **Objetivo:** fazer o caminho esparso de `_sparse_ca` executar com o contrato real do
  `LinearOperator` (vetores 1-D e 2-D), sem densificar e sem alterar a matemática.
- **Arquivos:** `src/analysis/reinert/correspondence.py`, `tests/test_reinert_sparse_ca.py`.
- **Teste antes:** suíte focal com `3 failed` (reproduzido).
- **Aceitação:** 3 testes existentes verdes; teste novo cobrindo chamada 2-D via `LinearOperator.matmat`;
  equivalência numérica com o caminho denso; nenhum `toarray` acima do limite.
- **Status:** pendente.
