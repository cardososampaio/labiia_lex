"""Lexicon support for IRaMuTeQ-compatible lemma and grammar lookup."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, Optional, Set, Tuple

from ..utils.paths import PathManager
from .language_profile import LEXICON_STEM_TO_LANGUAGE, normalize_language


# Mirrors IRaMuTeQ's configuration/key.cfg behavior (1=active, 2=supplementary).
IRAMUTEQ_GRAM_STATUS = {
    "art_def": 2,
    "pre": 2,
    "adj_dem": 2,
    "ono": 2,
    "pro_per": 2,
    "ver_sup": 2,
    "adv": 1,
    "ver": 1,
    "adj_ind": 2,
    "adj_pos": 2,
    "aux": 2,
    "adj_int": 2,
    "pro_ind": 2,
    "adj": 1,
    "pro_dem": 2,
    "nom": 1,
    "art_ind": 2,
    "pro_pos": 2,
    "nom_sup": 2,
    "adv_sup": 2,
    "adj_sup": 2,
    "adj_num": 2,
    "pro_rel": 2,
    "con": 2,
    "num": 2,
    "nr": 1,
    "sw": 2,
    "pro": 2,
}
ACTIVE_GRAM_TYPES = {
    gram for gram, status in IRAMUTEQ_GRAM_STATUS.items()
    if int(status) == 1
}
SUPPLEMENTARY_GRAM_TYPES = {
    gram for gram, status in IRAMUTEQ_GRAM_STATUS.items()
    if int(status) != 1
}

# Fallback list used to improve coverage when lexical lookup misses variants.
# Based on spaCy Portuguese stopwords (416 words) + IRaMuTeQ supplements.
# This provides comprehensive coverage without requiring spaCy runtime import.
FALLBACK_STOPWORDS_PT = {
    # Artigos e determinantes
    "a", "à", "às", "as", "o", "os", "um", "uma", "uns", "umas",
    "ao", "aos", "aquela", "aquelas", "aquele", "aqueles", "aquilo",
    "aquí", "ela", "elas", "ele", "eles", "essa", "essas", "esse",
    "esses", "esta", "estas", "este", "estes", "isto", "isso",
    "outra", "outras", "outro", "outros",
    # Preposições
    "de", "da", "das", "do", "dos", "dela", "delas", "dele", "deles",
    "em", "na", "nas", "no", "nos", "num", "numa", "nuns", "numas",
    "com", "como", "sem", "sob", "sobre", "entre", "contra", "perante",
    "para", "por", "pela", "pelas", "pelo", "pelos", "até", "ate", "ateh",
    "até", "após", "apos", "antes", "depois", "desde", "durante",
    "conforme", "consoante", "durante", "excepto", "exceto", "mediante",
    "salvo", "segundo", "senão", "visto", "através", "atravez",
    # Conjunções
    "e", "ou", "mas", "nem", "que", "se", "quando", "quanto", "porque",
    "porquê", "pois", "então", "entao", "assim", "logo", "portanto",
    "contudo", "todavia", "no_entanto", "porém", "porem", "entretanto",
    "senão", "já", "ja", "tanto", "como", "assim_como", "bem_como",
    "quer", "ora", "já_que", "visto_que", "pois_que", "porquanto",
    # Advérbios
    "muito", "mais", "menos", "bem", "mal", "tão", "tao", "assim",
    "também", "tambem", "só", "so", "tudo", "nada", "algo", "cada",
    "sempre", "nunca", "jamais", "ainda", "já", "ja", "agora", "antes",
    "depois", "logo", "cedo", "tarde", "ontem", "hoje", "amanhã",
    "aqui", "aí", "ai", "ali", "lá", "la", "acolá", "acola", "onde",
    "aonde", "longe", "perto", "dentro", "fora", "acima", "abaixo",
    "adiante", "atrás", "atras", "através", "atravez", "defronte",
    "diante", "apenas", "somente", " unicamente", "mesmo", "próprio",
    "proprio", "outro", "talvez", "possivelmente", "provavelmente",
    "certamente", "realmente", "deveras", "bastante", "demais",
    "tanto", "quão", "quao", "quase", "menos", "tudo", "nada",
    # Pronomes pessoais
    "eu", "tu", "ele", "ela", "nós", "nos", "vós", "vos", "eles",
    "elas", "você", "voce", "vocês", "voces", "si",
    # Pronomes oblíquos
    "me", "te", "lhe", "lhes", "se", "nos", "vos", "o", "os", "a",
    "as", "lo", "la", "los", "las", "no", "na", "nos", "nas", "lhe",
    # Pronomes possessivos
    "meu", "minha", "meus", "minhas", "teu", "tua", "teus", "tuas",
    "seu", "sua", "seus", "suas", "nosso", "nossa", "nossos", "nossas",
    "vosso", "vossa", "vossos", "vossas",
    # Pronomes demonstrativos (já cobertos acima)
    # Pronomes indefinidos
    "qualquer", "quaisquer", "algum", "alguma", "alguns", "algumas",
    "outrem", "nenhum", "nenhuma", "todo", "toda", "todos", "todas",
    "qual", "quais", "quem", "cujo", "cuja", "cujos", "cujas",
    # Numerais cardinais escritos
    "zero", "um", "dois", "três", "tres", "quatro", "cinco", "seis",
    "sete", "oito", "nove", "dez", "onze", "doze", "treze", "catorze",
    "quinze", "dezesseis", "dezessete", "dezoito", "dezenove", "vinte",
    "cem", "mil",
    # Numerais ordinais escritos
    "primeiro", "primeira", "segundo", "segunda", "terceiro", "terceira",
    "quarto", "quarta", "quinto", "quinta", "sexto", "sexta",
    "sétimo", "setimo", "sétima", "setima", "oitavo", "oitava",
    "nono", "nona", "décimo", "decimo", "décima", "decima",
    # Verbos auxiliares e comuns (formas principais)
    "ser", "sou", "é", "e", "somos", "são", "sao", "era", "eras", "era",
    "éramos", "eram", "fui", "foste", "foi", "fomos", "foram", "fora",
    "foras", "foram", "fôramos", "foram", "seja", "sejas", "seja",
    "sejamos", "sejam", "fosse", "fosses", "fosse", "fôssemos", "fossem",
    "for", "fores", "for", "formos", "forem", "sendo", "sido",
    "estar", "estou", "está", "esta", "estamos", "estão", "estao",
    "estava", "estavas", "estava", "estávamos", "estavam", "estive",
    "estiveste", "esteve", "estivemos", "estiveram", "estivera",
    "estiveras", "estivera", "estivéramos", "estiveram", "esteja",
    "estejas", "esteja", "estejamos", "estejam", "estivesse",
    "estivesses", "estivesse", "estivéssemos", "estivessem",
    "haver", "hei", "há", "ha", "havemos", "hão", "hao", "havia",
    "havias", "havia", "havíamos", "haviam", "houve", "houveste",
    "houve", "houvemos", "houveram", "houvera", "houveras", "houvera",
    "houvéramos", "houveram", "haja", "hajas", "haja", "hajamos",
    "hajam", "houvesse", "houvesses", "houvesse", "houvéssemos",
    "houvessem", "tendo",
    "ter", "tenho", "tens", "tem", "temos", "têm", "tem", "tinha",
    "tinhas", "tinha", "tínhamos", "tinham", "tive", "tiveste", "teve",
    "tivemos", "tiveram", "tivera", "tiveras", "tivera", "tivéramos",
    "tiveram", "tenha", "tenhas", "tenha", "tenhamos", "tenham",
    "tivesse", "tivesses", "tivesse", "tivéssemos", "tivessem",
    "vir", "venho", "vens", "vem", "vimos", "vêm", "vem", "vinha",
    "vir", "viram", "virão",
    "dar", "dou", "dá", "da", "damos", "dão", "dao", "dei", "deste",
    "deu", "demos", "deram", "dê", "de", "demos", "deem",
    "ir", "vou", "vais", "vai", "vamos", "vão", "vao", "ia", "ias",
    "ia", "íamos", "iam", "fui", "foste", "foi", "fomos", "foram",
    "vá", "va", "vamos", "vão", "vao", "fosse", "fosses", "fosse",
    "fôssemos", "fossem",
    "fazer", "faço", "faco", "fazes", "faz", "fazemos", "fazeis",
    "fazem", "fiz", "fizeste", "fez", "fizemos", "fizeram", "fizera",
    "fizeras", "fizéramos", "fizeram", "faça", "facas", "faça",
    "façamos", "facamos", "façam", "facam", "fizesse", "fizesses",
    "fizesse", "fizéssemos", "fizessem",
    "poder", "posso", "podes", "pode", "podemos", "podeis", "podem",
    "podia", "podias", "podia", "podíamos", "podiam", "pude", "pudeste",
    "pôde", "pode", "pudemos", "puderam", "pudera", "puderas", "pudera",
    "pudéramos", "puderam", "possa", "possas", "possa", "possamos",
    "possam", "pudesse", "pudesses", "pudesse", "pudéssemos", "pudessem",
    "querer", "quero", "queres", "quer", "queremos", "quereis", "querem",
    "queria", "querias", "queria", "queríamos", "queriam",
    "saber", "sei", "sabes", "sabe", "sabemos", "sabeis", "sabem",
    "sabia", "sabias", "sabia", "sabíamos", "sabiam", "soube", "soubeste",
    "soube", "soubemos", "souberam", "soubera", "souberas", "soubera",
    "soubéramos", "souberam", "saiba", "saibas", "saiba", "saibamos",
    "saibam", "soubesse", "soubesses", "soubesse", "soubéssemos",
    "soubessem",
    "dizer", "digo", "dizes", "diz", "dizemos", "dizeis", "dizem",
    "dei", "deu", "deram", "dizia", "dizias", "dizia", "dizíamos",
    "diziam", "disse", "disseste", "disse", "dissemos", "disseram",
    "dissera", "disseras", "dissera", "disséramos", "disseram",
    "diga", "digas", "diga", "digamos", "digam", "dissesse", "dissesses",
    "dissesse", "disséssemos", "dissessem",
    "ver", "vejo", "vês", "ves", "vê", "ve", "vemos", "veis", "vêem",
    "veem", "via", "vias", "via", "víamos", "viam", "vi", "viste", "viu",
    "vimos", "viram", "vira", "viras", "vira", "viramos", "viram",
    "veja", "vejas", "veja", "vejamos", "vejam", "visse", "visses",
    "visse", "víssemos", "vissem",
    # Verbos de ligação/existência
    "parece", "parecer", "ficar", "fica", "ficam", "continuar",
    "continua", "permanecer", "permanece", "tornar-se", "tornar",
    "virar", "vira",
    # Palavras de negação/afirmação
    "não", "nao", "sim", "nunca", "jamais", "também", "tambem",
    # Interjeições comuns
    "oh", "ah", "eh", "ih", "uh", "ai", "ui", "olá", "ola", "adeus",
    # Expressões temporais
    "agora", "antes", "depois", "logo", "então", "entao", "hoje",
    "ontem", "amanhã", "sempre", "nunca", "já", "ja", "ainda",
    # Palavras genéricas
    "coisa", "coisas", "pessoa", "pessoas", "lugar", "lugares", "vez",
    "vezes", "tempo", "maneira", "modo", "caso", "fato", "fatos",
    "parte", "partes", "aspecto", "aspectos", "ponto", "pontos",
    "questão", "questao", "questões", "questoes", "relação", "relacao",
    "relações", "relacoes", "forma", "formas", "tipo", "tipos",
    "grupo", "grupos", "sistema", "sistemas", "estado", "estados",
    "nível", "nivel", "sentido", "valor", "exemplo", "final", "fim",
    "início", "inicio", "princípio", "principio", "momento", "caminho",
    "área", "area", "lado", "lugar", "pois", "entanto",
    # Artigos e formas variantes com acentos
    "à", "às", "á", "é", "í", "ó", "ú", "â", "ê", "ô",
    # Outras formas comuns
    "toda", "todas", "todo", "todos", "mesmo", "mesma", "mesmos", "mesmas",
    "outro", "outra", "outros", "outras", "certo", "certa", "certos",
    "certas", "tal", "tais", "qualquer", "quaisquer", "outrem",
    "demais", "tanto", "tanta", "tantos", "tantas", "quanto", "quanta",
    "quantos", "quantas", "vários", "varios", "várias", "varias",
    "pouco", "pouca", "poucos", "poucas", "bastante", "bastantes",
    "maior", "menor", "melhor", "pior", "maioria", "maiorias",
    "grande", "grandes", "pequeno", "pequena", "pequenos", "pequenas",
    "novo", "nova", "novos", "novas", "velho", "velha", "velhos",
    "velhas", "bom", "boa", "bons", "boas", "mau", "má", "ma",
    "máximo", "maximo", "mínimo", "minimo", "próximo", "proximo",
    "próxima", "proxima", "próximos", "proximos", "próximas", "proximas",
    "último", "ultimo", "última", "ultima", "últimos", "ultimos",
    "últimas", "ultimas", "próprio", "proprio", "própria", "propria",
    "próprios", "proprios", "próprias", "proprias",
    # Demonstrativos contraidos e quantificadores plurais reportados como
    # vazamento (o lexico marca "desse"/"nesse" como preposicao, mas o fallback
    # sem dicionario precisa cobri-los explicitamente).
    "desse", "dessa", "desses", "dessas",
    "nesse", "nessa", "nesses", "nessas",
    "nisso", "nisto", "disso", "disto", "naquilo", "daquilo",
    "muitos", "muita", "muitas",
    "todos", "todas", "quaisquer", "quais", "cujos", "cujas",
    "quanto", "quanta", "quantos", "quantas",
    "algum", "alguma", "alguns", "algumas",
    "nenhum", "nenhuma", "nenhuns", "nenhumas",
    "qualquer", "quaisquer", "outrem",
    "meus", "minhas", "teus", "tuas", "nossos", "nossas",
    "vossos", "vossas",
    "este", "estes", "estas", "esse", "essa", "essas", "esses",
    "aquele", "aquela", "aqueles", "aquelas",
    "isto", "isso", "aquilo", "aqui", "ali", "acola",
    # English stopwords (para textos mistos)
    "the", "and", "for", "with", "from", "this", "that", "was", "were",
    "are", "not", "have", "has", "had", "can", "could", "will", "would",
    "off", "et", "al", "et_al",
    # Referências web/acadêmicas
    "http", "https", "www", "doi", "issn", "isbn", "url", "html", "pdf",
}
# English fallback stopwords. Mirrors the closed-class list that used to be
# duplicated in importers/general_cleaner.py (STOPWORDS_EN); centralized here
# so both consumers share one source of truth.
FALLBACK_STOPWORDS_EN = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and",
    "any", "are", "as", "at", "be", "because", "been", "before", "being", "below",
    "between", "both", "but", "by", "can", "could", "did", "do", "does", "doing",
    "down", "during", "each", "few", "for", "from", "further", "had", "has", "have",
    "having", "he", "her", "here", "hers", "herself", "him", "himself", "his", "how",
    "i", "if", "in", "into", "is", "it", "its", "itself", "just", "me", "more", "most",
    "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or",
    "other", "our", "ours", "ourselves", "out", "over", "own", "same", "she", "should",
    "so", "some", "such", "than", "that", "the", "their", "theirs", "them", "themselves",
    "then", "there", "these", "they", "this", "those", "through", "to", "too", "under",
    "until", "up", "very", "was", "we", "were", "what", "when", "where", "which", "while",
    "who", "whom", "why", "will", "with", "would", "you", "your", "yours", "yourself",
    "yourselves",
    # Referencias web/academicas
    "http", "https", "www", "doi", "issn", "isbn", "url", "html", "pdf",
}

# Spanish fallback stopwords: closed classes (articles, prepositions, pronouns,
# ser/estar/haber/tener/ir/hacer conjugations, adverbs, demonstratives,
# indefinites, written-out numbers). Accented and unaccented variants are both
# listed because the bundled Spanish lexicon stores mostly accented forms.
FALLBACK_STOPWORDS_ES = {
    # Articulos y determinantes
    "el", "la", "los", "las", "un", "una", "unos", "unas", "lo", "al", "del",
    # Preposiciones
    "a", "ante", "bajo", "cabe", "con", "contra", "de", "desde", "en",
    "entre", "hacia", "hasta", "para", "por", "segun", "según", "sin",
    "so", "sobre", "tras", "durante", "mediante", "excepto", "salvo",
    "dentro", "fuera", "encima", "debajo", "detras", "detrás",
    "delante", "despues", "después", "antes",
    # Conjunciones
    "y", "e", "o", "u", "ni", "pero", "sino", "aunque", "porque",
    "pues", "que", "si", "como", "cuando", "mientras", "aun", "aún",
    "asi", "así", "entonces", "luego",
    # Pronombres
    "yo", "tu", "tú", "él", "ella", "nosotros", "nosotras",
    "vosotros", "vosotras", "ellos", "ellas", "usted", "ustedes",
    "me", "te", "se", "nos", "os", "le", "les",
    "mi", "mí", "conmigo", "contigo", "consigo",
    "mio", "mío", "mia", "mía", "mios", "míos", "mias", "mías",
    "tuyo", "tuya", "tuyos", "tuyas", "suyo", "suya", "suyos", "suyas",
    "nuestro", "nuestra", "nuestros", "nuestras",
    "vuestro", "vuestra", "vuestros", "vuestras", "su", "sus",
    # Demostrativos
    "este", "esta", "esto", "estos", "estas",
    "ese", "esa", "eso", "esos", "esas",
    "aquel", "aquella", "aquello", "aquellos", "aquellas",
    # Indefinidos y cuantificadores
    "algo", "alguien", "alguno", "alguna", "algunos", "algunas",
    "nada", "nadie", "ninguno", "ninguna", "ningunos", "ningunas",
    "todo", "toda", "todos", "todas", "otro", "otra", "otros", "otras",
    "mismo", "misma", "mismos", "mismas", "tanto", "tanta", "tantos", "tantas",
    "cada", "cualquier", "cualquiera", "varios", "varias", "poco", "poca",
    "pocos", "pocas", "mucho", "mucha", "muchos", "muchas", "demasiado",
    "demasiada", "demasiados", "demasiadas", "bastante", "bastantes",
    # Numerales escritos
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis",
    "siete", "ocho", "nueve", "diez", "once", "doce", "trece", "catorce",
    "quince", "dieciseis", "dieciséis", "diecisiete", "dieciocho",
    "diecinueve", "veinte", "cien", "ciento", "mil",
    "primero", "primera", "segundo", "segunda", "tercero", "tercera",
    "cuarto", "cuarta", "quinto", "quinta",
    # Verbos auxiliares y de alta frecuencia
    "ser", "soy", "eres", "es", "somos", "sois", "son", "era", "eras",
    "eramos", "éramos", "eran", "fui", "fuiste", "fue", "fuimos",
    "fueron", "sea", "seas", "seamos", "sean", "sera", "será", "seran",
    "serán", "estar", "estoy", "estas", "estás", "está",
    "estamos", "estais", "estáis", "estan", "están", "estaba", "estabas",
    "estabamos", "estábamos", "estaban", "estuve", "estuviste", "estuvo",
    "estuvimos", "estuvieron", "haber", "he", "has", "ha", "hemos",
    "habeis", "habéis", "han", "habia", "había", "habias", "habías",
    "habiamos", "habíamos", "habian", "habían", "hube", "hubiste",
    "hubo", "hubimos", "hubieron", "hay", "tener", "tengo", "tienes",
    "tiene", "tenemos", "teneis", "tenéis", "tienen", "tenia", "tenía",
    "tenias", "tenías", "teniamos", "teníamos", "tenian", "tenían",
    "tuve", "tuviste", "tuvo", "tuvimos", "tuvieron",
    "ir", "voy", "vas", "va", "vamos", "vais", "van", "iba", "ibas",
    "ibamos", "íbamos", "iban",
    "hacer", "hago", "haces", "hace", "hacemos", "haceis", "hacéis",
    "hacen", "hacia", "hacía", "hice", "hiciste", "hizo", "hicimos",
    "hicieron",
    # Adverbios frecuentes
    "muy", "mas", "más", "menos", "tambien", "también", "tampoco",
    "siempre", "nunca", "jamas", "jamás", "ya", "todavia", "todavía",
    "ahora", "aqui", "aquí", "alli", "allí", "ahi", "ahí", "aca", "acá",
    "alla", "allá", "bien", "mal", "solo", "sólo", "solamente",
    "apenas", "casi", "quiza", "quizá", "quizas", "quizás",
    "probablemente", "realmente", "ciertamente", "cerca", "lejos",
    "arriba", "abajo", "adelante", "atras", "atrás",
    "no", "sí",
    # Interrogativos y relativos
    "qué", "quien", "quién", "quienes", "quiénes", "cual", "cuál",
    "cuales", "cuáles", "cuanto", "cuánto", "cuanta", "cuánta",
    "cuantos", "cuántos", "cuantas", "cuántas", "cuyo", "cuya", "cuyos",
    "cuyas", "donde", "dónde", "cuándo", "cómo",
    # Palabras genericas de bajo contenido
    "cosa", "cosas", "persona", "personas", "lugar", "lugares", "vez",
    "veces", "manera", "modo", "caso", "hecho", "hechos", "parte",
    "partes", "punto", "puntos", "forma", "formas", "tipo", "tipos",
    "grupo", "grupos", "sistema", "sistemas", "estado", "estados",
    "nivel", "sentido", "valor", "ejemplo", "final", "fin",
    "inicio", "principio", "momento", "camino", "area", "área", "lado",
    # Referencias web/academicas
    "http", "https", "www", "doi", "issn", "isbn", "url", "html", "pdf",
}

_FALLBACK_STOPWORDS_BY_LANGUAGE: Dict[str, FrozenSet[str]] = {
    "pt": frozenset(FALLBACK_STOPWORDS_PT),
    "en": frozenset(FALLBACK_STOPWORDS_EN),
    "es": frozenset(FALLBACK_STOPWORDS_ES),
}

# Used by Lexicon.load() to pick the fallback list from the dictionary file
# name, so loading lexique_sp.txt gets the Spanish supplements automatically.
_FALLBACK_STOPWORDS_BY_LEXICON_STEM: Dict[str, FrozenSet[str]] = {
    "lexique_pt": frozenset(FALLBACK_STOPWORDS_PT),
    "lexique_en": frozenset(FALLBACK_STOPWORDS_EN),
    "lexique_sp": frozenset(FALLBACK_STOPWORDS_ES),
}

# Lemas corrigidos por cima do dicionário oficial (ver Lexicon.load).
_LEMMA_OVERRIDES: Dict[str, Dict[str, Tuple[str, str]]] = {
    "lexique_pt": {
        "pós": ("pós", "adj"),  # era "pó" (poeira)
        "pré": ("pré", "adj"),  # era "predeterminado"
    },
}

# Kept for backward compatibility with any call site that still reads these
# dicts directly. New code goes through resolve_lexicon_path() /
# resolve_expression_path(), which normalize aliases via
# language_profile.normalize_language() instead of exact-string matching.
SUPPORTED_LANGUAGE_FILES = {
    "portuguese": "lexique_pt.txt",
    "pt": "lexique_pt.txt",
    "pt_br": "lexique_pt.txt",
    "english": "lexique_en.txt",
    "en": "lexique_en.txt",
    "french": "lexique_fr.txt",
    "fr": "lexique_fr.txt",
    "spanish": "lexique_sp.txt",
    "es": "lexique_sp.txt",
}
SUPPORTED_EXPRESSION_FILES = {
    "portuguese": "expression_pt.txt",
    "pt": "expression_pt.txt",
    "pt_br": "expression_pt.txt",
    "english": "expression_en.txt",
    "en": "expression_en.txt",
    "french": "expression_fr.txt",
    "fr": "expression_fr.txt",
    "spanish": "expression_sp.txt",
    "es": "expression_sp.txt",
}

_LANGUAGE_TO_LEXICON_FILE = {
    "pt": "lexique_pt.txt",
    "en": "lexique_en.txt",
    "es": "lexique_sp.txt",
    "fr": "lexique_fr.txt",
}
_LANGUAGE_TO_EXPRESSION_FILE = {
    "pt": "expression_pt.txt",
    "en": "expression_en.txt",
    "es": "expression_sp.txt",
    "fr": "expression_fr.txt",
}


def resolve_lexicon_path(language: str) -> Path:
    """Resolve lexicon file path from a user/corpus language setting.

    Accepts any alias known to language_profile.normalize_language()
    (full names, ISO codes, es_AR/es_MX/... regional tags). Unknown values
    fall back to Portuguese, matching the historical behavior.
    """
    canonical = normalize_language(language, default="pt")
    filename = _LANGUAGE_TO_LEXICON_FILE.get(canonical, _LANGUAGE_TO_LEXICON_FILE["pt"])
    return PathManager.dictionaries_dir() / filename


def resolve_expression_path(language: str) -> Path:
    """Resolve compound-expression file path from a user/corpus language."""
    canonical = normalize_language(language, default="pt")
    filename = _LANGUAGE_TO_EXPRESSION_FILE.get(canonical, _LANGUAGE_TO_EXPRESSION_FILE["pt"])
    return PathManager.dictionaries_dir() / filename


def _strip_accents(value: str) -> str:
    """Remove accents from one token preserving alphanumeric chars."""
    return _strip_accents_cached(value or "")


@lru_cache(maxsize=262144)
def _strip_accents_cached(value: str) -> str:
    # Tokens repetem muito no corpus; o cache evita refazer NFD por ocorrencia.
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


# Fused-prefix artifact from escaped line breaks: "Rafael\nPalestrante" reached
# the corpus as a literal backslash that was replaced by a space, leaving
# "npalestrante". A token is only repaired when ALL guards agree, so real
# Portuguese forms (novo, nada, niterói, nativamente) and English words
# (native, name) are never rewritten:
#   1. the fused form is absent from the lexicon;
#   2. the remainder is a strong (active, >= 5 chars) lexeme;
#   3. the fused form is not an English word;
#   4. the fused form is orthotactically impossible in Portuguese (an "n"
#      followed by a consonant cannot start a syllable) OR the remainder also
#      appears as an independent token in the corpus.
FUSED_N_PREFIX_LETTERS = "nN"
FUSED_N_MIN_REMAINDER = 5
# Short remainders that are real artifacts even though they are functional
# words (transcripts repeat the speaker's "não"/"você" after every break).
FUSED_N_SHORT_REMAINDERS = frozenset({"voce", "voces", "nao"})
# Safety net for short/rare lexemes that a trimmed dictionary could miss.
FUSED_N_PROTECTED_FORMS = frozenset(
    {
        "na",
        "nada",
        "nao",
        "nas",
        "nao_obstante",
        "ne",
        "nele",
        "nela",
        "nem",
        "nenhum",
        "nenhuma",
        "nesta",
        "neste",
        "nisto",
        "nisso",
        "nivel",
        "no",
        "noite",
        "nome",
        "nomes",
        "normal",
        "nos",
        "nossa",
        "nossas",
        "nosso",
        "nossos",
        "nota",
        "notas",
        "nove",
        "novo",
        "nova",
        "novos",
        "novas",
        "nu",
        "num",
        "numa",
        "nunca",
        "nuvem",
        "ninguem",
    }
)


def normalize_literal_escapes(value: str) -> str:
    """Re-exported for callers that only import the lexicon module."""
    from .text_codec import normalize_literal_escapes as _normalize

    return _normalize(value)


def _fold_token(value: str) -> str:
    """Case- and accent-insensitive form used by fused-prefix comparisons."""
    return _strip_accents(str(value or "")).lower().strip()


_PT_VOWELS = frozenset("aeiouáéíóúâêôãõà")


def _is_vowel(char: str) -> bool:
    return char in _PT_VOWELS


@lru_cache(maxsize=1)
def _load_english_guard_lexicon() -> Optional["Lexicon"]:
    """Best-effort English lexicon used only to protect foreign words.

    Without this guard an English word such as "native" would be rewritten to
    "ative" by the fused-prefix repair on mixed PT/EN corpora.
    """
    try:
        path = resolve_lexicon_path("en")
        if not path.exists():
            return None
        lexicon = Lexicon()
        if lexicon.load(path) <= 0:
            return None
        return lexicon
    except Exception:
        return None


def _iter_portuguese_singular_candidates(token: str) -> Tuple[str, ...]:
    """
    Generate conservative singularization candidates for Portuguese tokens.

    This is a fallback used only when direct lexical lookup fails.
    """
    base = (token or "").strip().lower()
    if len(base) < 3:
        return ()

    candidates: list[str] = []
    seen: Set[str] = set()

    def _push(value: str) -> None:
        candidate = (value or "").strip().lower()
        if len(candidate) < 2 or candidate == base or candidate in seen:
            return
        seen.add(candidate)
        candidates.append(candidate)

    # Irregular/frequent Portuguese plural endings.
    if base.endswith("ões"):
        _push(base[:-3] + "ão")
    if base.endswith("ães"):
        _push(base[:-3] + "ão")
        _push(base[:-3] + "ãe")
    if base.endswith("ãos"):
        _push(base[:-3] + "ão")
    if base.endswith("ais"):
        _push(base[:-3] + "al")
    if base.endswith("eis"):
        _push(base[:-3] + "el")
    if base.endswith("óis"):
        _push(base[:-3] + "ol")
    if base.endswith("is"):
        _push(base[:-2] + "il")
    if base.endswith("ns"):
        _push(base[:-2] + "m")

    # Generic fallback: remove plural trailing "s".
    if base.endswith("s") and len(base) > 3 and not base.endswith("ss"):
        _push(base[:-1])

    return tuple(candidates)


@lru_cache(maxsize=8)
def build_stopwords_from_lexicon(
    language: str = "pt",
    lexicon_path: Optional[str] = None,
) -> FrozenSet[str]:
    """
    Build a stopword set for `language` from its IRaMuTeQ lexical dictionary.

    Includes:
    - Words/lemmas tagged as supplementary grammatical classes
    - Fallback stopwords for orthographic variants
    - Accent-folded variants (nao for nao/nao)
    """
    # normalize_language is imported at module level; language_profile imports
    # nothing from this package, so there is no import cycle.
    canonical = normalize_language(language, default="pt")
    path = Path(lexicon_path) if lexicon_path else resolve_lexicon_path(canonical)
    stopwords: Set[str] = set(
        _FALLBACK_STOPWORDS_BY_LANGUAGE.get(canonical, FALLBACK_STOPWORDS_PT)
    )

    if path.exists():
        with path.open("r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 3:
                    continue
                word = parts[0].strip().lower()
                lemma = parts[1].strip().lower() or word
                gram = parts[2].strip().lower() or "nr"
                if gram in SUPPLEMENTARY_GRAM_TYPES:
                    stopwords.add(word)
                    stopwords.add(lemma)

    for token in list(stopwords):
        normalized = _strip_accents(token).lower().strip()
        if normalized:
            stopwords.add(normalized)

    return frozenset(stopwords)


def build_portuguese_stopwords_from_lexicon(
    lexicon_path: Optional[str] = None,
) -> FrozenSet[str]:
    """Backward-compatible alias: always builds the Portuguese stopword set."""
    return build_stopwords_from_lexicon("pt", lexicon_path)


class Lexicon:
    """In-memory tab-separated lexicon loader and lookup helper."""

    def __init__(self, strict_mode: bool = False) -> None:
        self._entries: Dict[str, Tuple[str, str]] = {}
        self._entries_folded: Dict[str, Tuple[str, str]] = {}
        self._stopwords: Set[str] = set()
        self._stopwords_folded: Set[str] = set()
        self._language_key: str = ""
        self.strict_mode = strict_mode
        # strict_mode exists for IRaMuTeQ parity in PORTUGUESE. The bundled
        # es/en lexicons store mostly accented forms ("política" with no
        # "politica" entry), and there is no parity contract for them, so the
        # accent-folded fallback stays enabled for those languages even under
        # strict mode. Set from the dictionary filename in load().
        self._force_accent_folding: bool = False

    def load(self, path: Path) -> int:
        """
        Load a tab-separated lexicon file.

        Format expected:
            word<TAB>lemma<TAB>gram
        """
        loaded = 0
        self._entries.clear()
        self._entries_folded.clear()
        self._stopwords.clear()
        self._stopwords_folded.clear()
        self._language_key = Path(path).stem.lower()
        self._force_accent_folding = self._language_key in {
            "lexique_sp",
            "lexique_en",
            "lexique_fr",
        }

        with Path(path).open("r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 3:
                    continue
                word = parts[0].strip().lower()
                lemma = parts[1].strip().lower() or word
                gram = parts[2].strip().lower() or "nr"
                self._entries[word] = (lemma, gram)
                folded_word = _strip_accents(word).lower().strip()
                if folded_word and folded_word not in self._entries_folded:
                    self._entries_folded[folded_word] = (lemma, gram)
                if gram in SUPPLEMENTARY_GRAM_TYPES:
                    self._stopwords.add(word)
                    self._stopwords.add(lemma)
                loaded += 1

        # Correções pontuais sobre o dicionário oficial (arquivo fixado): os
        # prefixos de "pós-graduação" e "pré-requisito" viram palavras soltas
        # na tokenização e o lexique os lematiza como "pó" e "predeterminado".
        for word, entry in _LEMMA_OVERRIDES.get(self._language_key, {}).items():
            if word in self._entries:
                self._entries[word] = entry
                folded_word = _strip_accents(word).lower().strip()
                if self._entries_folded.get(folded_word) is not None:
                    self._entries_folded[folded_word] = entry

        if not self.strict_mode:
            fallback = _FALLBACK_STOPWORDS_BY_LEXICON_STEM.get(self._language_key)
            if fallback is not None:
                self._stopwords.update(fallback)

        for token in list(self._stopwords):
            normalized = _strip_accents(token).lower().strip()
            if normalized:
                self._stopwords_folded.add(normalized)
        return loaded

    def lookup(self, word: str) -> Optional[Tuple[str, str]]:
        """Return (lemma, gram) for a word if available."""
        candidate = (word or "").strip().lower()
        if not candidate:
            return None
        entry = self._lookup_direct(candidate)
        if entry is not None:
            return entry
        # Conservative fallback for plural variants not present in lexicon.
        # Only candidates that already exist in the lexicon can match.
        if not self.strict_mode:
            for singular in _iter_portuguese_singular_candidates(candidate):
                entry = self._lookup_direct(singular)
                if entry is not None:
                    return entry
        return None

    def _lookup_direct(self, token: str) -> Optional[Tuple[str, str]]:
        """Lookup helper with accent-folded fallback, without morphology."""
        entry = self._entries.get(token)
        if entry is not None:
            return entry
        if self.strict_mode and not self._force_accent_folding:
            return None
        folded = _strip_accents(token).lower().strip()
        if not folded:
            return None
        return self._entries_folded.get(folded)

    def is_active(self, gram_type: str) -> bool:
        """Check if grammar type is active/content."""
        return (gram_type or "").strip().lower() in ACTIVE_GRAM_TYPES

    def is_stopword(self, word: str) -> bool:
        """Check if one token should be treated as stopword/supplementary."""
        token = (word or "").strip().lower()
        if not token:
            return False
        if token in self._stopwords:
            return True
        if not self.strict_mode or self._force_accent_folding:
            folded = _strip_accents(token).lower().strip()
            if folded and folded in self._stopwords_folded:
                return True
        match = self.lookup(token)
        if match is None:
            return False
        _lemma, gram = match
        return not self.is_active(gram)

    def get_stopwords(self) -> Set[str]:
        """Return current stopword set loaded with this lexicon."""
        return set(self._stopwords)

    def _is_known_form(self, token: str) -> bool:
        """True when the token (or its accent-folded variant) is in the lexicon."""
        folded = _fold_token(token)
        if not folded:
            return False
        if folded in FUSED_N_PROTECTED_FORMS:
            return True
        if folded in self._entries:
            return True
        return folded in self._entries_folded

    def _is_known_remainder(self, token: str) -> bool:
        """True when the de-fused remainder is a strong (non-supplementary) lexeme."""
        folded = _fold_token(token)
        if folded in FUSED_N_SHORT_REMAINDERS:
            return True
        if len(folded) < FUSED_N_MIN_REMAINDER:
            return False
        if folded in FUSED_N_PROTECTED_FORMS:
            return False
        entry = self._entries.get(folded) or self._entries_folded.get(folded)
        if entry is None:
            return False
        _lemma, gram = entry
        # Supplementary forms ("the", "of", "você") are not words a corpus
        # author writes on their own, so they never authorize a repair.
        return self.is_active(gram)

    @staticmethod
    def _is_orthotactically_impossible(folded: str) -> bool:
        """True when Portuguese phonotactics rule the "n"-onset out.

        An "n" only closes a Portuguese syllable before a consonant or at word
        end, so ``ncristiano`` is impossible while ``nativamente`` is legal.
        """
        return len(folded) > 1 and folded[0] == "n" and not _is_vowel(folded[1])

    def repair_fused_token(
        self,
        token: str,
        *,
        reference_tokens: Optional[Set[str]] = None,
    ) -> Optional[str]:
        """Return the de-fused form of an ``n``-prefixed artifact, if any.

        Every guard must agree (see ``FUSED_N_*`` at module level), so
        ``nrafael`` -> ``rafael`` while ``novo``, ``niterói``, ``nativamente``
        and the English ``native`` stay untouched.
        """
        if LEXICON_STEM_TO_LANGUAGE.get(self._language_key, "pt") != "pt":
            return None
        base = str(token or "").strip()
        if not base or base[0] not in FUSED_N_PREFIX_LETTERS:
            return None
        remainder = base[1:]
        if self._is_known_form(base):
            return None
        if remainder[:1].isdigit():
            return remainder
        folded = _fold_token(base)
        short_known = _fold_token(remainder) in FUSED_N_SHORT_REMAINDERS
        if not short_known and len(remainder) < FUSED_N_MIN_REMAINDER:
            return None
        if not self._is_known_remainder(remainder):
            return None
        if self._is_foreign_word(base):
            return None
        impossible_onset = self._is_orthotactically_impossible(folded)
        if not impossible_onset:
            if not reference_tokens:
                return None
            if _fold_token(remainder) not in reference_tokens:
                return None
        return remainder

    def _is_foreign_word(self, token: str) -> bool:
        """True when an English word would be destroyed by the repair."""
        language_key = str(self._language_key or "").lower()
        if "pt" not in language_key and "portuguese" not in language_key:
            return False
        english = _load_english_guard_lexicon()
        if english is None:
            return False
        folded = _fold_token(token)
        return english._is_known_form(folded)

    def repair_fused_n_prefix(
        self,
        text: str,
        *,
        reference_text: Optional[str] = None,
        reference_tokens: Optional[Set[str]] = None,
    ) -> Tuple[str, int]:
        """De-fuse ``n``-prefixed artifacts in one corpus text.

        A token is repaired when the lexicon knows the remainder and does not
        know the fused form. When a reference is provided (the full corpus),
        the remainder must also appear as an independent token there, which
        keeps rare inflections from being rewritten on a single mention.
        """
        source = str(text or "")
        if not source or "n" not in source.lower():
            return source, 0

        seen_reference: Set[str] = set(reference_tokens or ())
        if not seen_reference and reference_text:
            for raw in re.findall(r"[\wÀ-ÿ_]+", str(reference_text)):
                seen_reference.add(_fold_token(raw))

        replacements = 0

        def _replace(match: re.Match) -> str:
            nonlocal replacements
            token = match.group(0)
            fixed = self.repair_fused_token(token, reference_tokens=seen_reference or None)
            if fixed is None:
                return token
            replacements += 1
            if token.isupper() and len(token) > 1:
                return fixed.upper()
            if token[0].isupper():
                return fixed[:1].upper() + fixed[1:]
            return fixed

        repaired = re.sub(r"[A-Za-zÀ-ÿ][\wÀ-ÿ]*", _replace, source)
        return repaired, replacements

    @staticmethod
    def collect_reference_tokens(text: str) -> Set[str]:
        """Folded token set used as corpus-wide reference for the repair."""
        return {
            _fold_token(raw)
            for raw in re.findall(r"[\wÀ-ÿ_]+", str(text or ""))
        }

    def load_expressions(self, path: Path) -> Dict[str, str]:
        """
        Load compound expressions from file.

        Accepted separators:
        - tab: expressao<TAB>substituicao
        - multiple spaces: "expressao  substituicao"
        """
        expressions: Dict[str, str] = {}
        expression_path = Path(path)
        if not expression_path.exists():
            return expressions

        with expression_path.open("r", encoding="utf-8") as file:
            for raw_line in file:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if "\t" in line:
                    parts = line.split("\t", 1)
                else:
                    parts = re.split(r"\s{2,}", line, maxsplit=1)
                if len(parts) != 2:
                    continue

                source = parts[0].strip().lower()
                target = parts[1].strip().lower()
                if not source or not target:
                    continue
                expressions[source] = target
        return expressions
