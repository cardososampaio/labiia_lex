"""Guia de cada teste do LabiiaLex: fonte única do pop-up "?" e da ajuda HTML.

O mesmo texto alimenta:
- o pop-up de consulta rápida (botão "?" nos resultados e nas janelas próprias);
- os blocos gerados em docs/help/analises.html e docs/help/matriz.html
  (entre os marcadores ``<!-- guia:inicio -->`` e ``<!-- guia:fim -->``),
  atualizados por scripts/sync_help_guide.py.

Ao editar um texto aqui, rode o script de sincronização; o teste
tests/test_analysis_guide.py falha se o HTML ficar diferente.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

HELP_BLOCK_START = "<!-- guia:inicio -->"
HELP_BLOCK_END = "<!-- guia:fim -->"


@dataclass(frozen=True)
class AnalysisGuide:
    key: str
    title: str
    group: str
    what: str
    when: str
    concepts: Tuple[Tuple[str, str], ...]
    how_to_read: Tuple[Tuple[str, str], ...]
    cautions: Tuple[str, ...]
    help_page: str = "analises"
    reference: str = ""

    @property
    def help_anchor(self) -> str:
        return f"guia-{self.key.replace('_', '-')}"


def _g(key, title, group, what, when, concepts, how_to_read, cautions, *, page="analises", reference=""):
    return AnalysisGuide(
        key=key, title=title, group=group, what=what, when=when,
        concepts=tuple(concepts), how_to_read=tuple(how_to_read), cautions=tuple(cautions),
        help_page=page, reference=reference,
    )


GROUP_ORDER = ("Essenciais", "Semânticas", "Exploratórios", "Extras", "Outras análises", "Matriz")

_GUIDES: List[AnalysisGuide] = [
    # ------------------------------------------------------------------ Essenciais
    _g("statistics", "Estatísticas", "Essenciais",
       "Resume o corpus: número de textos (UCIs), de segmentos (UCEs), de ocorrências, de formas distintas e de hápax (formas que aparecem uma só vez), além das palavras mais frequentes.",
       "Sempre como primeira leitura, antes de qualquer outro teste, para saber o tamanho do corpus e se a preparação funcionou.",
       [("UCI", "Unidade de contexto inicial: cada texto do corpus, aberto pela linha de asteriscos."),
        ("UCE", "Unidade de contexto elementar: o segmento de texto (cerca de 40 palavras) usado pela CHD e por outras análises."),
        ("Forma / ocorrência", "Forma é a palavra distinta; ocorrência é cada vez que ela aparece."),
        ("Hápax", "Forma que aparece uma única vez. Muitos hápax indicam vocabulário disperso ou erros de digitação/extração.")],
       [("Tabela de estatísticas", "Compare ocorrências e formas: quanto mais formas por ocorrência, mais variado o vocabulário."),
        ("Zipf", "Frequência × posição no ranking em escala logarítmica. Uma linha quase reta é o esperado em linguagem natural; desvios no topo indicam palavras muito repetidas (ex.: termos do tema)."),
        ("Tamanho das UCEs", "Distribuição do tamanho dos segmentos. Segmentos muito curtos ou muito longos sugerem pontuação irregular no corpus.")],
       ["Os números dependem da preparação (lematização, palavras vazias, expressões compostas): compare corpora só com a mesma preparação.",
        "Fragmentos estranhos entre as palavras mais frequentes indicam problemas de extração (PDF) a corrigir antes das demais análises."]),
    _g("wordcloud", "Nuvem de Palavras", "Essenciais",
       "Mostra as palavras mais frequentes do corpus, com tamanho proporcional à frequência.",
       "Para uma primeira impressão visual do vocabulário dominante ou para comunicar resultados de forma simples.",
       [("Frequência", "Número de ocorrências da palavra (ou do lema) no corpus."),
        ("N de palavras", "Quantidade de palavras desenhadas, escolhida na janela da análise.")],
       [("Nuvem", "Palavras maiores são mais frequentes. A posição e a cor não têm significado estatístico."),
        ("Relatório", "Traz a lista das N palavras com a frequência de cada uma: use-a para citar números, não o tamanho visual.")],
       ["A nuvem não mostra relações entre palavras nem diferenças entre grupos; para isso use CHD, Similitude ou Especificidades.",
        "Palavras muito gerais do tema (ex.: o nome do objeto estudado) costumam dominar; considere tirá-las como palavras vazias."]),
    _g("chd", "CHD (Classificação Hierárquica Descendente)", "Essenciais",
       "Divide os segmentos de texto (UCEs) em classes lexicais: cada classe reúne segmentos que usam vocabulário parecido entre si e diferente das demais classes. É o método de Reinert, o mesmo do IRaMuTeQ.",
       "Para identificar os grandes mundos lexicais (temas) de um corpus e ver quais palavras e quais textos caracterizam cada um.",
       [("Classe", "Grupo de segmentos com vocabulário semelhante. O percentual é a parte dos segmentos classificados que caiu nela."),
        ("Qui-quadrado (χ²)", "Mede o quanto uma palavra está associada a uma classe. Quanto maior, mais típica da classe; valores acima de 3,84 equivalem a p < 0,05."),
        ("Segmentos classificados", "Proporção das UCEs que o método conseguiu classificar. Abaixo de 70%, a classificação costuma ser pouco estável."),
        ("Tema sugerido", "Rótulo automático montado com as palavras de maior χ² da classe; é um ponto de partida, não uma interpretação.")],
       [("Dendrograma", "Mostra a ordem das divisões: classes ligadas mais abaixo são mais próximas entre si. As barras dão o tamanho de cada classe e as listas, as palavras de maior χ²."),
        ("AFC Perfis", "Projeção das palavras de cada classe num plano fatorial. Palavras e classes próximas compartilham vocabulário; classes distantes são temas bem separados. O percentual nos eixos é a parte da variação explicada por eles."),
        ("Perfis das classes", "Lista das palavras características de cada classe, com χ² e frequência. Leia de cima para baixo e consulte os segmentos típicos para nomear a classe."),
        ("Segmentos típicos e corpus colorido", "Trechos reais com maior pontuação em cada classe. São a melhor evidência para interpretar o tema da classe."),
        ("Explorar interativamente", "Reproduz o AFC com rótulos que podem ser arrastados e mostra os textos de apoio de cada palavra.")],
       ["Nomeie as classes a partir dos segmentos típicos, não só da lista de palavras.",
        "Classes com poucos segmentos ou baixo aproveitamento devem ser lidas com cautela; teste outro número de classes ou tamanho de UCE.",
        "A ordem das classes pode mudar entre execuções; compare pelo conteúdo, não pelo número."],
       reference="Reinert (1983, 1990); Camargo e Justo (2013), IRaMuTeQ."),
    _g("similarity", "Similitude", "Essenciais",
       "Monta uma rede de coocorrência: cada palavra é um nó e as ligações mostram quais palavras aparecem juntas nos mesmos segmentos. A árvore máxima mantém só as ligações mais fortes que conectam todas as palavras.",
       "Para ver a estrutura de relações do vocabulário: quais palavras são centrais e quais grupos de palavras andam juntos.",
       [("Coocorrência", "Número de segmentos em que duas palavras aparecem juntas."),
        ("Árvore máxima", "Subconjunto das ligações que conecta todas as palavras sem formar ciclos, priorizando as mais fortes."),
        ("Comunidade / halo", "Grupo de palavras mais ligadas entre si do que com o resto; o halo colorido destaca cada grupo.")],
       [("Grafo", "Palavras maiores são mais frequentes; linhas mais grossas indicam coocorrências mais fortes. Palavras no centro de muitas ligações estruturam o discurso."),
        ("Halos", "Cada cor reúne uma comunidade: leia-as como subtemas e confira com a CHD."),
        ("Tabela", "Lista os pares de palavras e o valor da ligação.")],
       ["A posição exata das palavras no desenho não tem valor estatístico: interessa quem está ligado a quem.",
        "Em corpus muito grande, limite o número de palavras para o grafo continuar legível."],
       reference="Marchand e Ratinaud (2012), análise de similitude."),
    _g("kwic", "Concordância (KWIC)", "Essenciais",
       "Lista todas as ocorrências de uma palavra ou expressão com o contexto à esquerda e à direita (palavra-chave em contexto), indicando o texto e as variáveis de cada ocorrência.",
       "Para verificar como uma palavra é usada de fato, conferir interpretações de outros testes e encontrar citações.",
       [("Contexto", "Número de palavras exibidas antes e depois da palavra buscada."),
        ("Expressão regular", "Busca por padrão (ex.: todas as formas que começam com \"pesquis\")."),
        ("Dispersão (D de Juilland)", "De 0 a 1: perto de 1, a palavra aparece espalhada por todo o corpus; perto de 0, concentrada em poucos trechos.")],
       [("Linhas de concordância", "Leia o contexto à esquerda e à direita para identificar sentidos diferentes da mesma palavra. Ordenar pelo contexto agrupa usos parecidos."),
        ("Frequência e dispersão", "Uma palavra frequente mas pouco dispersa é típica de poucos textos; confira em quais.")],
       ["A busca respeita a forma escrita: use expressões regulares ou o lema para incluir variações.",
        "É uma ferramenta qualitativa: não mede associação estatística."]),
    # ------------------------------------------------------------------ Semânticas
    _g("yake", "YAKE (palavras-chave)", "Semânticas",
       "Extrai automaticamente palavras e expressões-chave de cada texto com o método YAKE, que combina posição, frequência, dispersão e contexto das palavras, sem precisar de dicionário ou treinamento.",
       "Para obter rapidamente os termos que melhor resumem cada documento ou o corpus inteiro.",
       [("Pontuação YAKE", "Quanto MENOR o valor, mais relevante é a palavra-chave."),
        ("n-grama", "Expressão de 1, 2 ou 3 palavras considerada como candidata.")],
       [("Ranking de palavras-chave", "Leia de cima para baixo (menor pontuação primeiro). Expressões de várias palavras costumam ser mais informativas que palavras soltas."),
        ("Tabela por documento", "Compare as palavras-chave entre textos para ver o que é específico de cada um.")],
       ["É um método por documento, sem teste estatístico de diferença entre grupos.",
        "Textos muito curtos geram palavras-chave pouco confiáveis."],
       reference="Campos et al. (2020), YAKE!"),
    _g("lda", "LDA (modelagem de tópicos)", "Semânticas",
       "Estima K tópicos latentes: cada tópico é uma distribuição de palavras e cada documento é uma mistura de tópicos. O K é escolhido pelo usuário.",
       "Para descobrir temas que atravessam vários documentos e medir quanto cada documento fala de cada tema.",
       [("Beta (β)", "Probabilidade de uma palavra dentro de um tópico: as palavras de maior β caracterizam o tópico."),
        ("Gamma (γ)", "Proporção de cada tópico em cada documento; soma 1 por documento."),
        ("K", "Número de tópicos. O tuning de K mostra métricas para comparar alternativas, mas não decide sozinho."),
        ("Relevância λ", "No mapa de distância entre tópicos: λ = 1 mostra os termos mais prováveis no tópico; λ perto de 0, os mais exclusivos dele.")],
       [("Distribuição de Tópicos", "Peso médio de cada tópico no corpus."),
        ("Top Termos por Tópico", "Palavras de maior β de cada tópico: use-as, com as frases representativas, para nomear o tópico."),
        ("Heatmap Doc-Tópico", "Quanto cada documento (linha) usa cada tópico (coluna). Células escuras indicam o tópico dominante do documento."),
        ("Mapa de Distância entre Tópicos", "Cada círculo é um tópico com área proporcional ao peso. Círculos próximos ou sobrepostos têm vocabulários parecidos e talvez possam ser unidos com um K menor. A versão interativa permite mudar λ e ver como cada palavra se distribui entre os tópicos."),
        ("Linha do Tempo", "Quando o corpus tem datas, mostra a evolução do peso dos tópicos."),
        ("Frases representativas", "Trechos reais mais próximos de cada tópico: a melhor base para interpretar.")],
       ["Resultados mudam com K, com a semente aleatória e com a preparação do corpus; teste mais de um K e confira a estabilidade.",
        "Tópicos não são categorias definidas pelo pesquisador: nomeá-los é uma interpretação que deve ser justificada com textos."],
       reference="Blei, Ng e Jordan (2003); Sievert e Shirley (2014), LDAvis."),
    _g("embedding_topics", "Tópicos por embeddings", "Semânticas",
       "Converte cada segmento num vetor de significado com um modelo de linguagem multilíngue (sentence-transformers) e agrupa os vetores com k-médias. Cada grupo vira um tópico, nomeado pelas palavras de maior TF-IDF.",
       "Quando sinônimos e paráfrases importam: segmentos com o mesmo sentido ficam juntos mesmo sem repetir palavras.",
       [("Embedding", "Vetor numérico que representa o sentido do segmento; segmentos de sentido parecido ficam próximos."),
        ("k-médias", "Agrupamento que divide os vetores em K grupos ao redor de centros."),
        ("TF-IDF", "Peso que destaca palavras frequentes no grupo e raras nos demais; usado para nomear os tópicos.")],
       [("Tópicos e termos", "Cada tópico tem palavras representativas e o número de segmentos; leia os segmentos de exemplo para interpretar."),
        ("Explorar interativamente", "Mostra os tópicos, termos e os segmentos de apoio de cada um.")],
       ["Exige o modelo instalado localmente; o texto não sai do computador.",
        "O número de tópicos é escolhido pelo usuário e o agrupamento muda com a semente."]),
    _g("keyword_associations", "Associações de Palavras-chave", "Semânticas",
       "Para cada termo focal escolhido, lista os colocados: palavras que aparecem nos mesmos segmentos mais do que o acaso explicaria, ordenadas pela razão de verossimilhança de Dunning (G²).",
       "Para estudar o vocabulário que acompanha conceitos específicos (ex.: o que vem associado a \"ética\" ou \"dados\").",
       [("Colocado", "Palavra que coocorre com o termo focal mais do que o esperado."),
        ("G² (log-likelihood)", "Força da associação. Acima de 3,84 equivale a p < 0,05; acima de 10,83, a p < 0,001."),
        ("Coocorrência conjunta", "Número de segmentos com o termo focal e o colocado.")],
       [("Barras por termo", "Os colocados mais fortes de cada termo focal, do maior G² para o menor."),
        ("Rede", "O termo focal no centro; colocados mais próximos têm associação mais forte."),
        ("Trechos de exemplo", "Segmentos reais em que o termo e o colocado aparecem juntos: confirme o sentido da associação.")],
       ["Associação não é causalidade nem concordância: indica apenas que as palavras andam juntas.",
        "Termos focais raros geram poucas associações confiáveis."],
       reference="Dunning (1993)."),
    _g("thematic_map", "Mapa Temático", "Semânticas",
       "Monta uma rede de copalavras (índice de equivalência de Callon), separa os temas em comunidades (Louvain) e posiciona cada tema num diagrama estratégico pela centralidade e pela densidade, como no bibliometrix.",
       "Para classificar os temas do corpus pelo papel que desempenham: centrais e desenvolvidos, básicos, especializados ou periféricos.",
       [("Centralidade", "Força das ligações do tema com os outros temas: o quanto ele conecta o corpus."),
        ("Densidade", "Força das ligações internas do tema: o quanto ele é coeso e desenvolvido."),
        ("Índice de equivalência", "Coocorrência ao quadrado dividida pelo produto das frequências das duas palavras."),
        ("Posições (rankings)", "O gráfico usa a posição de cada tema nos rankings; os valores brutos ficam na tabela.")],
       [("Mapa Estratégico", "Quadrantes: motores (alto à direita: centrais e coesos), básicos (embaixo à direita: centrais, pouco desenvolvidos), especializados (alto à esquerda: coesos e isolados) e periféricos (embaixo à esquerda). O tamanho da bolha é a frequência dos termos do tema."),
        ("Rede de Expressões", "Os termos e suas ligações, coloridos pelo tema; disponível também no explorador interativo."),
        ("Documentos por Tema", "Tema principal de cada documento e sua participação."),
        ("Temas por Categoria", "Quantos documentos de cada categoria (variáveis do corpus) têm cada tema como principal.")],
       ["Distinguir temas emergentes de temas em declínio exige comparar períodos: um único mapa não mostra tendência.",
        "O número de temas depende da resolução escolhida; valores menores agrupam mais."],
       reference="Callon et al. (1991); Cobo et al. (2011); Aria e Cuccurullo (2017), bibliometrix."),
    # ------------------------------------------------------------------ Exploratórios
    _g("voyant_suite", "Voyant Suite", "Exploratórios",
       "Conjunto de painéis inspirados no Voyant Tools: TermsBerry, tendências dos termos ao longo do corpus, termos por documento, gráfico de bolhas (posição das ocorrências) e coocorrências.",
       "Para uma exploração visual rápida e variada do vocabulário, antes de escolher testes mais formais.",
       [("Tendências", "Frequência relativa dos termos em cada parte (documento ou segmento) do corpus."),
        ("Gráfico de bolhas", "Onde cada termo ocorre ao longo do texto; o tamanho da bolha indica quantas vezes.")],
       [("TermsBerry", "Termos frequentes agrupados; termos próximos coocorrem mais."),
        ("Tendências", "Linhas que sobem e descem mostram em quais partes do corpus o termo é mais usado."),
        ("Termos do documento", "As palavras mais frequentes de cada documento, para comparar textos."),
        ("Gráfico de bolhas", "Concentrações de bolhas indicam trechos em que o termo domina."),
        ("Co-ocorrências", "Pares de termos que aparecem juntos com mais frequência.")],
       ["São visualizações descritivas, sem teste de significância."],
       reference="Sinclair e Rockwell, Voyant Tools."),
    _g("emotions", "Emoções", "Exploratórios",
       "Conta as palavras do corpus associadas a oito emoções básicas (raiva, antecipação, nojo, medo, alegria, tristeza, surpresa, confiança) e a duas polaridades (positiva e negativa), com o léxico NRC via pacote syuzhet.",
       "Para comparar o tom emocional de textos ou grupos de textos.",
       [("Léxico NRC", "Lista de palavras anotadas com emoções por avaliadores humanos; a versão em português é traduzida."),
        ("Polaridade", "Saldo entre palavras positivas e negativas.")],
       [("Barras de emoções", "Quantidade (ou proporção) de palavras de cada emoção. Compare proporções entre textos, não contagens absolutas."),
        ("Polaridade", "Positivo × negativo por texto ou no total."),
        ("Radar", "Perfil emocional do corpus num só desenho: picos indicam as emoções dominantes.")],
       ["O método conta palavras isoladas: não entende ironia, negação (\"não é bom\") nem contexto.",
        "Termos técnicos podem ter emoção atribuída indevidamente (ex.: \"risco\" como medo); confira no relatório quais palavras pesaram."],
       reference="Mohammad e Turney (2013), NRC; Jockers, syuzhet."),
    _g("network_text", "Rede Textual", "Exploratórios",
       "Grafo de coocorrência de todo o vocabulário selecionado, com comunidades (Louvain) e layout ForceAtlas2 no estilo do Gephi: palavras maiores são mais centrais e as cores indicam comunidades.",
       "Para uma visão panorâmica e publicável da estrutura do vocabulário, com muitas palavras ao mesmo tempo.",
       [("Grau", "Número de ligações de uma palavra; quanto maior, mais conectada."),
        ("Comunidade", "Grupo de palavras mais ligadas entre si; cada cor é uma comunidade."),
        ("ForceAtlas2", "Algoritmo que aproxima palavras ligadas e afasta as não ligadas.")],
       [("Rede", "Palavras grandes no centro estruturam o discurso; regiões coloridas são subtemas. Ligações finas ligam comunidades."),
        ("Tabelas de nós e arestas", "Métricas de cada palavra (grau, intermediação) e de cada ligação; abrem no Gephi via GEXF."),
        ("Explorar interativamente", "Mesma rede, com busca, filtro por comunidade e textos de apoio.")],
       ["A distância exata no desenho não é uma medida: interprete vizinhança e comunidades.",
        "Com muitas palavras, as menos frequentes podem ficar ocultas para evitar sobreposição."]),
    _g("cca", "CCA (Análise de Conceitos Conectados)", "Exploratórios",
       "Metodologia Textometrica: o pesquisador agrupa palavras frequentes em conceitos (manualmente ou com sugestão automática) e o programa mede quantas vezes os conceitos aparecem juntos, formando uma rede de conceitos.",
       "Quando você já tem categorias analíticas e quer ver como elas se conectam no corpus.",
       [("Conceito", "Conjunto de palavras definido pelo pesquisador (ex.: \"privacidade\" = privacidade, lgpd, dados pessoais)."),
        ("Coocorrência de conceitos", "Número de trechos em que dois conceitos aparecem juntos.")],
       [("Rede de conceitos", "Conceitos maiores são mais frequentes; ligações mais grossas, mais coocorrências."),
        ("Tabela de ligações", "Pares de conceitos e força da ligação; exportável para o Gephi.")],
       ["O resultado depende da codificação feita pelo pesquisador: documente quais palavras formam cada conceito."],
       reference="Lindgren e Lundström (2010), Textometrica."),
    # ------------------------------------------------------------------ Extras
    _g("bigram_network_extra", "Bigramas", "Extras",
       "Conta os pares de palavras que aparecem lado a lado (bigramas) e desenha a rede dos pares mais frequentes.",
       "Para encontrar expressões recorrentes (ex.: \"inteligência artificial\", \"dados pessoais\") e candidatas a expressões compostas.",
       [("Bigrama", "Sequência de duas palavras consecutivas, sem palavras vazias no meio.")],
       [("Rede de bigramas", "Setas ou ligações unem palavras que aparecem juntas; ligações mais grossas, pares mais frequentes."),
        ("Tabela", "Os pares e suas frequências: bons candidatos para unir com sublinhado na preparação do corpus.")],
       ["Frequência alta não garante expressão fixa: confira na Concordância."]),
    _g("trigram_network_extra", "Trigramas", "Extras",
       "Igual aos bigramas, mas com sequências de três palavras consecutivas.",
       "Para identificar expressões mais longas e fórmulas recorrentes do corpus.",
       [("Trigrama", "Sequência de três palavras consecutivas.")],
       [("Rede de trigramas", "Cadeias de palavras que se repetem; ligações mais grossas, sequências mais frequentes."),
        ("Tabela", "As sequências e suas frequências.")],
       ["Trigramas são mais raros: em corpus pequeno, poucos se repetem o suficiente para formar padrões."]),
    _g("word_tree_extra", "Word Tree", "Extras",
       "Monta uma árvore de palavras a partir de um termo central: os ramos mostram as continuações (ou antecedentes) mais frequentes do termo nos segmentos.",
       "Para ver como uma palavra costuma ser usada em sequência, quais expressões ela inicia ou completa.",
       [("Ramo", "Sequência de palavras que segue o termo central; ramos mais grossos são mais frequentes.")],
       [("Árvore", "Leia da raiz para as folhas: cada caminho é uma forma recorrente de usar o termo.")],
       ["Mostra só sequências literais; variações de palavras ficam em ramos separados."]),
    _g("wordfish_extra", "Wordfish", "Extras",
       "Posiciona os documentos numa única dimensão latente a partir das frequências de palavras (escalonamento unidimensional, na linha do Wordfish).",
       "Para ordenar textos num contínuo (ex.: posições mais e menos favoráveis a um tema) sem definir as posições de antemão.",
       [("Posição (θ)", "Lugar do documento na dimensão; o sinal é arbitrário: interprete pelos extremos.")],
       [("Escala 1D", "Cada documento (ou grupo, se escolhida uma variável) aparece na sua posição. Documentos próximos usam vocabulário semelhante; leia os textos dos dois extremos para nomear a dimensão."),
        ("Tabela de escores", "A posição de cada documento, para ordenar e citar.")],
       ["É uma aproximação (decomposição em valores singulares), não o modelo de Poisson completo do Wordfish.",
        "A dimensão encontrada pode refletir estilo ou tamanho dos textos, não ideologia; valide com leitura."],
       reference="Slapin e Proksch (2008), Wordfish."),
    _g("xray_extra", "X-Ray (dispersão lexical)", "Extras",
       "Marca onde cada termo escolhido aparece ao longo do corpus, na ordem dos textos, como uma radiografia da distribuição.",
       "Para ver se um termo está espalhado por todo o corpus ou concentrado em certos textos ou trechos.",
       [("Dispersão", "Distribuição das ocorrências ao longo da sequência de textos.")],
       [("Gráfico de dispersão", "Cada traço é uma ocorrência. Faixas densas mostram onde o termo é mais usado; espaços vazios, onde ele não aparece.")],
       ["A ordem dos textos é a do corpus: ela só tem sentido temporal se os textos estiverem em ordem cronológica."],
       reference="quanteda, textplot_xray."),
    _g("sentiment_extra", "Sentimento", "Extras",
       "Classifica as palavras do corpus como positivas, negativas ou neutras com o léxico OpLexicon e mostra a distribuição dessas palavras (e a evolução no tempo, quando o corpus tem datas).",
       "Para ter um indicador geral do tom (positivo/negativo) de um corpus em português.",
       [("OpLexicon", "Léxico de polaridade do português brasileiro: cada palavra é marcada como +1, -1 ou 0."),
        ("Distribuição", "Quantidade e porcentagem de palavras positivas, negativas e neutras encontradas no léxico.")],
       [("Gráfico de distribuição", "Proporção de palavras de cada polaridade. Compare com outros corpora preparados da mesma forma, não com um valor absoluto."),
        ("Tabela de palavras", "Quais palavras foram contadas como positivas ou negativas: confira se o sentido no corpus é mesmo esse."),
        ("Linha do tempo", "Quando há datas, a variação das polaridades ao longo do tempo.")],
       ["Não entende negação, ironia nem contexto; use como indicador geral e confira trechos.",
        "Para emoções específicas (medo, alegria etc.), use a análise de Emoções."],
       reference="Souza et al. (2011), OpLexicon."),
    _g("keyness", "Keyness (comparação de corpora)", "Extras",
       "Compara as frequências das palavras em dois conjuntos de textos (alvo × referência) e mede quais são significativamente mais usadas em cada um, com quanteda (razão de verossimilhança por padrão; também qui-quadrado ou teste exato).",
       "Para descobrir o vocabulário distintivo de um corpus, grupo ou período em relação a outro.",
       [("Keyness", "Força com que a palavra é característica do alvo (positivo) ou da referência (negativo)."),
        ("G² / χ²", "Estatística do teste; acima de 3,84 equivale a p < 0,05.")],
       [("Gráfico de keyness", "Barras de um lado são palavras típicas do alvo; do outro, da referência. Quanto mais longa, mais distintiva."),
        ("Tabela", "Estatística, p-valor e frequências em cada conjunto.")],
       ["Corpora de tamanhos muito diferentes exigem cuidado; palavras muito raras podem aparecer como distintivas por acaso."],
       reference="Dunning (1993); quanteda, textstat_keyness."),
    _g("keyness_extra", "Keyness por variável", "Extras",
       "Versão da keyness que compara grupos definidos por uma variável do corpus (ex.: *instituicao_publica × *instituicao_privada), com quanteda.",
       "Para encontrar as palavras que distinguem as categorias de uma variável.",
       [("Grupo alvo", "Categoria comparada com todas as demais da mesma variável.")],
       [("Gráfico de keyness", "Palavras típicas do grupo alvo de um lado e do restante do outro."),
        ("Tabela", "Estatística, p-valor e frequências.")],
       ["Exige variáveis na linha de asteriscos de cada texto."],
       reference="quanteda, textstat_keyness."),
    # ------------------------------------------------------------------ Outras análises
    _g("specificities", "Especificidades", "Outras análises",
       "Calcula, para cada categoria de uma variável do corpus, as palavras sobre-representadas e sub-representadas, pelo qui-quadrado e pelo modelo hipergeométrico (índice de Lafon).",
       "Para comparar o vocabulário de grupos de textos definidos por variáveis (ex.: região, ano, tipo de instituição).",
       [("Especificidade positiva", "A palavra aparece mais do que o esperado na categoria."),
        ("Especificidade negativa", "A palavra aparece menos do que o esperado."),
        ("Índice hipergeométrico", "-log10 do p-valor, com sinal: acima de 2 (ou abaixo de -2) equivale a p < 0,01.")],
       [("Tabela de especificidades", "Para cada categoria, leia primeiro as palavras de índice mais alto: elas definem o que é próprio daquele grupo."),
        ("AFC das categorias", "Quando gerada, aproxima categorias com vocabulário parecido.")],
       ["Categorias com poucos textos geram especificidades instáveis.",
        "Exige variáveis na linha de asteriscos de cada texto."],
       reference="Lafon (1980); Lebart e Salem (1994)."),
    _g("prototypical", "Análise Prototípica", "Outras análises",
       "Cruza a frequência de cada palavra com a ordem média em que ela é evocada (rang) para separar o núcleo central e a periferia de uma representação social (técnica de Vergès).",
       "Para dados de evocação livre (\"escreva as palavras que vêm à mente sobre X\"), em estudos de representações sociais.",
       [("Ordem média de evocação", "Posição média em que a palavra foi citada (1 = primeira lembrada)."),
        ("Núcleo central", "Palavras frequentes e evocadas primeiro: os elementos mais estáveis da representação.")],
       [("Quadro de quatro casas", "Alto à esquerda: núcleo central (frequentes e evocadas cedo). Alto à direita: primeira periferia. Embaixo à esquerda: zona de contraste. Embaixo à direita: segunda periferia.")],
       ["Só faz sentido com respostas de evocação em que a ordem das palavras foi preservada."],
       reference="Vergès (1992); Sá (1996)."),
    _g("labbe", "Distância de Labbé", "Outras análises",
       "Mede a distância intertextual entre pares de textos a partir das frequências de vocabulário, corrigindo pela diferença de tamanho. O valor vai de 0 (vocabulários idênticos) a 1 (nada em comum).",
       "Para comparar estilos ou autorias e agrupar textos parecidos.",
       [("Distância intertextual", "Proporção do vocabulário que difere entre dois textos, ajustada pelo tamanho.")],
       [("Heatmap de distâncias", "Cada célula é a distância entre dois textos: cores de valor baixo indicam textos muito parecidos (ex.: mesmo autor ou mesmo modelo)."),
        ("Dendrograma", "Agrupa os textos mais próximos; ramos que se unem cedo são os mais parecidos."),
        ("Tabela", "As distâncias numéricas entre todos os pares.")],
       ["Textos muito curtos tornam a distância instável."],
       reference="Labbé e Labbé (2001)."),
    _g("rolling_window", "Rolling Window", "Outras análises",
       "Desliza uma janela de tamanho fixo (em palavras ou segmentos) ao longo do corpus e conta os termos escolhidos em cada posição, gerando curvas da presença dos termos ao longo do texto (inspirado no Lexos).",
       "Para acompanhar como um tema aparece, cresce ou some ao longo de um texto longo ou de uma sequência de textos.",
       [("Janela", "Trecho de tamanho fixo que avança pelo texto."),
        ("Medidas", "Contagem bruta, proporção sobre o total da janela, média móvel (mais suave) ou presença (0/1).")],
       [("Curvas", "Picos indicam trechos em que o termo é mais usado; compare termos para ver alternância de temas.")],
       ["Janelas pequenas geram curvas ruidosas; janelas grandes suavizam e escondem variações locais."],
       reference="Lexos, Rolling Window Analysis."),
    # ------------------------------------------------------------------ Matriz
    _g("matrix_frequency", "Frequências (matriz)", "Matriz",
       "Calcula totais, proporções e frequências por linha e por coluna de uma tabela já pronta (ex.: palavras × entrevistados).",
       "Como primeira leitura de uma matriz importada, antes dos testes estatísticos.",
       [("Matriz", "Tabela em que as linhas são unidades (palavras, respostas) e as colunas, categorias ou variáveis.")],
       [("Gráficos de frequência", "Barras com as categorias mais frequentes de cada coluna."),
        ("Tabela", "Totais e proporções; confira se os dados foram lidos corretamente.")],
       ["Verifique se a primeira coluna (rótulos) e os cabeçalhos foram reconhecidos."],
       page="matriz"),
    _g("matrix_chi2", "Qui-quadrado (matriz)", "Matriz",
       "Testa se as linhas e as colunas da matriz são independentes e mostra quais células contribuem para a associação.",
       "Para saber se grupos (colunas) usam categorias (linhas) de forma diferente.",
       [("χ² e p-valor", "Um χ² alto com p < 0,05 indica que a distribuição depende do grupo."),
        ("Resíduo", "Diferença entre o observado e o esperado em cada célula; positivo = mais que o esperado.")],
       [("Tabela de contribuições", "Células com resíduos altos explicam onde está a diferença entre os grupos.")],
       ["Exige contagens; frequências esperadas muito pequenas (menores que 5) tornam o teste pouco confiável."],
       page="matriz"),
    _g("matrix_afc", "AFC (matriz)", "Matriz",
       "Análise fatorial de correspondências da matriz: projeta linhas e colunas num plano em que proximidade indica perfis semelhantes.",
       "Para visualizar quais categorias e quais grupos se associam numa tabela de contingência.",
       [("Fator", "Eixo que resume parte da variação; o percentual indica quanto ele explica."),
        ("Inércia", "Variação total da tabela, repartida entre os fatores.")],
       [("Plano fatorial", "Pontos próximos têm perfis parecidos; uma linha perto de uma coluna indica associação. Leia primeiro o fator 1 (mais explicativo)."),
        ("Tabelas de coordenadas e contribuições", "Mostram quais pontos mais definem cada eixo.")],
       ["Pontos perto da origem são pouco característicos.",
        "Interprete os eixos pelos pontos de maior contribuição, não pela posição isolada."],
       page="matriz", reference="Benzécri (1973)."),
    _g("matrix_chd", "CHD (matriz)", "Matriz",
       "Classifica as linhas da matriz em grupos com perfis de frequência semelhantes, pelo método de Reinert.",
       "Para agrupar respostas ou unidades já codificadas numa planilha.",
       [("Classe", "Grupo de linhas com perfil semelhante; o χ² indica as colunas típicas da classe.")],
       [("Dendrograma e perfis", "Leia como na CHD de textos: classes próximas no dendrograma são parecidas; o χ² mostra o que as caracteriza.")],
       ["Matrizes muito esparsas (muitos zeros) podem não se dividir em classes estáveis."],
       page="matriz", reference="Reinert (1990)."),
    _g("matrix_similarity", "Similitude (matriz)", "Matriz",
       "Constrói a rede de semelhanças entre as colunas (ou linhas) da matriz, com árvore máxima, a partir dos valores da tabela.",
       "Para ver quais variáveis andam juntas numa matriz codificada.",
       [("Índice de similitude", "Medida de proximidade entre dois itens (coocorrência, correlação ou outro índice escolhido).")],
       [("Grafo", "Itens ligados por linhas grossas são muito semelhantes; os centrais estruturam o conjunto.")],
       ["O índice escolhido muda a rede; informe-o ao relatar o resultado."],
       page="matriz"),
]

GUIDES: Dict[str, AnalysisGuide] = {guide.key: guide for guide in _GUIDES}

# Nomes de tela, rótulos antigos e variações -> chave do guia.
ALIASES: Dict[str, str] = {
    "estatisticas": "statistics", "statistics": "statistics", "frequencias": "statistics",
    "nuvem": "wordcloud", "nuvem de palavras": "wordcloud",
    "chd (reinert)": "chd", "reinert": "chd",
    "similitude": "similarity",
    "concordancia": "kwic", "concordancia (kwic)": "kwic", "concordance": "kwic", "kwic": "kwic",
    "lda": "lda", "lda_diagnostics": "lda", "topic_term": "lda",
    "topicos por embeddings": "embedding_topics", "embedding_topics": "embedding_topics",
    "associacoes de palavras-chave": "keyword_associations",
    "mapa tematico": "thematic_map",
    "voyant": "voyant_suite", "voyant suite": "voyant_suite", "pacote voyant (novo)": "voyant_suite",
    "emocoes": "emotions",
    "rede textual": "network_text", "rede textual (extra)": "network_text",
    "cca (textometrica)": "cca",
    "bigramas": "bigram_network_extra", "bigramas (extra)": "bigram_network_extra", "bigrams_extra": "bigram_network_extra",
    "trigramas": "trigram_network_extra", "trigramas (extra)": "trigram_network_extra", "trigrams_extra": "trigram_network_extra",
    "word tree": "word_tree_extra", "word tree (extra)": "word_tree_extra",
    "wordfish": "wordfish_extra", "wordfish (extra)": "wordfish_extra",
    "x-ray": "xray_extra", "x-ray (extra)": "xray_extra",
    "sentimento": "sentiment_extra", "sentimentos (extra)": "sentiment_extra",
    "keyness (comparacao)": "keyness", "keyness_r": "keyness",
    "especificidades": "specificities",
    "prototipica": "prototypical",
    "dist. labbe": "labbe", "distancia de labbe": "labbe",
    "rolling window": "rolling_window", "rolling window (lexos)": "rolling_window",
    "qui-quadrado": "matrix_chi2", "afc (matriz)": "matrix_afc", "chd (matriz)": "matrix_chd",
    "similitude (matriz)": "matrix_similarity",
}


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).strip().lower()


def resolve_guide_key(text: Optional[str]) -> Optional[str]:
    """Chave do guia a partir do tipo da análise ou do rótulo da aba.

    Aceita "chd", "THEMATIC_MAP · 22:49", "Tópicos por embeddings", etc.
    """
    if not text:
        return None
    base = _fold(str(text).split("·")[0])
    base = re.sub(r"\s+\d{1,2}:\d{2}$", "", base).strip()
    if base in GUIDES:
        return base
    if base in ALIASES:
        return ALIASES[base]
    underscored = re.sub(r"[\s\-]+", "_", base)
    if underscored in GUIDES:
        return underscored
    return ALIASES.get(underscored)


def guides_by_group() -> List[Tuple[str, List[AnalysisGuide]]]:
    grouped = []
    for group in GROUP_ORDER:
        items = [guide for guide in _GUIDES if guide.group == group]
        if items:
            grouped.append((group, items))
    return grouped


# ----------------------------------------------------------------------- HTML

def _esc(text: str) -> str:
    return html.escape(str(text), quote=False)


def render_guide_html(guide: AnalysisGuide) -> str:
    parts = [f'            <article id="{guide.help_anchor}" class="guia-teste">']
    parts.append(f"                <h3>{_esc(guide.title)}</h3>")
    parts.append(f"                <p><strong>O que faz:</strong> {_esc(guide.what)}</p>")
    parts.append(f"                <p><strong>Quando usar:</strong> {_esc(guide.when)}</p>")
    if guide.concepts:
        parts.append("                <h4>O que significa</h4>")
        parts.append("                <ul>")
        for term, definition in guide.concepts:
            parts.append(f"                    <li><strong>{_esc(term)}:</strong> {_esc(definition)}</li>")
        parts.append("                </ul>")
    parts.append("                <h4>Como interpretar</h4>")
    parts.append("                <ul>")
    for output, reading in guide.how_to_read:
        parts.append(f"                    <li><strong>{_esc(output)}:</strong> {_esc(reading)}</li>")
    parts.append("                </ul>")
    if guide.cautions:
        parts.append('                <div class="exemplo-pratico">')
        parts.append("                    <strong>Cuidados:</strong>")
        parts.append("                    <ul>")
        for caution in guide.cautions:
            parts.append(f"                        <li>{_esc(caution)}</li>")
        parts.append("                    </ul>")
        parts.append("                </div>")
    if guide.reference:
        parts.append(f'                <p class="guia-referencia"><em>Referência: {_esc(guide.reference)}</em></p>')
    parts.append("            </article>")
    return "\n".join(parts)


def render_help_block(page: str) -> str:
    """Seção "Guia de cada teste" de uma página de ajuda (analises ou matriz)."""
    guides = [guide for guide in _GUIDES if guide.help_page == page]
    lines = [
        HELP_BLOCK_START,
        '        <section id="guia-testes" class="section">',
        "            <h2><span>🧭</span> Guia de cada teste</h2>",
        "            <p>O que cada teste faz, o que significam suas medidas e como interpretar os resultados. "
        "O mesmo texto aparece no botão <strong>?</strong> ao lado de <strong>Exportar</strong>, na tela de resultados.</p>",
    ]
    current_group = None
    for guide in guides:
        if page == "analises" and guide.group != current_group:
            current_group = guide.group
            lines.append(f"            <h3 class=\"guia-grupo\">{_esc(current_group)}</h3>")
        lines.append(render_guide_html(guide))
    lines.append("        </section>")
    lines.append(HELP_BLOCK_END)
    return "\n".join(lines)


def sync_help_page(text: str, page: str) -> str:
    """Substitui (ou insere antes do rodapé) o bloco gerado da página."""
    block = render_help_block(page)
    if HELP_BLOCK_START in text and HELP_BLOCK_END in text:
        start = text.index(HELP_BLOCK_START)
        end = text.index(HELP_BLOCK_END) + len(HELP_BLOCK_END)
        return text[:start] + block + text[end:]
    anchor = text.rfind('<footer class="footer">')
    if anchor < 0:
        anchor = text.rfind("</main>")
    if anchor < 0:
        raise ValueError("página de ajuda sem rodapé para inserir o guia")
    return text[:anchor] + block + "\n\n        " + text[anchor:]


__all__ = [
    "ALIASES",
    "AnalysisGuide",
    "GUIDES",
    "GROUP_ORDER",
    "HELP_BLOCK_END",
    "HELP_BLOCK_START",
    "guides_by_group",
    "render_guide_html",
    "render_help_block",
    "resolve_guide_key",
    "sync_help_page",
]
