# Instalador Windows do LabiiaLex

## Objetivo

Gerar um instalador `.exe` via Inno Setup 6.x que:

- instala o LabiiaLex por usuario em `%LOCALAPPDATA%\Programs\LabiiaLex`;
- exige apenas R 4.0+ como pre-requisito externo;
- instala automaticamente os pacotes R em `%LOCALAPPDATA%\LabiiaLex\R\library`;
- valida a instalacao usando `LabiiaLex.exe --self-test`.

## Pre-requisitos de build

- Windows 10/11 x64
- Python do projeto com dependencias de runtime e `PyInstaller`
- Inno Setup 6.x (`ISCC.exe`)
- R 4.0+ disponivel para os testes locais
- Internet para provisao de pacotes R durante validacao completa

## Comandos de build

Build completo sem assinatura:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_installer.ps1 -SkipSigning
```

Build reutilizando `dist\LabiiaLex` atual e compilando apenas o instalador:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_installer.ps1 -SkipPyInstaller -SkipSigning
```

Somente montar stage e validar contratos sem chamar o Inno Setup:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_installer.ps1 -SkipInno -SkipSigning
```

Saida esperada:

- App empacotado: `dist\LabiiaLex\`
- Setup final: `installer\dist\LabiiaLex-Setup-x64-<versao>.exe`

## Assinatura digital

Para assinar o executavel principal e o setup final, defina:

- `LEXI_SIGN_PFX_PATH`
- `LEXI_SIGN_PFX_PASSWORD`
- `LEXI_SIGN_TIMESTAMP_URL`

Sem essas variaveis, use `-SkipSigning`.

## Fluxo do instalador

1. Exibe a pagina "Verificacao do R".
2. Roda `installer\scripts\check_r.ps1`.
3. Bloqueia se:
   - R nao for encontrado;
   - a versao for menor que 4.0;
   - o CRAN estiver inacessivel.
4. Copia os arquivos do app.
5. Executa `install_r_packages.R` com:
   - `R_LIBS_USER=%LOCALAPPDATA%\LabiiaLex\R\library`
   - fallback `binary -> source`
   - mirrors alternativos
   - lock `r_environment_lock.json`
6. Executa `LabiiaLex.exe --self-test --json-out ...`.

## Validacao manual apos instalar

Validar o app instalado:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\scripts\validate_install.ps1 -ExePath "$env:LOCALAPPDATA\Programs\LabiiaLex\LabiiaLex.exe" -JsonOut "$env:TEMP\labiialex_validate_install.json"
```

Validar e abrir o app se tudo passar:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\installer\scripts\validate_install.ps1 -ExePath "$env:LOCALAPPDATA\Programs\LabiiaLex\LabiiaLex.exe" -RunApp
```

## Instalacao silenciosa

```powershell
.\LabiiaLex-Setup-x64-1.0.8.exe /VERYSILENT /NORESTART /LOG="$env:TEMP\labiialex_setup.log"
```

## Desinstalacao silenciosa

```powershell
& "$env:LOCALAPPDATA\Programs\LabiiaLex\unins000.exe" /VERYSILENT /NORESTART
```

O desinstalador remove:

- `%LOCALAPPDATA%\Programs\LabiiaLex`
- `%LOCALAPPDATA%\LabiiaLex`
- atalhos do Desktop e Menu Iniciar

## Troubleshooting

### R nao encontrado

- Instale o R em [CRAN for Windows](https://cran.r-project.org/bin/windows/base/).
- Reabra o instalador do LabiiaLex.

### CRAN bloqueado

- Verifique proxy, firewall ou VPN.
- Confirme acesso a `https://cloud.r-project.org`.
- Tente novamente com internet aberta antes de iniciar o setup.

### Pacotes R falharam

- Consulte `%LOCALAPPDATA%\LabiiaLex\logs\r_package_install.log`.
- Rode novamente `validate_install.ps1`.
- Se necessario, reinstale o LabiiaLex com o R atualizado.

### SmartScreen

- Sem assinatura digital, o Windows pode exibir aviso do SmartScreen.
- Para distribuicao publica, assine o setup e o `LabiiaLex.exe`.

## Roteiro minimo de VM

- Windows 10 limpa com apenas R 4.3+ instalado
- Windows 11 limpa com apenas R 4.3+ instalado
- Testar:
  - bloqueio sem R
  - bloqueio com R antigo
  - instalacao completa com internet
  - `validate_install.ps1`
  - WordCloud `cardioid`
  - CHD + AFC
  - uninstall e reinstall
