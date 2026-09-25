# labiia_lex

[![Version](https://img.shields.io/badge/version-1.20.1-blue.svg)](VERSION)
[![Python](https://img.shields.io/badge/python-3.9+-green.svg)](https://python.org)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Clone melhorado do IRaMuTeQ para análise textual.**

labiia_lex é uma ferramenta de análise lexicométrica e textual, compatível com o formato IRaMuTeQ, que permite realizar análises estatísticas, classificações hierárquicas e visualizações de corpus textuais.

## Novidades da 1.20.1

- ⚡ **Abertura e testes mais rápidos** - Os módulos de análise agora são carregados sob demanda: a inicialização ficou cerca de 65% mais leve e a memória de pico caiu.
- 🔎 **Corpus grandes com menos memória** - A leitura das ocorrências usa paginação por índice (SEARCH) em vez de varredura completa, reduzindo o pico de memória em ordens de grandeza.
- 🛡️ **R mais resiliente** - Terminações anômalas do Windows só são aceitas quando os artefatos foram realmente gravados; erros reais do R continuam sendo reportados.
- ✅ **Verificação de pacotes R por pacote** - Um pacote ausente não descarta mais o resultado dos demais.
- 🧮 **AFC esparsa corrigida** - A análise fatorial esparsa volta a executar em tabelas grandes sem materializar a matriz.
- 📄 **Orientação clara para arquivo bloqueado** - Importar um PDF aberto em outro programa agora explica como liberar o arquivo.

Esta é a versão principal atual. As versões anteriores permanecem disponíveis no histórico de [releases](https://github.com/cardososampaio/labiia_lex/releases) e nas tags do repositório.

## Novidades da 1.20.0

- ✅ **Normalização mais confiável** - A escolha Sim/Não responde a um único clique e permanece legível quando a linha está selecionada.
- 🧹 **Controle de variantes** - Um duplo clique permite retirar variantes individuais antes de aplicar a normalização ortográfica.
- 🧭 **Fluxo preservado** - Ao fechar a normalização, as opções Normalizar formas e Preparar corpus continuam disponíveis.
- ⚡ **Corpus maiores** - Matrizes e exportações extensas usam armazenamento esparso e processamento por blocos.
- ♻️ **Retomada segura** - Artefatos, downloads e apresentações podem ser validados e recuperados sem refazer análises válidas.
- 📦 **Python + R preservados** - Os motores e visualizações R continuam disponíveis no novo fluxo de execução.

Esta é a versão principal atual. As versões anteriores permanecem disponíveis no histórico de [releases](https://github.com/cardososampaio/labiia_lex/releases) e nas tags do repositório.

## Novidades da 1.10.0

- 🌍 **Português, espanhol e inglês** - O idioma é escolhido na importação e orienta dicionários, palavras vazias, lematização, sentimentos e rótulos das visualizações.
- 🎨 **Ajuda renovada** - Novo visual para a central de ajuda, alinhado à interface do aplicativo, com documentação multilíngue.
- 🛠️ **Correções e estabilidade** - Corrigidos problemas no tutorial guiado, no Mapa Temático, no glossário, nas legendas e em testes de regressão.

A 1.10.0 permanece disponível no histórico de [releases](https://github.com/cardososampaio/labiia_lex/releases) e nas tags do repositório.

## Características

- 📊 **Estatísticas básicas** - Contagens de documentos, segmentos e palavras
- 🌳 **CHD/Reinert** - Classificação Hierárquica Descendente (ALCESTE)
- 🔗 **Análise de Similaridade** - Grafos de co-ocorrência
- 📈 **AFC em matriz e perfis** - Análise Fatorial em fluxos de matriz e CHD
- ☁️ **Nuvem de Palavras** - Visualização de frequências
- 🧭 **Mapa Temático** - Comunidades e mapa estratégico com expressões preparadas ou termos filtrados
- 🧪 **Diagnóstico LDA** - Avaliação opcional de K, estabilidade, tópicos pequenos e documentos misturados
- 🧾 **labiia_lex 1.10.0** - Importação rápida, preparação inteligente, suporte a português, espanhol e inglês, entidades leves e frases representativas
- 📄 **Múltiplos formatos** - Importa TXT, PDF, DOCX, XLSX

## Requisitos

### Usuario final no Windows
- Windows 10/11 (64-bit)
- R 4.0 ou superior instalado
- Internet durante a instalacao ou durante o reparo de pacotes R

O instalador `.exe` empacota Python, bibliotecas Python, Java/JRE, arquivos de
ajuda, exemplos e recursos do aplicativo. Ele detecta automaticamente o R mais
novo instalado no computador e instala os pacotes R em uma biblioteca propria em
`%LOCALAPPDATA%\LabiiaLex`, sem exigir terminal do usuario.

### Desenvolvimento
- Python 3.9 ou superior
- Git LFS para baixar os recursos grandes versionados
- R 4.0 ou superior para testes das rotas R

## Instalação

### Instalar como usuario final

Baixe o instalador `labiia_lex-Setup-x64-<versao>.exe`, execute o arquivo e siga
o assistente. Se a internet ou o CRAN falharem durante a instalacao, o aplicativo
continua instalado e o Menu Iniciar tera o atalho **Reparar pacotes R do
labiia_lex**.

### 1. Instalar Python para desenvolvimento

Baixe e instale Python 3.9+ de [python.org](https://www.python.org/downloads/).

### 2. Instalar R

Baixe e instale R de [cran.r-project.org](https://cran.r-project.org/).

O aplicativo usa automaticamente o R instalado mais novo. Para instalacoes
manuais de desenvolvimento, mantenha a lista de pacotes alinhada com
`installer/manifests/r_packages_core.json`.

### 3. Instalar labiia_lex

```bash
# Clonar repositório
git lfs install
git clone https://github.com/<organizacao-ou-usuario>/labiialex.git
cd labiialex
git lfs pull

# Bootstrap canônico de desenvolvimento
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap_dev_env.ps1 -VenvName venv -RunSmoke
```

### 4. Executar

```bash
.\venv\Scripts\python.exe main.py
```

## Uso Rápido

### 1. Importar um arquivo

1. Clique em **📁 Importar** na barra de ferramentas
2. Selecione um arquivo (TXT, PDF, DOCX ou XLSX)
3. Escolha o modo:
   - **IRaMuTeQ**: Para corpus com linhas de comando `****`
   - **Tradicional**: Para texto livre
4. Configure as opções de limpeza
5. Clique em **✓ Importar**

### 1.0.9 Preparar corpus

Na versão 1.0.9, a importação continua focada em abrir e validar o corpus rapidamente. A detecção de **expressões compostas** e **entidades nomeadas leves** fica no botão **Preparar corpus**, uma etapa opcional que sugere termos de 2 a 3 palavras, permite aceitar ou rejeitar cada sugestão e grava auditoria das decisões e contextos. LDA e Mapa Temático também exportam frases representativas reais do corpus como apoio interpretativo. Para voltar ao fluxo anterior, use o ponto de retorno Git `labiialex-1.0.8`.

### 2. Executar uma análise

1. Com o corpus carregado, clique em uma análise:
   - **📊 Estatísticas** - Análise rápida
   - **🌳 CHD** - Classificação hierárquica
   - **🔗 Similitude** - Grafo de palavras
   - **☁️ Nuvem** - Visualização de frequências
   - **🧭 Mapa Temático** - Comunidades e mapa estratégico; usa expressões preparadas quando existem e termos filtrados quando não existem
2. Configure os parâmetros
3. Clique em **✓ Executar**

### 3. Explorar resultados

- Visualizações aparecem na área central
- Use os botões de zoom para ajustar
- Exporte resultados com o botão **📥 Exportar**

## Formato IRaMuTeQ

O formato IRaMuTeQ usa linhas de comando para identificar documentos:

```
**** *var1_valor1 *var2_valor2
Texto do primeiro documento aqui.

**** *var1_valor2 *var2_valor1
Texto do segundo documento aqui.
```

### Regras:
- Cada documento começa com `****`
- Variáveis começam com `*` seguido de `nome_valor`
- Use apenas letras, números e underscore nos nomes
- Evite acentos nos nomes das variáveis

## Análises Disponíveis

### Estatísticas Básicas
Calcula contagens do corpus:
- Número de documentos (UCIs)
- Número de segmentos (UCEs)
- Número de formas (palavras únicas)
- Número de ocorrências
- Hapax (palavras que aparecem 1 vez)
- Type/Token Ratio

### CHD (Reinert/ALCESTE)
Classificação Hierárquica Descendente que agrupa segmentos de texto em classes temáticas.

**Parâmetros:**
- `n_classes`: Número de classes desejadas (2-10)
- `min_freq`: Frequência mínima das palavras
- `method`: Método de clustering (ward.D2, complete, etc.)

### Análise de Similaridade
Gera um grafo mostrando relações de co-ocorrência entre palavras.

**Parâmetros:**
- `layout`: Disposição do grafo (fruchterman, kamada, circular)
- `coefficient`: Tipo de coeficiente (cooccurrence, jaccard, cosine)
- `min_freq`: Frequência mínima

### AFC em Matriz e Perfis
Projeta tabelas lexicais ou perfis de classes em um espaço dimensional reduzido. No fluxo principal, a AFC aparece associada a matrizes, especificidades e perfis pós-CHD.

**Parâmetros:**
- `n_dimensions`: Número de dimensões (2-5)
- `min_freq`: Frequência mínima

### Nuvem de Palavras
Visualização das palavras mais frequentes.

**Parâmetros:**
- `max_words`: Máximo de palavras a exibir
- `min_freq`: Frequência mínima
- `colors`: Esquema de cores

## Estrutura do Projeto

```
labiialex/
├── main.py              # Ponto de entrada
├── requirements.txt     # Dependências Python
├── src/
│   ├── core/            # Engine principal
│   ├── importers/       # Importadores de arquivos
│   ├── analysis/        # Módulos de análise
│   ├── ui/              # Interface gráfica
│   └── utils/           # Utilitários
├── Rscripts/            # Scripts R (do IRaMuTeQ)
├── tests/               # Testes automatizados
└── docs/                # Documentação
```

## Desenvolvimento

### Executar testes

```bash
.\venv\Scripts\python.exe -m pytest tests -q
```

### Verificar sintaxe

```bash
.\venv\Scripts\python.exe -m py_compile main.py
.\venv\Scripts\python.exe -m py_compile src/ui/main_window.py
```

## Solução de Problemas

### "R não encontrado"
1. Verifique se R está instalado: `Rscript --version`
2. Adicione R ao PATH do sistema
3. Ou configure manualmente em **⚙️ Configurações**

### "Pacotes R faltando"
No instalador Windows, use o atalho **Reparar pacotes R do labiia_lex** no Menu
Iniciar. Em ambiente de desenvolvimento, o labiia_lex tenta instalar pacotes
ausentes na biblioteca de usuario do R detectado. O aplicativo nao baixa nem
substitui o R automaticamente; ele usa o R mais novo ja instalado no computador.

### "Erro de codificação"
1. Salve seu arquivo como UTF-8
2. No Bloco de Notas: Salvar como → Codificação: UTF-8

### "Corpus muito pequeno"
A análise CHD precisa de pelo menos 100 segmentos para gerar resultados significativos.

## Licença

MIT License - veja [LICENSE](LICENSE) para detalhes.

## Créditos

- Baseado no [IRaMuTeQ](http://iramuteq.org/) de Pierre Ratinaud
- Scripts R preservados do projeto original
- Interface modernizada com CustomTkinter

## Suporte

- 📖 [Documentação](docs/manual_usuario.md)
- Use os Issues do repositório GitHub quando o projeto público estiver configurado.
