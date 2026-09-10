# Retomada — E090 integrada; preparar E091

## Estado canônico

- Pasta: `C:\Users\cardo\Desktop\labiia_lex`
- Branch esperada: `main`
- Produto: `1.10.1` durante o plano; mudança de versão só em E096.
- Última etapa integrada: **E090**. Próxima: **E091**.
- E001–E007 e E009–E090 estão integradas; E008 segue bloqueada por ausência de baseline executável comparável.
- Nunca acionar créditos de restauração.

## Lote integrado

- Paridade CHD por manifestos com caminhos relativos, gates ARI/NMI/sobreposição e benchmark serializável.
- Similitude por blocos e modo `materialize=False`, exportação esparsa e fórmulas preservadas.
- Paginação, manifestos portáteis, ciclo de vida de recursos e catálogo de capacidades com `ia_enabled=false`.
- Manifesto de dependências, auditoria do lock R e transferência com `.part`, retomada, hash e rename atômico.

## Evidência e retomada

- Commit principal: `b534561`; bases: `89f1ae8` e `bafc034`.
- Relatórios: `reports/E052.md` até `reports/E090.md`.
- Teste focal: `15 passed`; suíte completa anterior: `1041 passed, 3 skipped, 1 warning`.
- Arquivos do usuário preservados: `config.json` modificado, `history/analysis_history.json` excluído intencionalmente, `Artigo metodológico/`, `Corpus para testes/` e `IAtexto/` não versionados.

## Próximo despacho

E091 deve conferir `resources/jre17/**`, `resources/gephi_runner/gephi-runner.jar`, Git LFS e um layout instalado.
