"""
lang.py - idioma do rascunho e o lexicon certo para ele.

O slop.json original e todo em ingles. Para texto em portugues, usa o
slop_pt.json (palavras, frases e estruturas) e mantem do slop.json o que nao
depende de idioma: caracteres invisiveis, tipografia, emojis e parede de
hashtags.
"""

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
LEX_EN = os.path.join(HERE, "slop.json")
LEX_PT = os.path.join(HERE, "slop_pt.json")

# Estruturas do slop.json que valem para qualquer idioma.
UNIVERSAL_STRUCTURES = {"rocket", "hashtag-wall"}

PT_HINTS = re.compile(
    r"\b(?:não|que|para|pra|com|uma|você|vocês|nós|está|também|mais|como|"
    r"dos|das|pelo|pela|isso|esse|essa|muito|quando|porque|já|então|foi|são)\b",
    re.IGNORECASE)
EN_HINTS = re.compile(
    r"\b(?:the|and|is|you|to|of|that|it|with|for|not|this|are|was|have|what|"
    r"when|because|just|we|they)\b",
    re.IGNORECASE)


def detect_lang(text):
    pt = len(PT_HINTS.findall(text))
    en = len(EN_HINTS.findall(text))
    return "pt" if pt > en else "en"


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_lexicon(lang, path=None):
    """lang: 'pt' ou 'en'. path: lexicon customizado (substitui o padrao)."""
    if path:
        return _load(path)
    en = _load(LEX_EN)
    if lang != "pt":
        return en
    pt = _load(LEX_PT)
    return {
        "version": pt.get("version"),
        "invisible": en["invisible"],
        "typographic": en["typographic"],
        "words": pt["words"],
        "phrases": pt["phrases"],
        "structures": pt["structures"]
        + [s for s in en["structures"] if s["id"] in UNIVERSAL_STRUCTURES],
    }


def resolve(lang_arg, text, path=None):
    lang = detect_lang(text) if lang_arg == "auto" else lang_arg
    return lang, load_lexicon(lang, path)
