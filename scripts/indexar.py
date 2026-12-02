"""Indexador de corpus en Qdrant desde PDFs locales (sustituye al flujo Indexador de n8n).

Uso:
    python -m scripts.indexar
    python -m scripts.indexar --recrear
"""

import argparse
import re
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader

from sumiller import config, retrieval
from sumiller.normalizar import normalizar

CARPETA_DATOS = Path("datos")


def leer_pdf(ruta: Path) -> str:
    if not ruta.exists():
        raise FileNotFoundError(f"No se encuentra el fichero: {ruta}")
    lector = PdfReader(ruta)
    return "\n".join(pagina.extract_text() or "" for pagina in lector.pages)


def limpiar_multilinea(texto: str) -> str:
    texto = re.sub(r"[ \t]+\n", "\n", texto or "")
    texto = re.sub(r"\n[ \t]+", "\n", texto)
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    return texto.strip()


# ---------------------------------------------------------------------------
# 1. Fichas técnicas -> colección `ficha_completa`
# ---------------------------------------------------------------------------
def parsear_fichas(texto: str, fuente: str) -> list[Document]:
    patron_corte = (
        r"(?im)(?=^\s*===\s*FICHA DE VINO\s*===\s*$|"
        r"^\s*(?:VINO|CONCEPTO|TÉRMINO|FICHA DE VINO)\s*:)"
    )
    bloques = re.split(patron_corte, texto)
    docs: list[Document] = []

    for bloque in bloques:
        limpio = limpiar_multilinea(bloque)
        if len(limpio) < 40:
            continue

        m_vino = re.search(r"(?im)^\s*VINO\s*:\s*(.+)\s*$", limpio)
        vino = m_vino.group(1).strip() if m_vino else ""
        if not vino:
            continue

        key = normalizar(vino)
        page_content = f"KEY: {key}\nNOMBRE: {vino}\n\n{limpio}"
        docs.append(
            Document(
                page_content=page_content,
                metadata={
                    "key": key,
                    "vino": vino,
                    "type": "ficha_tecnica",
                    "title": vino,
                    "source": fuente,
                },
            )
        )
    return docs


# ---------------------------------------------------------------------------
# 2. Recetas -> colección `recetas`
# ---------------------------------------------------------------------------
def _extraer_nombre_plato(bloque: str) -> str:
    t = (bloque or "").strip()
    m_tipo = re.search(r"(?i)\bTIPO\s*:", t)
    if m_tipo and m_tipo.start() > 0:
        return t[: m_tipo.start()].strip()
    idx_nl = t.find("\n")
    if idx_nl > 0:
        return t[:idx_nl].strip()
    return t[:120].strip()


def _limpiar_notas_raras(texto: str) -> str:
    marcadores = [
        "¡Perfecto!",
        "He corregido",
        "probablemente un error",
        "para explicar la interacción",
    ]
    out = texto
    for m in marcadores:
        pos = out.find(m)
        if pos != -1:
            out = out[:pos].strip()
    return out


def parsear_recetas(texto: str, fuente: str) -> list[Document]:
    bloques = re.split(r"(?i)NOMBRE\s+DEL\s+PLATO\s*:", texto)
    docs: list[Document] = []

    for bloque in bloques:
        limpio = (bloque or "").strip()
        if len(limpio) < 120:
            continue

        plato = _extraer_nombre_plato(limpio)
        dish_key = normalizar(plato)
        image_name = "_".join(dish_key.split())
        image_url = f"img_recetas/{image_name}.jpg"

        page_content = _limpiar_notas_raras(
            f"DISH_KEY: {dish_key}\nNOMBRE DEL PLATO: {limpio}"
        )
        docs.append(
            Document(
                page_content=page_content,
                metadata={
                    "dish": plato,
                    "dish_key": dish_key,
                    "title": plato,
                    "source": fuente,
                    "image_url": image_url,
                },
            )
        )
    return docs


# ---------------------------------------------------------------------------
# 3. Maridajes, reglas y comparativas -> colección `maridajes`
# ---------------------------------------------------------------------------
def _alias_parentesis(s: str) -> str:
    return " ".join(re.findall(r"\(([^)]+)\)", s or ""))


