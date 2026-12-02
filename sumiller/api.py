"""API REST asíncrona del agente sumiller Ana Solera.

Arranque local:
    uvicorn sumiller.api:app --reload --port 8000
"""

import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage
from pydantic import AliasChoices, BaseModel, Field
from redis.asyncio import Redis

from . import config, retrieval
from .graph import build_graph

import io
import secrets
from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form, Header
from pypdf import PdfReader
from scripts.indexar import parsear_fichas, parsear_maridajes, parsear_recetas, subirse_a_qdrant

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

log = logging.getLogger(__name__)

TTL_RESPUESTA = 7 * 24 * 3600  # 7 días para valorar una respuesta
GA4_ID = os.getenv("GA4_MEASUREMENT_ID", "")
GA4_SECRET = os.getenv("GA4_API_SECRET", "")
AGENTE = {
    "MARIDAJE_DIRECTO": "sumiller",
    "CONSULTA_TECNICA_COMPARATIVA": "sumiller",
    "MARIDAJE_INVERSO": "bodega",
    "CONSULTA_TECNICA_ATOMICA": "bodega",
    "RECETA": "chef",
}

SESION = AliasChoices("session_id", "sessionId", "id_sesion")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=128, validation_alias=SESION)
    analytics_consent: bool = False
    ga_client_id: str = ""


class ChatOut(BaseModel):
    respuesta: str
    message_id: str
    session_id: str
    intent: str
    language: str
    canonical_entity: str
    agent_type: str


class InitIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=128, validation_alias=SESION)


class FeedbackIn(BaseModel):
    message_id: str
    feedback: Literal["like", "dislike", "neutral"]
    analytics_consent: bool = False
    ga_client_id: str = ""

class RecetaOut(BaseModel):
    titulo: str
    tipo: str
    vino_filtro: str
    vino_etiqueta: str
    imagen: str

