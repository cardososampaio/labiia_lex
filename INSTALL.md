# Instalacao e Desenvolvimento - LabiiaLex 1.0.9

Este guia parte de um clone limpo do repositorio-fonte publico. O codigo ativo
fica na raiz do repositorio, sem subdiretorio de produto.

## Pre-requisitos

- Windows 10/11 64-bit.
- Python 3.9 ou superior.
- Git com Git LFS.
- R 4.0 ou superior. O LabiiaLex e compativel com R 4.6.0 e tenta usar o R
  configurado no sistema.

## Clonar o repositorio

```powershell
git lfs install
git clone https://github.com/<organizacao-ou-usuario>/labiialex.git
cd labiialex
git lfs pull
```

O Git LFS e obrigatorio porque o runtime Java usado pelo layout Gephi fica em
`resources/jre17/**` e o runner Java fica em
`resources/gephi_runner/gephi-runner.jar`.

## Preparar o ambiente Python

O caminho canonico para desenvolvimento e o bootstrap do proprio repositorio:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap_dev_env.ps1 -VenvName venv -RunSmoke
```

Instalacao manual equivalente:

```powershell
py -3 -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Preparar o R

O aplicativo nao baixa uma versao nova do R automaticamente. Ele usa o R
configurado no computador e pode tentar instalar pacotes faltantes na biblioteca
de usuario desse R.

Para instalacao manual no R configurado:

```r
install.packages(c(
  "igraph", "sna", "network", "intergraph", "jsonlite",
  "ca", "wordcloud", "ape", "irlba", "proxy"
))
```

Se uma versao antiga do R nao tiver binarios/pacotes compativeis, atualize o R
ou use os modos de analise que nao dependem do pacote ausente.

## Executar o aplicativo

```powershell
.\venv\Scripts\python.exe main.py
```

Tambem e possivel usar os launchers Windows:

```powershell
.\LabiiaLex.pyw
.\LabiiaLex.vbs
```

## Rodar verificacoes

```powershell
$env:PYTHONPATH=(Get-Location).Path

py -3 -m pytest -q tests
py -3 -m py_compile main.py src\ui\main_window.py src\core\history.py
py -3 main.py --self-test --json-out tmp_self_test_install.json
```

## Gerar instalador

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_release_installer.ps1
```

Para uma validacao sem assinar e sem Inno Setup:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_release_installer.ps1 -SkipInno -SkipSigning
```

## Problemas comuns

### Git LFS nao baixou os arquivos grandes

```powershell
git lfs install
git lfs pull
git lfs ls-files
```

### R nao foi encontrado

Verifique:

```powershell
Rscript --version
```

Se necessario, configure o caminho do R nas configuracoes do LabiiaLex.

### Pacotes R faltando

Use o reparo guiado do aplicativo quando disponivel ou instale manualmente no R
configurado:

```r
install.packages(c("igraph", "sna", "network", "intergraph", "jsonlite"))
```
