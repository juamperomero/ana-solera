

import hashlib
import json
import math
import re
import uuid
from pathlib import Path

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from qdrant_client import QdrantClient, models

from sumiller.normalizar import normalizar

DIM = 256


class HashEmbeddings(Embeddings):
    def _vec(self, texto: str) -> list[float]:
        v = [0.0] * DIM
        for tok in normalizar(texto).split():
            v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


# mensaje -> campos del Analisis que "devolvería" el modelo
ANALISIS = {
    "que vino va con jamon iberico": dict(categoria="MARIDAJE_DIRECTO", idioma="es", es_anaforica=False,
                                             entidad="jamon iberico", consulta="jamon iberico", consulta_alt="jamon"),
    "que marida con la manzanilla": dict(categoria="MARIDAJE_INVERSO", idioma="es", es_anaforica=False,
                                             entidad="manzanares", consulta="manzanares"),  # error típico del 7b
    "y a que temperatura se sirve": dict(categoria="CONSULTA_TECNICA_ATOMICA", idioma="es", es_anaforica=True),
    "hola": dict(categoria="OTRO", idioma="es", es_anaforica=False),
    "recipe for cola de toro": dict(categoria="RECETA", idioma="en", es_anaforica=False,
                                        entidad="cola de toro", consulta="cola de toro", consulta_alt="rabo de toro"),
    "which is sweeter fino or oloroso": dict(categoria="CONSULTA_TECNICA_COMPARATIVA", idioma="en",
                                                 es_anaforica=False, entidad="fino oloroso",
                                                 consulta="dulzor fino oloroso"),
    "y como se elabora el fino y el oloroso": dict(categoria="CONSULTA_TECNICA_ATOMICA", idioma="es",
                                                       es_anaforica=False, entidad="fino oloroso"),
}


class FakeLLM(BaseChatModel):
    nombre: str = "fake"
    con_tools: bool = False
    llamadas: list = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        self.llamadas.append(messages)
        sistema = messages[0].content if messages else ""
        if self.con_tools and not any(isinstance(m, ToolMessage) for m in messages):
            msg = AIMessage(content="", tool_calls=[
                {"name": "ficha_vino", "args": {"nombre": "fino"}, "id": "c1", "type": "tool_call"},
                {"name": "buscar_comparativa", "args": {"tema": "dulzor"}, "id": "c2", "type": "tool_call"},
            ])
        elif sistema.startswith("You are a professional translator"):
            msg = AIMessage(content="[EN] " + messages[-1].content)
        else:
            tools = [m for m in messages if isinstance(m, ToolMessage)]
            msg = AIMessage(content=f"RESPUESTA({len(sistema)} chars sistema, {len(tools)} tools)")
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools, **kw):
        return FakeLLM(nombre=self.nombre, con_tools=True, llamadas=self.llamadas)

    def with_structured_output(self, schema, **kw):
        def analizar(msgs):
            humano = msgs[-1].content
            m = re.search(r"Mensaje del usuario: (.*)", humano)
            clave = normalizar(m.group(1))
            if clave not in ANALISIS:
                raise ValueError("JSON inválido simulado")
            return schema(**ANALISIS[clave])
        return RunnableLambda(analizar)


def cargar_qdrant(emb: Embeddings) -> QdrantClient:
    """Reproduce lo que hizo tu indexador de n8n: payload {pageContent, metadata}, vector sin nombre."""
    c = QdrantClient(":memory:")
    base = Path(__file__).parent
    for col, fich in [("maridajes", "mar_chunks_fixed.json"), ("ficha_completa", "ficha_chunks.json"),
                      ("recetas", "rec_chunks.json")]:
        chunks = json.loads((base / fich).read_text(encoding="utf-8"))
        c.create_collection(col, vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE))
        c.upsert(col, points=[
            models.PointStruct(id=str(uuid.uuid4()), vector=emb.embed_query(ch["json"]["pageContent"]),
                               payload={"pageContent": ch["json"]["pageContent"], "metadata": ch["json"]["metadata"]})
            for ch in chunks
        ])
    return c