def _vinos_referenciados(texto: str) -> list[str]:
    conocidos = [
        "Fino",
        "Manzanilla",
        "Amontillado",
        "Oloroso",
        "Palo Cortado",
        "Pale Cream",
        "Medium",
        "Cream",
        "Moscatel",
        "Pedro Ximénez",
    ]
    return [
        vino
        for vino in conocidos
        if re.search(rf"(?i)\b{re.escape(vino)}\b", texto or "")
    ]


def parsear_maridajes(texto: str, fuente: str) -> list[Document]:
    patron_corte = (
        r"(?i)(?====\s*(?:MARIDAJE|REGLA\s+DE\s+MARIDAJE|COMPARATIVA\s+DE\s+VINOS)\s*===)"
    )
    bloques = re.split(patron_corte, texto)
    docs: list[Document] = []

    for bloque in bloques:
        t = limpiar_multilinea(bloque)
        if len(t) < 20:
            continue

        # Caso A: Maridaje específico
        if re.match(r"(?i)^===\s*MARIDAJE\s*===", t):
            m_ali = re.search(
                r"(?i)ALIMENTO\s*:\s*([\s\S]*?)(?=\s*EJEMPLOS\s*:|\s*VINOS\s*:|$)", t
            )
            m_eje = re.search(r"(?i)EJEMPLOS\s*:\s*([\s\S]*?)(?=\s*VINOS\s*:|$)", t)
            m_vin = re.search(r"(?i)VINOS\s*:\s*([\s\S]*?)(?=\s*POR_QUE\s*:|$)", t)
            m_por = re.search(r"(?i)POR_QUE\s*:\s*([\s\S]*?)$", t)

            alimento = limpiar_multilinea(m_ali.group(1)) if m_ali else ""
            ejemplos = limpiar_multilinea(m_eje.group(1)) if m_eje else ""
            vinos = limpiar_multilinea(m_vin.group(1)) if m_vin else ""
            por_que = limpiar_multilinea(m_por.group(1)) if m_por else ""
            if not alimento:
                continue

            key = normalizar(f"{alimento} {ejemplos} {_alias_parentesis(alimento)}")
            page_content = (
                f"KEY: {key}\n"
                f"NOMBRE: {alimento}\n\n"
                f"TIPO: MARIDAJE\n"
                f"ALIMENTO: {alimento}\n"
                + (f"EJEMPLOS: {ejemplos}\n" if ejemplos else "")
                + f"VINOS: {vinos}\n"
                + f"POR_QUE: {por_que}"
            )
            docs.append(
                Document(
                    page_content=page_content,
                    metadata={
                        "source": fuente,
                        "title": f"Maridaje: {alimento}",
                        "type": "maridaje_directo",
                        "alimento": alimento,
                        "ejemplos": ejemplos,
                        "vinos": vinos,
                        "key": key,
                    },
                )
            )

        # Caso B: Regla de maridaje (incluye armonía molecular)
        elif re.match(r"(?i)^===\s*REGLA\s+DE\s+MARIDAJE\s*===", t):
            etiquetas = r"TIPO|CONCEPTO|MARIDAJE|VINO RECOMENDADO|POR_QUE|REGLA"

            def campo(nombre: str) -> str:
                m = re.search(
                    rf"(?i)\b{nombre}\s*:\s*([\s\S]*?)(?=\s*\b(?:{etiquetas})\s*:|$)",
                    t,
                )
                return limpiar_multilinea(m.group(1)) if m else ""

            tipo = campo("TIPO") or "General"
            concepto = campo("CONCEPTO")
            alimentos = campo("MARIDAJE")
            vino_rec = campo("VINO RECOMENDADO")
            por_que = campo("POR_QUE")
            regla = campo("REGLA")

            if not regla and not alimentos and not por_que:
                continue

            key = normalizar(f"regla {tipo}")
            page_content = (
                f"KEY: {key}\n"
                f"NOMBRE: Regla de maridaje ({tipo})\n\n"
                f"TIPO: REGLA\n"
                f"CATEGORIA: {tipo}\n"
                + (f"CONCEPTO: {concepto}\n" if concepto else "")
                + (f"REGLA: {regla}\n" if regla else "")
                + (f"ALIMENTOS: {alimentos}\n" if alimentos else "")
                + (f"VINOS: {vino_rec}\n" if vino_rec else "")
                + (f"POR_QUE: {por_que}" if por_que else "")
            ).strip()

            docs.append(
                Document(
                    page_content=page_content,
                    metadata={
                        "source": fuente,
                        "title": f"Regla: {tipo}",
                        "type": "regla_maridaje",
                        "categoria": tipo,
                        "vinos": vino_rec,
                        "key": key,
                    },
                )
            )

        # Caso C: Comparativa de vinos
        elif re.match(r"(?i)^===\s*COMPARATIVA\s+DE\s+VINOS\s*===", t):
            m_tema = re.search(
                r"(?i)TEMA\s*:\s*([\s\S]*?)(?=\s*COMPARATIVA\s*:|\n|$)", t
            )
            m_comp = re.search(r"(?i)COMPARATIVA\s*:\s*([\s\S]*?)$", t)

            tema = (
                limpiar_multilinea(m_tema.group(1))
                if m_tema
                else "Comparativa general"
            )
            comparativa = limpiar_multilinea(m_comp.group(1)) if m_comp else ""
            if not comparativa:
                continue

            key = normalizar(f"comparativa {tema}")
            vinos_rel = ", ".join(_vinos_referenciados(f"{tema}\n{comparativa}"))
            page_content = (
                f"KEY: {key}\n"
                f"NOMBRE: Comparativa de vinos ({tema})\n\n"
                f"TIPO: COMPARATIVA\n"
                f"TEMA: {tema}\n"
                f"COMPARATIVA: {comparativa}"
            )
            docs.append(
                Document(
                    page_content=page_content,
                    metadata={
                        "source": fuente,
                        "title": f"Comparativa: {tema}",
                        "type": "comparativa_vinos",
                        "tema": tema,
                        "tema_key": normalizar(tema),
                        "key": key,
                        "vinos_relacionados": vinos_rel,
                        "vinos_relacionados_key": normalizar(vinos_rel),
                    },
                )
            )

    return docs


