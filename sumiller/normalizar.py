import re
import unicodedata

VINOS = {
    "manzanilla": "Manzanilla",
    "fino": "Fino",
    "amontillado": "Amontillado",
    "oloroso": "Oloroso",
    "palo cortado": "Palo Cortado",
    "pale cream": "Pale Cream",
    "medium": "Medium",
    "cream": "Cream",
    "moscatel": "Moscatel",
    "pedro ximenez": "Pedro Ximénez",
}

ALIAS_VINOS = {
    "px": "pedro ximenez",
    "pedro jimenez": "pedro ximenez",
    "pedro ximenes": "pedro ximenez",
    "ximenez": "pedro ximenez",
    "manzanillas": "manzanilla",
    "finos": "fino",
    "olorosos": "oloroso",
    "amontillados": "amontillado",
}

_LANG_HINTS: dict[str, set[str]] = {
    "en": {"what", "which", "with", "pairs", "pairing", "wine", "recipe", "for", "fish", "meat", "cheese", "how", "is", "the", "best", "give", "me"},
    "it": {"cosa", "quale", "quali", "vino", "abbina", "abbinamento", "con", "pesce", "carne", "formaggio", "ricetta", "come", "per", "bianco", "rosso"},
    "fr": {"quel", "quelle", "vin", "avec", "accord", "poisson", "viande", "fromage", "recette", "comment", "pour", "donne", "moi"},
    "de": {"welcher", "welches", "wein", "mit", "passt", "fisch", "fleisch", "käse", "rezept", "wie", "für", "gib", "mir"},
    "pt": {"qual", "vinho", "combina", "com", "peixe", "carne", "queijo", "receita", "como", "para", "dá", "me"},
}

def detectar_idioma_rapido(texto: str, fallback: str = "es") -> str:
    palabras = set(re.findall(r"[a-zà-ÿ]+", texto.lower()))
    mejor_lang = fallback
    max_hits = 0
    for lang, vocab in _LANG_HINTS.items():
        hits = len(palabras & vocab)
        if hits > max_hits:
            max_hits = hits
            mejor_lang = lang
    return mejor_lang if max_hits >= 2 else fallback

def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto or "")
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9]+", " ", texto.lower())
    return re.sub(r"\s+", " ", texto).strip()


def detectar_vinos(texto: str) -> list[str]:
    t = f" {normalizar(texto)} "
    for alias, canon in ALIAS_VINOS.items():
        t = t.replace(f" {alias} ", f" {canon} ")

    encontrados: list[tuple[int, str]] = []
    ocupado = [False] * len(t)
    for clave in sorted(VINOS, key=len, reverse=True):
        for m in re.finditer(rf"(?<= ){re.escape(clave)}(?= )", t):
            if not any(ocupado[m.start():m.end()]):
                encontrados.append((m.start(), clave))
                for i in range(m.start(), m.end()):
                    ocupado[i] = True
    vistos, salida = set(), []
    for _, clave in sorted(encontrados):
        if clave not in vistos:
            vistos.add(clave)
            salida.append(clave)
    return salida
