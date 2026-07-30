# Instalacao e Desenvolvimento - labiia_lex 1.0.9

Este guia parte de um clone limpo do repositorio-fonte publico. O codigo ativo
fica na raiz do repositorio, sem subdiretorio de produto.

## Pre-requisitos

- Windows 10/11 64-bit.
- Python 3.9 ou superior.
- Git com Git LFS.
- R 4.0 ou superior. O labiia_lex procura automaticamente instalacoes do R e usa
  a versao mais nova encontrada no computador.

Para o usuario final do instalador `.exe`, Python, Java, pacotes Python,
arquivos de ajuda e recursos do aplicativo ficam empacotados. O unico
pre-requisito externo esperado e o R ja instalado no Windows.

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

O aplicativo nao baixa uma versao nova do R automaticamente. Ele detecta o R
mais novo instalado no computador e pode instalar pacotes faltantes em uma
biblioteca de usuario isolada para o labiia_lex.

Para instalacao manual em ambiente de desenvolvimento, use como fonte de verdade
`installer/manifests/r_packages_core.json` e
`installer/manifests/r_packages_optional.json`. Nao mantenha listas paralelas de
pacotes em scripts avulsos.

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

Saida esperada:

```text
installer\dist\labiia_lex-Setup-x64-<versao>.exe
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

Se necessario, configure o caminho do R nas configuracoes do labiia_lex.

### Pacotes R faltando

No aplicativo instalado, abra o Menu Iniciar e execute **Reparar pacotes R do
labiia_lex**. O reparo usa o R mais novo instalado, baixa pacotes do CRAN quando
ha internet e grava logs em `%LOCALAPPDATA%\LabiiaLex\logs`.
