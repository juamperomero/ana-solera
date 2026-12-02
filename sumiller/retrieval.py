from functools import lru_cache

from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models

from . import config
from .llm import embeddings

import re
from .normalizar import VINOS, detectar_vinos

from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue


@lru_cache
def qdrant() -> QdrantClient:
    return QdrantClient(url=config.QDRANT_URL)


@lru_cache
def store(coleccion: str) -> QdrantVectorStore:
    return QdrantVectorStore(
        client=qdrant(),
        collection_name=coleccion,
        embedding=embeddings(),
        content_payload_key=config.CONTENT_KEY,
        metadata_payload_key=config.METADATA_KEY,

    )


def asegurar_coleccion(nombre: str) -> None:
    """Crea la colección (vector sin nombre, coseno) si no existe. Para good_answers_v2 (Módulo 5)."""
    if not qdrant().collection_exists(nombre):
        dim = len(embeddings().embed_query("dimension"))
        qdrant().create_collection(
            nombre, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE)
        )


def filtro_igual(campo: str, valor: str) -> models.Filter:
    """Filtro Qdrant: metadata.<campo> == valor."""
    return models.Filter(
        must=[models.FieldCondition(key=f"metadata.{campo}", match=models.MatchValue(value=valor))]
    )


def filtro_alguno(campo: str, valores: list[str]) -> models.Filter:
    """Filtro Qdrant: metadata.<campo> IN valores."""
    return models.Filter(
        must=[models.FieldCondition(key=f"metadata.{campo}", match=models.MatchAny(any=valores))]
    )


# ---------------------------------------------------------------- exacta
def fichas_por_clave(claves: list[str]) -> list[Document]:
    """Fichas técnicas cuyo metadata.key coincide EXACTAMENTE con alguna de `claves`.
    No necesita embeddings: es un scroll con filtro."""
    if not claves:
        return []
    puntos, _ = qdrant().scroll(
        collection_name=config.COL_FICHAS,
        scroll_filter=filtro_alguno("key", claves),
        limit=len(claves),
        with_payload=True,
        with_vectors=False,
    )
    docs = [Document(page_content=p.payload[config.CONTENT_KEY], metadata=p.payload[config.METADATA_KEY]) for p in puntos]
    # Ordenar los documentos según el orden de las claves proporcionadas
    orden = {c: i for i, c in enumerate(claves)}
    return sorted(docs, key=lambda d: orden.get(d.metadata.get("key"), 99))


# ---------------------------------------------------------------- semántica
def buscar(
    coleccion: str,
    consultas: list[str],
    k: int,
    umbral: float,
    filtro: models.Filter | None = None,
) -> list[tuple[Document, float]]:
    """Lanza varias consultas (principal, alternativa, entidad...), se queda con la mejor
    puntuación de cada documento, descarta lo que no llega al umbral y devuelve los k mejores."""
    mejores: dict[str, tuple[Document, float]] = {}
    mejores : dict[str, tuple[Document, float]] = {}
    for q in dict.fromkeys(c.strip() for c in consultas if c and c.strip()):
        for doc, score in store(coleccion).similarity_search_with_score(q, k=k, filter=filtro):
            clave = doc.metadata.get("_id") or doc.page_content[:80]  # fallback si no hay _id
            if score >= umbral and (clave not in mejores or score > mejores[clave][1]):
                mejores[clave] = (doc, score)
    return sorted(mejores.values(), key=lambda x: x[1], reverse=True)[:k]


def buscar_maridajes(consultas: list[str], k: int = 4) -> list[tuple[Document, float]]:
    return buscar(
        config.COL_MARIDAJES,
        consultas,
        k,
        config.UMBRAL_MARIDAJE,
        filtro_alguno("type", ["maridaje_directo", "regla_maridaje"]),
    )
    


def buscar_comparativas(consulta: str, k: int = 2) -> list[tuple[Document, float]]:
    return buscar(config.COL_MARIDAJES, [consulta], k, 0.0, filtro_igual("type", "comparativa_vinos"))


