# P0-A — AFC esparsa: resultado

- **Status:** concluída.
- **Commit:** `b43c0d8` (`fix(reinert): flatten 2-D vectors in sparse CA operator`).
- **Antes:** `venv\Scripts\python.exe -m pytest -q tests/test_reinert_sparse_ca.py` → `3 failed`.
  Causa raiz exposta no traceback: `svds` chama as closures via `LinearOperator._matmat`
  com vetores coluna 2-D; `col_scale * vector` fazia broadcast para `(n, n)`.
- **Depois:** testes novos `test_sparse_ca_operator_accepts_2d_vectors` e
  `test_sparse_ca_matches_dense_ca_numerically` (falhavam antes, passam depois) +
  os 3 testes existentes → `tests/test_reinert_sparse_ca.py` 5 passed.
- **Correção:** as closures `matvec`/`rmatvec` achatam a entrada, calculam a matemática
  original e restauram a forma 2-D na volta quando a entrada era 2-D.
- **Verificação adicional:** tabela 600×180 esparsa × densa — valores singulares
  `np.allclose(..., atol=1e-8)`; |abs| de linhas/colunas `atol=1e-6`; tabelas
  vazia, tudo-zero, 1×1, linha degenerada e coluna degenerada executaram sem erro;
  `test_large_sparse_ca_does_not_call_toarray` continua provando ausência de densificação.
- **Regressão:** `tests/test_reinert_*.py` todos verdes (engine, stages, reference, legacy).
