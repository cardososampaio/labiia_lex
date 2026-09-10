# Handoff de manutenção — LabiiaLex 1.20.0

## Estado canônico

- Pasta: C:\Users\cardo\Desktop\labiia_lex
- Branch final: main
- Produto: 1.20.0
- Entrada visível: C:\Users\cardo\Desktop\labiia_lex\main.py
- Última etapa integrada: E096; plano E001–E096 encerrado localmente.
- E008 continua bloqueada por ausência de baseline executável comparável.
- Nunca acionar créditos de restauração.

## O que foi fechado

- Backend de corpus com processamento limitado por blocos, cache, recuperação, paginação e ciclo de vida supervisionado.
- Python + R preservados; contratos de rastreabilidade preparados para IA futura sem ativar modelos ou chamadas externas.
- JRE 17 e runner Gephi presentes e verificados por SHA-256; smoke real do layout aprovado.
- Manifestos de dependências, provisionamento/reparo/retomada R e contratos do instalador documentados.
- Regressão completa: 1050 passed, 3 skipped, 1 warning.
- Self-test completo: exit 0, ok=true, com R 4.6.0, pacotes R, AFC, nuvens, importadores e Gephi.
- Benchmark de importação reproduzível em evidence/E094-import-release.json.

## Pendências honestas

- E008: baseline 1.10.1 executável e comparação científica/performance.
- E092/E095: setup Inno em VM limpa, atualização, desinstalação, Defender e inspeção visual instalada.
- E094: CHD de aproximadamente 1 milhão de palavras, máquina de 8 GB e vinte ciclos controlados, a executar quando a baseline e o ambiente de instalação estiverem disponíveis.
- Build final requer o venv com PyInstaller e Inno Setup; o interpretador global desta sessão não os possui.

## Preservação do usuário

Foram preservados: config.json modificado, a exclusão intencional de history/analysis_history.json e os diretórios não versionados Artigo metodológico/, Corpus para testes/ e IAtexto/. Nenhum push foi feito.

## Próxima retomada

1. Em uma VM limpa, instalar Inno Setup e usar venv\Scripts\python.exe.
2. Executar scripts/build_release_installer.ps1 -PythonExe ... e scripts/run_installer_e2e.ps1.
3. Reabrir E008 com uma cópia executável 1.10.1 e o mesmo corpus/manifesto; só então publicar comparações de tempo, memória e equivalência.