def crear_app(checkpointer_cm=None, redis_kv: Redis | None = None) -> FastAPI:
    """Fábrica de la aplicación FastAPI (permite inyectar dobles en tests)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if checkpointer_cm is None:
            from langgraph.checkpoint.redis.aio import AsyncRedisSaver

            ttl_cfg = {
                "default_ttl": config.TTL_CHECKPOINT_MIN,
                "refresh_on_read": True,
            }
            cm = AsyncRedisSaver.from_conn_string(config.REDIS_URL, ttl=ttl_cfg)
        else:
            cm = checkpointer_cm

        kv_propio = redis_kv is None
        async with cm as saver:
            if hasattr(saver, "asetup"):
                await saver.asetup()
            retrieval.asegurar_coleccion(config.COL_BUENAS)
            app.state.saver = saver
            app.state.graph = build_graph(saver)
            app.state.kv = redis_kv or Redis.from_url(
                config.REDIS_URL, decode_responses=True
            )
            app.state.http = httpx.AsyncClient(timeout=5)
            app.state.locks = {}
            log.info("API Ana Solera iniciada")
            try:
                yield
            finally:
                await app.state.http.aclose()
                if kv_propio:
                    await app.state.kv.aclose()
                log.info("API Ana Solera detenida")

    app = FastAPI(title="Ana Solera - Agente Sumiller", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()
        ],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def verificar_admin(x_admin_key: str = Header(default="")) -> None:
        if not secrets.compare_digest(x_admin_key, config.ADMIN_KEY):
            raise HTTPException(status_code=401, detail="Contraseña de administración incorrecta.")

    @app.post("/admin/login")
    async def admin_login(x_admin_key: str = Header(default="")) -> dict:
        verificar_admin(x_admin_key)
        return {"ok": True}

    @app.post("/admin/upload-pdf")
    async def admin_upload_pdf(
        coleccion: str = Form(...),
        file: UploadFile = File(...),
        x_admin_key: str = Header(default=""),
    ) -> dict:
        verificar_admin(x_admin_key)
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="El archivo debe ser un PDF.")

        contenido = await file.read()
        reader = PdfReader(io.BytesIO(contenido))
        texto = "\n".join(page.extract_text() or "" for page in reader.pages)

        if coleccion == config.COL_RECETAS:
            docs = parsear_recetas(texto, file.filename)
        elif coleccion == config.COL_FICHAS:
            docs = parsear_fichas(texto, file.filename)
        elif coleccion == config.COL_MARIDAJES:
            docs = parsear_maridajes(texto, file.filename)
        else:
            raise HTTPException(status_code=400, detail="Colección inválida.")

        if not docs:
            raise HTTPException(status_code=400, detail="No se detectaron registros válidos en el PDF.")

        await asyncio.to_thread(subirse_a_qdrant, coleccion, docs, False)
        return {"ok": True, "mensaje": f"Se han indexado {len(docs)} documentos en '{coleccion}'."}

    @app.post("/admin/upload-imagen")
    async def admin_upload_imagen(
        dish_key: str = Form(...),
        file: UploadFile = File(...),
        x_admin_key: str = Header(default=""),
    ) -> dict:
        verificar_admin(x_admin_key)
        if not dish_key.strip():
            raise HTTPException(status_code=400, detail="Falta dish_key.")

        slug = dish_key.strip().replace(" ", "_")
        config.FRONTEND_IMG_DIR.mkdir(parents=True, exist_ok=True)
        destino = config.FRONTEND_IMG_DIR / f"{slug}.jpg"
        destino.write_bytes(await file.read())
        return {"ok": True, "mensaje": f"Imagen guardada como {slug}.jpg"}

    @app.delete("/admin/recetas/{dish_key}")
    async def admin_borrar_receta(dish_key: str, x_admin_key: str = Header(default="")) -> dict:
        verificar_admin(x_admin_key)
        await asyncio.to_thread(retrieval.borrar_receta, dish_key)
        return {"ok": True, "mensaje": "Receta eliminada de Qdrant."}

    @app.delete("/admin/colecciones/{coleccion}")
    async def admin_borrar_coleccion(coleccion: str, x_admin_key: str = Header(default="")) -> dict:
        verificar_admin(x_admin_key)
        try:
            await asyncio.to_thread(retrieval.borrar_coleccion, coleccion)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        return {"ok": True, "mensaje": f"Colección '{coleccion}' eliminada."}

    async def enviar_ga4(
        http: httpx.AsyncClient, client_id: str, evento: str, params: dict
    ) -> None:
        if not (GA4_ID and GA4_SECRET and client_id):
            return
        try:
            await http.post(
                "https://www.google-analytics.com/mp/collect",
                params={"measurement_id": GA4_ID, "api_secret": GA4_SECRET},
                json={
                    "client_id": client_id,
                    "events": [
                        {
                            "name": evento,
                            "params": {**params, "engagement_time_msec": 1},
                        }
                    ],
                },
            )
        except httpx.HTTPError as exc:
            log.warning("Error enviando evento %s a GA4: %s", evento, exc)

    @app.get("/health")
    async def health(request: Request) -> JSONResponse:
        st = request.app.state
        servicios = {"redis": "ok", "qdrant": "ok"}

        try:
            await st.kv.ping()
        except Exception as exc:
            log.warning("Healthcheck Redis fallido: %s", exc)
            servicios["redis"] = "error"

        try:
            await asyncio.to_thread(retrieval.qdrant().get_collections)
        except Exception as exc:
            log.warning("Healthcheck Qdrant fallido: %s", exc)
            servicios["qdrant"] = "error"

        ok = all(v == "ok" for v in servicios.values())
        return JSONResponse(
            status_code=200 if ok else 503,
            content={"status": "ok" if ok else "degraded", **servicios},
        )

    @app.get("/recetas", response_model=list[RecetaOut])
    async def listar_recetas() -> list[dict]:
        return await asyncio.to_thread(retrieval.listar_recetas)

    @app.post("/chat", response_model=ChatOut)
    async def chat(
        body: ChatIn, request: Request, tareas: BackgroundTasks
    ) -> ChatOut:
        st = request.app.state
        lock = st.locks.setdefault(body.session_id, asyncio.Lock())
        async with lock:
            cfg = {"configurable": {"thread_id": body.session_id}}
            out = await st.graph.ainvoke(
                {"messages": [HumanMessage(body.message)], "pregunta": body.message},
                cfg,
            )

        res = ChatOut(
            respuesta=out["respuesta"],
            message_id=str(uuid.uuid4()),
            session_id=body.session_id,
            intent=out["categoria"],
            language=out["idioma"],
            canonical_entity=out.get("entidad", ""),
            agent_type=AGENTE.get(out["categoria"], "otro"),
        )

        registro = res.model_dump() | {"pregunta": body.message}
        await st.kv.set(
            f"respuesta:{res.message_id}", json.dumps(registro), ex=TTL_RESPUESTA
        )

        if body.analytics_consent:
            params = {
                k: v
                for k, v in registro.items()
                if k
                in (
                    "session_id",
                    "intent",
                    "language",
                    "canonical_entity",
                    "agent_type",
                )
            }
            tareas.add_task(
                enviar_ga4, st.http, body.ga_client_id, "chat_response_generated", params
            )
        return res

    @app.post("/init")
    async def init(body: InitIn, request: Request) -> dict:
        st = request.app.state
        lock = st.locks.setdefault(body.session_id, asyncio.Lock())
        async with lock:
            await st.saver.adelete_thread(body.session_id)
        return {"ok": True}

    @app.post("/feedback")
    async def feedback(
        body: FeedbackIn, request: Request, tareas: BackgroundTasks
    ) -> dict:
        st = request.app.state
        crudo = await st.kv.get(f"respuesta:{body.message_id}")
        if crudo is None:
            raise HTTPException(404, "message_id desconocido o caducado")

        reg = json.loads(crudo)
        punto = str(uuid.uuid5(uuid.NAMESPACE_URL, body.message_id))
        buenas = retrieval.store(config.COL_BUENAS)
        await buenas.adelete(ids=[punto])
        destino = "none"

        if body.feedback == "like":
            await buenas.aadd_texts(
                texts=[reg["canonical_entity"] or reg["pregunta"]],
                metadatas=[
                    {
                        "categoria": reg["intent"],
                        "pregunta": reg["pregunta"],
                        "respuesta": reg["respuesta"],
                        "idioma": reg["language"],
                        "message_id": body.message_id,
                        "session_id": reg["session_id"],
                    }
                ],
                ids=[punto],
            )
            destino = config.COL_BUENAS
        elif body.feedback == "dislike":
            await st.kv.rpush("review_pending", json.dumps(reg))
            destino = "review_pending"

        if body.analytics_consent:
            tareas.add_task(
                enviar_ga4,
                st.http,
                body.ga_client_id,
                f"feedback_{body.feedback}",
                {"intent": reg["intent"], "agent_type": reg["agent_type"]},
            )
        return {"ok": True, "feedback": body.feedback, "stored_in": destino}

    return app


app = crear_app()