# ---------------------------------------------------------------------------
# Ejecución
# ---------------------------------------------------------------------------
def subirse_a_qdrant(coleccion: str, docs: list[Document], recrear: bool) -> None:
    if not docs:
        raise ValueError(f"No se extrajo ningún documento para '{coleccion}'.")

    cliente = retrieval.qdrant()
    if recrear and cliente.collection_exists(coleccion):
        cliente.delete_collection(coleccion)

    retrieval.asegurar_coleccion(coleccion)
    retrieval.store(coleccion).add_documents(docs)

    tipos = Counter(d.metadata.get("type", "receta") for d in docs)
    desglose = ", ".join(f"{k}: {v}" for k, v in tipos.items())
    print(f"[OK] {coleccion}: {len(docs)} documentos ({desglose})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexa los PDFs del corpus en Qdrant.")
    parser.add_argument(
        "--recrear",
        action="store_true",
        help="Borra y recrea las colecciones antes de insertar.",
    )
    parser.add_argument("--fichas", type=Path, default=CARPETA_DATOS / "ficha_completa.pdf")
    parser.add_argument("--recetas", type=Path, default=CARPETA_DATOS / "recetas.pdf")
    parser.add_argument("--maridajes", type=Path, default=CARPETA_DATOS / "maridajes.pdf")
    args = parser.parse_args()

    docs_fichas = parsear_fichas(leer_pdf(args.fichas), args.fichas.name)
    subirse_a_qdrant(config.COL_FICHAS, docs_fichas, args.recrear)

    docs_recetas = parsear_recetas(leer_pdf(args.recetas), args.recetas.name)
    subirse_a_qdrant(config.COL_RECETAS, docs_recetas, args.recrear)

    docs_maridajes = parsear_maridajes(leer_pdf(args.maridajes), args.maridajes.name)
    subirse_a_qdrant(config.COL_MARIDAJES, docs_maridajes, args.recrear)


if __name__ == "__main__":
    main()