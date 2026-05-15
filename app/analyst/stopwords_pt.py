"""Stopwords pt-BR + LinkedIn-domain jargon (Pitfall 10).

Lista ~150 palavras lowercase ASCII (post-unidecode). Base derivada de
listas comunitarias pt-BR; augmented com termos saturados em comentarios
de LinkedIn pt-BR pra audience_themes (D-2a-06).
"""
from __future__ import annotations

PT_BR_STOPWORDS: frozenset[str] = frozenset({
    # Pt-BR padrao: artigos
    "a", "o", "as", "os", "um", "uma", "uns", "umas",
    # Pt-BR padrao: preposicoes
    "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas",
    "para", "por", "com", "sem", "sob", "sobre",
    "ate", "ante", "apos", "contra", "desde", "entre",
    "perante", "segundo", "mediante", "durante",
    # Pt-BR padrao: conjuncoes
    "e", "ou", "mas", "nem", "porem", "todavia", "contudo", "entretanto",
    "porque", "pois", "portanto", "logo", "ja", "que", "se",
    "quando", "enquanto", "embora", "conforme", "caso",
    # Pt-BR padrao: pronomes pessoais e demonstrativos
    "eu", "tu", "ele", "ela", "nos", "vos", "eles", "elas",
    "voce", "voces",
    "meu", "minha", "teu", "tua", "seu", "sua", "nosso", "nossa",
    "esse", "essa", "este", "esta", "isso", "isto",
    "aquele", "aquela", "aquilo",
    "me", "te", "lhe", "lhes", "mim", "ti", "si",
    # Pt-BR padrao: verbos auxiliares e copulas frequentes
    "foi", "fui", "ser", "sera", "serao", "sao", "somos",
    "esta", "estao", "estava", "estavam", "estar",
    "ter", "tem", "tinha", "tinham", "tive", "teve",
    "ha", "havia", "haver",
    "vai", "vao", "fazer", "feito", "faz",
    # Pt-BR padrao: adverbios e conectores
    "nao", "sim", "ainda", "sempre", "nunca", "talvez",
    "aqui", "ali", "la", "agora", "hoje", "ontem", "amanha",
    "depois", "antes", "muito", "pouco", "mais", "menos", "tanto",
    "bem", "mal", "so", "tambem", "apenas", "quase",
    # Pt-BR padrao: palavras genericas
    "coisa", "coisas", "tudo", "nada", "algo",
    "alguem", "ninguem", "todos", "todas",
    "qualquer", "cada", "varios", "varias",

    # LinkedIn-domain jargon (Pitfall 10)
    "linkedin", "post", "posts", "postagem", "postar", "publicar",
    "rede", "conexao", "conexoes", "conectar", "networking",
    "obrigado", "obrigada", "valeu", "parabens", "congrats",
    "compartilhar", "curtir", "comentar", "gostar",
    "pessoal", "gente", "galera", "povo",
    "artigo", "conteudo",
})

# Para tunar: rode `python -m app.analyst` em data real e observe audience_themes.
# Palavras genericas no top-K viram candidatas a stopword desta lista.