def buscar_recetas(consultas: list[str], k: int = 2) -> list[tuple[Document, float]]:
    return buscar(config.COL_RECETAS, consultas, k, config.UMBRAL_RECETA)


def buscar_ejemplos(consulta: str, categoria: str, k: int = 2) -> list[tuple[Document, float]]:
    return buscar(config.COL_BUENAS, [consulta], k, config.UMBRAL_EJEMPLOS, filtro_igual("categoria", categoria))


def formatear(docs: list[Document]) -> str:
    return "\n\n---\n\n".join(d.page_content for d in docs)


def listar_recetas() -> list[dict]:
    """Devuelve todas las recetas indexadas en Qdrant con sus metadatos para el catálogo."""
    if not qdrant().collection_exists(config.COL_RECETAS):
        return []

    puntos, _ = qdrant().scroll(
        collection_name=config.COL_RECETAS,
        limit=500,
        with_payload=True,
        with_vectors=False,
    )

    recetas: list[dict] = []
    for p in puntos:
        payload = p.payload or {}
        texto = payload.get(config.CONTENT_KEY, "")
        meta = payload.get(config.METADATA_KEY, {})

        t = re.sub(r"\s+", " ", texto).strip()
        titulo = re.sub(r"\s+", " ", meta.get("dish") or meta.get("title") or "").strip()
        if not titulo:
            continue

        m_tipo = re.search(
            r"(?i)\bTIPO\s*:\s*(.+?)(?=\s*\b(?:MARIDAJE(?:\s+RECOMENDADO)?|INGREDIENTES)\s*:|$)",
            t,
        )
        tipo = (meta.get("tipo") or (m_tipo.group(1) if m_tipo else "Receta")).strip()

        m_vino = re.search(
            r"(?i)\bMARIDAJE(?:\s+RECOMENDADO)?\s*:\s*(.+?)(?=\s*\bINGREDIENTES\s*:|$)",
            t,
        )
        vino_raw = (meta.get("vino") or (m_vino.group(1) if m_vino else "")).strip()
        claves = detectar_vinos(vino_raw)
        clave = claves[0] if claves else ""

        vino_filtro = "cream" if clave == "pale cream" else clave
        if "pale cream" in vino_raw.lower():
            vino_etiqueta = "Pale Cream"
        else:
            vino_etiqueta = VINOS.get(clave, vino_raw or "Vinos de Jerez")

        recetas.append(
            {
                "dish_key": meta.get("dish_key", ""),
                "titulo": titulo,
                "tipo": tipo,
                "vino_filtro": vino_filtro,
                "vino_etiqueta": vino_etiqueta,
                "imagen": meta.get("image_url", ""),
            }
        )

    return sorted(recetas, key=lambda r: r["titulo"].lower())

def borrar_receta(dish_key: str) -> bool:
    """Elimina de Qdrant todos los puntos asociados a un dish_key y borra su imagen."""
    if not qdrant().collection_exists(config.COL_RECETAS):
        return False

    filtro = Filter(
        must=[
            FieldCondition(
                key=f"{config.METADATA_KEY}.dish_key",
                match=MatchValue(value=dish_key),
            )
        ]
    )
    qdrant().delete(
        collection_name=config.COL_RECETAS,
        points_selector=FilterSelector(filter=filtro),
        wait=True,
    )

    ruta_img = config.FRONTEND_IMG_DIR / f"{dish_key.replace(' ', '_')}.jpg"
    if ruta_img.exists():
        ruta_img.unlink()
    return True


def borrar_coleccion(coleccion: str) -> bool:
    """Elimina por completo una de las tres colecciones principales del corpus."""
    permitidas = {config.COL_RECETAS, config.COL_FICHAS, config.COL_MARIDAJES}
    if coleccion not in permitidas:
        raise ValueError("Colección no permitida.")
    if qdrant().collection_exists(coleccion):
        qdrant().delete_collection(coleccion)
    return True